"""The pages of /eaf2cldf and /flex2cldf in the layout of the Open Text Collections site (EXAMPLES_LAYOUT=otc), and the LaTeX project
(Overleaf, PDF) that both layouts offer. LaTeX itself is not needed: the compiler is a script that makes a dummy PDF."""

import io
import re
import zipfile
from urllib.parse import unquote

import pytest

pytest.importorskip("flask")

from elan_samples import TRANSLATIONS, eaf, standard_tiers, translated  # noqa: E402
from test_web import eaf_text, flex_text, page, upload  # noqa: E402

from langsci_web import create_app  # noqa: E402


def make_client(tmp_path, **config):
    return create_app({"DATA_DIR": str(tmp_path / "data"), "LATEX_COMMAND": "", **config}).test_client()


@pytest.fixture
def client(tmp_path):
    return make_client(tmp_path, EXAMPLES_LAYOUT="otc")


@pytest.fixture
def default_client(tmp_path):
    return make_client(tmp_path)


def convert(client, data, name="My text.eaf", url="/eaf2cldf", **form):
    response = upload(client, url, "input_file", name, data, **form)
    return client.get(response.headers["Location"]) if response.status_code == 303 else response


def make_latex(tmp_path, body="", name="fake-xelatex"):
    """A compiler that records how it was called and makes `<file>.pdf` as a dummy"""
    script = tmp_path / name
    script.write_text(
        "#!/bin/sh\n"
        f'echo "$(pwd) TEXINPUTS=$TEXINPUTS $*" >> "{tmp_path}/latex-calls.txt"\n'
        f"{body}\n"
        'for last; do :; done\n'
        'printf "%%PDF-1.4\\n%% dummy\\n" > "${last%.tex}.pdf"\n'
    )
    script.chmod(0o755)
    return str(script)


# --- the pages ---------------------------------------------------------------------------------------------------------------


def test_both_addresses_have_the_same_form_with_the_fields_of_the_site(client):
    for address in ("/eaf2cldf", "/flex2cldf"):
        html = page(client.get(address))
        assert f'action="{address}"' in html and 'enctype="multipart/form-data"' in html
        for name in ("input_file", "spanish", "portuguese", "tier-type-transcription", "tier-type-translation", "tier-type-gloss", "tier-type-comment"):
            assert f'name="{name}"' in html
        assert 'accept=".eaf,.flextext,.xml"' in html and html.count('value="auto"') == 4
        assert 'id="header_wrap"' in html and 'id="footer_wrap"' in html and 'href="/assets/css/style.css"' in html


def test_the_default_layout_is_the_one_of_the_web_services_with_a_form_for_each_kind_of_file(default_client):
    assert 'name="eaffile"' in page(default_client.get("/eaf2cldf")) and 'name="flexfile"' in page(default_client.get("/flex2cldf"))
    assert "header_wrap" not in page(default_client.get("/eaf2cldf"))


def test_the_site_url_is_put_before_the_addresses_of_the_site(tmp_path):
    client = make_client(tmp_path, EXAMPLES_LAYOUT="otc", OTC_SITE_URL="http://otc.example.org")
    html = page(client.get("/eaf2cldf"))
    assert 'href="http://otc.example.org/assets/css/style.css"' in html and 'href="http://otc.example.org/faq"' in html
    assert 'src="http://otc.example.org/imgs/github.png"' in html


def test_the_otc_pages_may_load_the_style_and_the_images_of_the_site_but_no_script_and_the_other_pages_stay_strict(tmp_path):
    """The page has a stylesheet and images of the site, a style block and style attributes: the policy of the other pages ('self' only)
    would make a browser ignore them"""
    client = make_client(tmp_path, EXAMPLES_LAYOUT="otc", OTC_SITE_URL="http://otc.example.org")
    form = client.get("/eaf2cldf").headers["Content-Security-Policy"]
    result = convert(client, eaf_text()).headers["Content-Security-Policy"]
    for policy in (form, result):
        assert "style-src 'self' 'unsafe-inline' http://otc.example.org;" in policy and "img-src 'self' http://otc.example.org;" in policy
        assert "font-src 'self' http://otc.example.org;" in policy and "script-src" not in policy and "default-src 'none'" in policy
        assert "frame-ancestors 'none'" in policy and "form-action 'self'" in policy
    for other in (client.get("/health"), client.get("/txt2bib"), client.get("/nothing-here")):  # the layout of the site only where it is used
        assert "unsafe-inline" not in other.headers["Content-Security-Policy"] and "otc.example.org" not in other.headers["Content-Security-Policy"]
    default = make_client(tmp_path / "d", OTC_SITE_URL="http://otc.example.org")
    assert "unsafe-inline" not in default.get("/eaf2cldf").headers["Content-Security-Policy"]
    same_host = make_client(tmp_path / "s", EXAMPLES_LAYOUT="otc").get("/eaf2cldf").headers["Content-Security-Policy"]
    assert "style-src 'self' 'unsafe-inline';" in same_host and "http" not in same_host


