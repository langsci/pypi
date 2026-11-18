"""doc2tex of the web application with the pandoc converter: docx uploads, the converter and key options, the notes of the converter, and what
happens to files that cannot be read. Offline; needs pandoc (and soffice for the odt tests) and is skipped without them."""

import base64
import io
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("flask")

from test_web import REAL_ODT, odt_bytes, page, upload  # noqa: E402

from langsci_web import create_app  # noqa: E402
from langsci_web.uploads import UserError, check_suffix, validate_doc, validate_docx, validate_odt  # noqa: E402

needs_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc not installed")
needs_soffice = pytest.mark.skipif(shutil.which("pandoc") is None or shutil.which("soffice") is None, reason="pandoc or soffice not installed")

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
LIMITS = dict(max_uncompressed=10**9, max_entries=100, max_ratio=200)


@pytest.fixture
def skeleton(tmp_path):
    directory = tmp_path / "skeleton"
    directory.mkdir()
    for name in ("main.tex", "localcommands.tex", "localpackages.tex", "langscibook.cls"):
        (directory / name).write_text(f"% {name}\n", encoding="utf-8")
    return directory


@pytest.fixture
def client(tmp_path, skeleton):
    return create_app({"DATA_DIR": str(tmp_path / "data"), "SKELETON_DIR": str(skeleton), "TESTING": True}).test_client()


def make_docx(tmp_path: Path, markdown: str) -> bytes:
    (tmp_path / "pic.png").write_bytes(PNG)
    source = tmp_path / "doc.md"
    source.write_text(markdown, encoding="utf-8")
    target = tmp_path / "doc.docx"
    subprocess.run(["pandoc", str(source), "-o", str(target), f"--resource-path={tmp_path}"], check=True, capture_output=True)
    return target.read_bytes()


def docx_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


MINIMAL_DOCX = {"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w:document/>"}


# --- the form --------------------------------------------------------------------------------------------------------------


def test_the_form_offers_docx_both_converters_as_radio_buttons_with_pandoc_checked_and_the_key(client):
    html = page(client.get("/"))
    assert 'accept=".odt, .docx"' in html
    assert 'type="radio" name="converter" value="pandoc" checked' in html and 'type="radio" name="converter" value="w2l">' in html
    assert html.index('value="pandoc"') < html.index('value="w2l"')
    assert 'name="key"' in html and "Password-protected and damaged files are not supported" in html


def test_a_server_with_one_converter_has_no_choice(tmp_path):
    client = create_app({"DATA_DIR": str(tmp_path), "DOC2TEX_CONVERTERS": ["pandoc"], "DOC2TEX_CONVERTER": "pandoc"}).test_client()
    html = page(client.get("/"))
    assert 'name="converter"' not in html and 'name="key"' in html


def test_writer2latex_reads_odt_only(client):
    response = upload(client, "/doc2tex", "docfile", "p.docx", docx_bytes(MINIMAL_DOCX), converter="w2l")
    assert response.status_code == 400 and "LibreOffice files (.odt) only" in page(response)


def test_unknown_converters_bad_keys_and_other_suffixes_are_refused(client):
    refused = [
        upload(client, "/doc2tex", "docfile", "p.docx", docx_bytes(MINIMAL_DOCX), converter="latex"),
        upload(client, "/doc2tex", "docfile", "p.docx", docx_bytes(MINIMAL_DOCX), key="Smith 2"),
        upload(client, "/doc2tex", "docfile", "p.docx", docx_bytes(MINIMAL_DOCX), key="1smith"),
        upload(client, "/doc2tex", "docfile", "p.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 x"),  # not offered by default
        upload(client, "/doc2tex", "docfile", "p.pdf", b"%PDF"),
    ]
    assert [response.status_code for response in refused] == [400] * 5


# --- what a docx has to be -------------------------------------------------------------------------------------------------


def test_validate_docx(tmp_path):
    def check(data, **limits):
        path = tmp_path / "t.docx"
        path.write_bytes(data)
        validate_docx(path, **(LIMITS | limits))

    check(docx_bytes(MINIMAL_DOCX))
    with pytest.raises(UserError, match="document part is missing"):
        check(docx_bytes({"[Content_Types].xml": b"<Types/>"}))
    with pytest.raises(UserError, match="unsafe"):
        check(docx_bytes(MINIMAL_DOCX | {"../evil": b"x"}))
    with pytest.raises(UserError, match="too many"):
        check(docx_bytes(MINIMAL_DOCX | {f"f{i}": b"x" for i in range(5)}), max_entries=3)
    with pytest.raises(UserError, match="suspiciously"):
        check(docx_bytes(MINIMAL_DOCX | {"word/big.xml": b"0" * (3 * 1024 * 1024)}))


def test_a_password_protected_docx_is_not_a_zip_and_says_so(tmp_path):
    path = tmp_path / "t.docx"
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 an encrypted package")  # what Word writes when a password is set
    with pytest.raises(UserError, match="password-protected") as raised:
        validate_docx(path, **LIMITS)
    assert "not supported" in raised.value.message


