"""The Open Text Collections pages (/conversion, /conversionresult) and the Overleaf project of the example conversions."""

import io
import re
import zipfile

import pytest

pytest.importorskip("flask")

from test_elan import TRANSLATIONS, eaf, standard_tiers, translated  # noqa: E402
from test_web import eaf_text, flex_text, page, upload  # noqa: E402

from langsci.web import create_app  # noqa: E402


@pytest.fixture
def client(tmp_path):
    return create_app({"DATA_DIR": str(tmp_path / "data")}).test_client()


def convert(client, data, name="My text.eaf", **form):
    response = upload(client, "/conversionresult", "input_file", name, data, **form)
    return client.get(response.headers["Location"]) if response.status_code == 303 else response


def test_the_input_page_has_the_fields_of_the_site_form_and_its_layout(client):
    html = page(client.get("/conversion"))
    assert 'action="/conversionresult"' in html and 'enctype="multipart/form-data"' in html
    for name in ("input_file", "spanish", "portuguese", "tier-type-transcription", "tier-type-translation", "tier-type-gloss", "tier-type-comment"):
        assert f'name="{name}"' in html
    assert 'accept=".eaf,.flextext,.xml"' in html and html.count('value="auto"') == 4
    assert 'id="header_wrap"' in html and 'id="footer_wrap"' in html and 'href="/assets/css/style.css"' in html


def test_the_site_url_is_put_before_the_addresses_of_the_site(tmp_path):
    client = create_app({"DATA_DIR": str(tmp_path), "OTC_SITE_URL": "http://otc.example.org"}).test_client()
    html = page(client.get("/conversion"))
    assert 'href="http://otc.example.org/assets/css/style.css"' in html and 'href="http://otc.example.org/faq"' in html
    assert 'src="http://otc.example.org/imgs/github.png"' in html


def test_the_result_is_a_table_whose_cells_keep_their_tabs_and_show_them(client):
    html = page(convert(client, eaf_text()))
    assert "<h1>Conversion result</h1>" in html and "tabular format" in html
    assert [re.sub(r"\s+", " ", h) for h in re.findall(r"<th>(.*?)</th>", html)] == [
        "ID", "Primary_Text", "Analyzed_Word", "Glosses", "Translation", "Comment", "LGR Conformance"
    ]
    assert "white-space: pre-wrap" in html  # a tab in HTML is a space; this shows it
    analyzed = re.findall(r'<td class="cldf">([^<]*\t[^<]*)</td>', html)
    assert analyzed, "the words of a cell are separated by a tab that is still in the page"
    assert "examples.csv" in html and "examples.tex" in html and "Open in Overleaf" in html


@pytest.mark.parametrize("language, checkbox", [("es", "spanish"), ("pt", "portuguese")])
def test_the_checkboxes_allow_spanish_and_portuguese_translations(client, language, checkbox):
    data = eaf(*translated(language)).encode("utf-8")
    assert TRANSLATIONS[language][0] not in page(convert(client, data))
    assert TRANSLATIONS[language][0] in page(convert(client, data, **{checkbox: "on"}))


def test_a_given_type_of_tier_replaces_auto(client):
    data = eaf(*standard_tiers()).replace('"gloss"', '"mystery"').encode("utf-8")
    assert "No glossed sentences were found" in page(convert(client, data, **{"tier-type-gloss": "auto"}))
    assert "tabular format" in page(convert(client, data, **{"tier-type-gloss": "mystery"}))


def test_flextext_and_xml_files_are_converted_too(client):
    for name in ("My texts.flextext", "export.xml"):
        assert "tabular format" in page(convert(client, flex_text(), name=name))


def test_other_files_are_refused_with_the_accepted_suffixes(client):
    response = upload(client, "/conversionresult", "input_file", "notes.pdf", b"%PDF")
    assert response.status_code == 400 and ".eaf" in page(response) and ".flextext" in page(response)
    assert upload(client, "/conversionresult", "input_file", "", b"").status_code == 400


def test_a_file_without_glossed_sentences_says_so_in_the_layout_of_the_site(client):
    html = page(convert(client, eaf_text(with_glosses=False)))
    assert "No glossed sentences were found" in html and 'id="header_wrap"' in html


def overleaf_zip(client, html):
    """The project that the Overleaf link of a result page points to"""
    from urllib.parse import unquote

    match = re.search(r'href="https://www.overleaf.com/docs\?snip_uri=([^&"]+)&amp;engine=xelatex"', html)
    assert match, "no Overleaf link"
    path = unquote(match.group(1)).split("://", 1)[1].split("/", 1)[1]
    return zipfile.ZipFile(io.BytesIO(client.get("/" + path).data))


def test_overleaf_opens_a_project_with_the_examples_as_its_chapter_on_both_layouts(client):
    for html in (page(convert(client, eaf_text())), page(client.get(upload(client, "/eaf2cldf", "eaffile", "t.eaf", eaf_text()).headers["Location"]))):
        archive = overleaf_zip(client, html)
        assert {"main.tex", "langscibook.cls", "chapters/filename.tex"} <= set(archive.namelist())
        assert r"\gll" in archive.read("chapters/filename.tex").decode("utf-8")


def test_the_chapter_of_the_project_is_the_latex_without_the_document_around_it(client):
    location = upload(client, "/eaf2cldf", "eaffile", "t.eaf", eaf_text(), standalone="on").headers["Location"]
    archive = overleaf_zip(client, page(client.get(location)))
    assert r"\documentclass" not in archive.read("chapters/filename.tex").decode("utf-8")
    assert r"\documentclass" in client.get(f"/download/{location.rsplit('/', 1)[1]}/examples.tex").get_data(as_text=True)


def test_without_examples_there_is_no_project(client):
    assert "Overleaf" not in page(convert(client, eaf_text(with_glosses=False)))


def test_the_flex_result_has_the_overleaf_link_as_well(client):
    location = upload(client, "/flex2cldf", "flexfile", "t.flextext", flex_text()).headers["Location"]
    assert r"\gll" in overleaf_zip(client, page(client.get(location))).read("chapters/filename.tex").decode("utf-8")