def test_the_result_is_a_table_whose_cells_keep_their_tabs_and_show_them(client):
    html = page(convert(client, eaf_text()))
    assert "<h1>Conversion result</h1>" in html and "tabular format" in html
    assert [re.sub(r"\s+", " ", h) for h in re.findall(r"<th>(.*?)</th>", html)] == [
        "ID", "Primary_Text", "Analyzed_Word", "Glosses", "Translation", "Comment", "LGR Conformance"
    ]
    assert "white-space: pre-wrap" in html  # a tab in HTML is a space; this shows it
    assert re.findall(r'<td class="cldf">([^<]*\t[^<]*)</td>', html), "the words of a cell are separated by a tab that is still in the page"
    assert "examples.csv" in html and "examples.tex" in html and "Open in Overleaf" in html


def test_the_converter_is_picked_by_the_suffix_of_the_file_whatever_the_address(client):
    for url, name, data in (("/eaf2cldf", "export.xml", flex_text()), ("/eaf2cldf", "My texts.flextext", flex_text()),
                            ("/flex2cldf", "My text.eaf", eaf_text())):
        assert "tabular format" in page(convert(client, data, name=name, url=url)), (url, name)


@pytest.mark.parametrize("language, checkbox", [("es", "spanish"), ("pt", "portuguese")])
def test_the_checkboxes_allow_spanish_and_portuguese_translations(client, language, checkbox):
    data = eaf(*translated(language)).encode("utf-8")
    assert TRANSLATIONS[language][0] not in page(convert(client, data))
    assert TRANSLATIONS[language][0] in page(convert(client, data, **{checkbox: "on"}))


def test_a_given_type_of_tier_replaces_auto(client):
    data = eaf(*standard_tiers()).replace('"gloss"', '"mystery"').encode("utf-8")
    assert "No glossed sentences were found" in page(convert(client, data, **{"tier-type-gloss": "auto"}))
    assert "tabular format" in page(convert(client, data, **{"tier-type-gloss": "mystery"}))


def test_other_files_are_refused_with_the_accepted_suffixes(client):
    response = upload(client, "/eaf2cldf", "input_file", "notes.pdf", b"%PDF")
    assert response.status_code == 400 and ".eaf" in page(response) and ".flextext" in page(response)
    assert upload(client, "/eaf2cldf", "input_file", "", b"").status_code == 400


def test_a_file_without_glossed_sentences_says_so_in_the_layout_of_the_site(client):
    html = page(convert(client, eaf_text(with_glosses=False)))
    assert "No glossed sentences were found" in html and 'id="header_wrap"' in html


def test_a_result_keeps_the_layout_it_was_made_in(tmp_path):
    location = upload(make_client(tmp_path, EXAMPLES_LAYOUT="otc"), "/eaf2cldf", "input_file", "t.eaf", eaf_text()).headers["Location"]
    later = make_client(tmp_path)  # the same job directory, the other layout
    assert "tabular format" in page(later.get(location))


# --- the project: Overleaf and the PDF ---------------------------------------------------------------------------------------


def overleaf_zip(client, html):
    """The project that the Overleaf link of a result page points to"""
    match = re.search(r'href="https://www.overleaf.com/docs\?snip_uri=([^&"]+)&amp;engine=xelatex"', html)
    assert match, "no Overleaf link"
    path = unquote(match.group(1)).split("://", 1)[1].split("/", 1)[1]
    return zipfile.ZipFile(io.BytesIO(client.get("/" + path).data))


def default_result(client, **form):
    return page(client.get(upload(client, "/eaf2cldf", "eaffile", "t.eaf", eaf_text(), **form).headers["Location"]))


def test_overleaf_opens_a_project_whose_chapter_is_a_paper_of_the_edited_volumes(client, default_client):
    for the_client, html in ((client, page(convert(client, eaf_text()))), (default_client, default_result(default_client))):
        archive = overleaf_zip(the_client, html)
        assert {"main.tex", "langscibook.cls", "chapters/filename.tex"} <= set(archive.namelist())
        chapter = archive.read("chapters/filename.tex").decode("utf-8")
        assert chapter.startswith("\\documentclass[output=paper]{langscibook}") and chapter.rstrip().endswith("\\end{document}")
        assert r"\gll" in chapter and r"\IfFileExists{../localcommands.tex}" in chapter and r"\printbibliography" not in chapter
        main = archive.read("main.tex").decode("utf-8")
        assert r"\includepaper{chapters/filename}" in main and r"\include{chapters/filename}" not in main
        assert r"\documentclass[output=book,collection]{langscibook}" in main  # \includepaper is defined only with the option collection
        assert r"\ifdefined\togglepaper\togglepaper[1]" in chapter  # the class of 2024/12 has no \togglepaper: it must not be called unguarded