def test_a_damaged_docx_is_refused_with_a_message(tmp_path):
    path = tmp_path / "t.docx"
    path.write_bytes(docx_bytes(MINIMAL_DOCX)[:-30])  # the end of the zip is cut off
    with pytest.raises(UserError, match="not a Word|damaged"):
        validate_docx(path, **LIMITS)


def test_a_password_protected_odt_is_refused(tmp_path):
    manifest = b'<manifest:manifest xmlns:manifest="x"><manifest:file-entry><manifest:encryption-data/></manifest:file-entry></manifest:manifest>'
    path = tmp_path / "t.odt"
    path.write_bytes(odt_bytes({"content.xml": b"<x/>", "META-INF/manifest.xml": manifest}))
    with pytest.raises(UserError, match="password-protected"):
        validate_odt(path, **LIMITS)
    path.write_bytes(odt_bytes({"content.xml": b"<x/>", "META-INF/manifest.xml": b"<manifest:manifest xmlns:manifest='x'/>"}))
    validate_odt(path, **LIMITS)


def test_validate_doc_checks_the_signature_only(tmp_path):
    path = tmp_path / "t.doc"
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 and more")
    validate_doc(path, **LIMITS)
    path.write_bytes(b"PK\x03\x04")
    with pytest.raises(UserError, match="not a Word"):
        validate_doc(path, **LIMITS)
    assert check_suffix("p.doc", {".doc"}) == ".doc"


# --- the conversion --------------------------------------------------------------------------------------------------------


@needs_pandoc
def test_a_docx_is_converted_with_pandoc_the_key_is_used_and_the_notes_are_shown(tmp_path, client):
    docx = make_docx(tmp_path, "![](pic.png)\n\nSome *text* with a note.[^1]\n\n[^1]: A note.\n")
    response = upload(client, "/doc2tex", "docfile", "My paper.docx", docx, converter="pandoc", key="Smith")
    assert response.status_code == 303
    location = response.headers["Location"]
    html = page(client.get(location))
    assert "My_paper.docx" in html and '<label for="tab-1">book</label>' in html
    assert "Notes on the conversion" in html and "1 figure without a caption" in html and "please provide a caption" in html
    assert "\\textit{text}" in html and "\\footnote{A note.}" in html
    assert "fig:smith:1" in html and "fig:key:" not in html  # the key of the form, in lower case
    archive = client.get(f"/download/{location.rsplit('/', 1)[1]}.zip")
    names = zipfile.ZipFile(io.BytesIO(archive.data)).namelist()
    assert "figures/smith-1.png" in names and "chapters/filename.tex" in names


@needs_pandoc
def test_without_a_key_it_is_derived_and_without_notes_the_section_is_absent(tmp_path, client):
    docx = make_docx(tmp_path, "Just text.\n")
    location = upload(client, "/doc2tex", "docfile", "p.docx", docx, converter="pandoc").headers["Location"]
    html = page(client.get(location))
    assert "Notes on the conversion" not in html and "Just text." in html


def test_the_settings_of_a_server_without_java_make_pandoc_the_only_converter(tmp_path):
    from test_web import deployed

    deployed(tmp_path / "both")
    both = (tmp_path / "both" / "etc" / "langsci_web.cfg").read_text()
    assert "#DOC2TEX_CONVERTERS" in both and "\nDOC2TEX_CONVERTERS" not in both
    deployed(tmp_path / "only", w2l=False)
    only = tmp_path / "only" / "etc" / "langsci_web.cfg"
    assert '\nDOC2TEX_CONVERTERS = ["pandoc"]' in only.read_text()
    app = create_app({"DATA_DIR": str(tmp_path / "data")})
    app.config.from_pyfile(only)  # the file is valid Python and the settings are the ones of the application
    assert app.config["DOC2TEX_CONVERTERS"] == ["pandoc"] and app.config["DOC2TEX_CONVERTER"] == "pandoc"


@needs_pandoc
def test_a_docx_that_is_a_zip_but_not_readable_gives_the_message_for_unreadable_files(tmp_path, client):
    damaged = docx_bytes(MINIMAL_DOCX | {"word/document.xml": b"this is not xml at all"})
    response = upload(client, "/doc2tex", "docfile", "p.docx", damaged, converter="pandoc")
    assert response.status_code == 422
    assert "could not be read" in page(response) and "not supported" in page(response) and "Traceback" not in page(response)


@needs_soffice
def test_an_odt_is_converted_with_pandoc_through_libreoffice(tmp_path, client):
    location = upload(client, "/doc2tex", "docfile", "p.odt", REAL_ODT.read_bytes(), converter="pandoc").headers["Location"]
    assert '<label for="tab-1">book</label>' in page(client.get(location))


@needs_soffice
def test_a_document_that_needs_more_memory_than_allowed_is_stopped_with_a_message(tmp_path, skeleton):
    client = create_app({"DATA_DIR": str(tmp_path / "data"), "SKELETON_DIR": str(skeleton), "SOFFICE_MAX_MB": 5}).test_client()
    response = upload(client, "/doc2tex", "docfile", "p.odt", REAL_ODT.read_bytes(), converter="pandoc")
    assert response.status_code == 422 and "too large or too complicated" in page(response)