def test_the_chapter_has_the_title_of_the_form_escaped_and_ignores_standalone(default_client):
    html = default_result(default_client, title="Texts & more", standalone="on")
    chapter = overleaf_zip(default_client, html).read("chapters/filename.tex").decode("utf-8")
    assert r"\title{Texts \& more}" in chapter and chapter.count(r"\documentclass") == 1


def test_the_lines_output_has_the_command_it_uses_in_the_project(default_client):
    chapter_and_commands = overleaf_zip(default_client, default_result(default_client, output_type="lines"))
    assert r"\verntrans{" in chapter_and_commands.read("chapters/filename.tex").decode("utf-8")
    assert r"\newcommand{\verntrans}" in chapter_and_commands.read("localcommands.tex").decode("utf-8")


def test_without_examples_there_is_no_project_and_no_pdf(client):
    html = page(convert(client, eaf_text(with_glosses=False)))
    assert "Overleaf" not in html and "examples.pdf" not in html


def test_the_flex_result_has_the_overleaf_link_as_well(default_client):
    location = upload(default_client, "/flex2cldf", "flexfile", "t.flextext", flex_text()).headers["Location"]
    assert r"\gll" in overleaf_zip(default_client, page(default_client.get(location))).read("chapters/filename.tex").decode("utf-8")


def test_the_server_compiles_the_chapter_to_a_pdf_that_the_page_offers(tmp_path):
    client = make_client(tmp_path, EXAMPLES_LAYOUT="otc", LATEX_COMMAND=make_latex(tmp_path))
    html = page(convert(client, eaf_text()))
    job_id = re.search(r"/download/([^/]+)/examples\.pdf", html).group(1)
    pdf = client.get(f"/download/{job_id}/examples.pdf")
    assert pdf.status_code == 200 and pdf.mimetype == "application/pdf" and pdf.data.startswith(b"%PDF")
    calls = (tmp_path / "latex-calls.txt").read_text().splitlines()
    assert len(calls) == 1, "one run: no cross references, no bibliography"
    directory, texinputs, *arguments = calls[0].split(" ")
    assert directory.endswith("/skeleton/chapters") and texinputs == "TEXINPUTS=../:"
    assert arguments == ["-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "filename.tex"]


def test_the_default_layout_offers_the_pdf_too(tmp_path):
    client = make_client(tmp_path, LATEX_COMMAND=make_latex(tmp_path))
    assert "examples.pdf" in default_result(client)


def test_a_failing_compiler_leaves_the_other_downloads_and_shows_the_end_of_its_log(tmp_path):
    latex = make_latex(tmp_path, body='echo "! LaTeX Error: boom"; exit 1')
    client = make_client(tmp_path, EXAMPLES_LAYOUT="otc", LATEX_COMMAND=latex)
    html = page(convert(client, eaf_text()))
    assert "The PDF could not be compiled" in html and "LaTeX Error: boom" in html
    assert "examples.pdf" not in html and "examples.csv" in html and "Open in Overleaf" in html


def test_a_compiler_that_takes_too_long_is_stopped(tmp_path):
    latex = make_latex(tmp_path, body="sleep 5")
    client = make_client(tmp_path, EXAMPLES_LAYOUT="otc", LATEX_COMMAND=latex, LATEX_TIMEOUT=1)
    html = page(convert(client, eaf_text()))
    assert "LaTeX did not finish within 1 seconds" in html and "examples.pdf" not in html


def test_a_server_without_latex_gives_no_pdf_and_no_message(tmp_path):
    for command in ("", "no-such-latex-command"):
        html = page(convert(make_client(tmp_path, EXAMPLES_LAYOUT="otc", LATEX_COMMAND=command), eaf_text()))
        assert "examples.pdf" not in html and "could not be compiled" not in html and "tabular format" in html


def test_a_pdf_that_was_not_made_is_not_found(client):
    html = page(convert(client, eaf_text()))
    job_id = re.search(r"/download/([^/]+)/examples\.csv", html).group(1)
    assert client.get(f"/download/{job_id}/examples.pdf").status_code == 404
