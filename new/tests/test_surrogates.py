import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from langsci.conversion.convertertools import SURROGATE_MARKER, Document, unescape_w2l_unicode


def test_surrogate_pair_becomes_the_character():
    assert unescape_w2l_unicode("a [D83D?][DE00?] b [d83d?][de80?]") == "a \U0001f600 b \U0001f680"


def test_lone_surrogates_are_marked_with_their_own_code():
    text = "[DE80?] x [D83D?]y [D83D?][D83D?] [DE00?][D83D?]"
    result = unescape_w2l_unicode(text)
    assert result == (
        f"{SURROGATE_MARKER}DE80 x {SURROGATE_MARKER}D83Dy "
        f"{SURROGATE_MARKER}D83D{SURROGATE_MARKER}D83D {SURROGATE_MARKER}DE00{SURROGATE_MARKER}D83D"
    )
    result.encode("utf-8")


def test_other_escapes_are_unchanged_in_meaning():
    # 3 digits are code points below U+1000, 4 digits below U+E000 as well; the private use area stays escaped
    assert unescape_w2l_unicode("[0E9?] [00e9?] [20AC?] [E000?] [F8FF?]") == "\u00e9 \u00e9 \u20ac [E000?] [F8FF?]"


def test_document_modtext_is_always_encodable():
    doc = Document("", "", "", "", "x [D83D?][DE00?] y [DE80?]")
    assert "\U0001f600" in doc.modtext and f"{SURROGATE_MARKER}DE80" in doc.modtext
    doc.modtext.encode("utf-8")
    doc.papertext.encode("utf-8")


def write_odt(path: Path, paragraph: str) -> None:
    ns = (
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
    )
    content = (
        f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns} office:version="1.2">'
        f"<office:body><office:text><text:p>{paragraph}</text:p></office:text></office:body></office:document-content>"
    )
    manifest = (
        '<?xml version="1.0" encoding="UTF-8"?><manifest:manifest '
        'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
        '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.text"/>'
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/></manifest:manifest>'
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/manifest.xml", manifest)
        z.writestr("content.xml", content)


@pytest.mark.skipif(shutil.which("w2l") is None, reason="w2l not installed")
@pytest.mark.parametrize(
    "paragraph,expected",
    [
        ("Smile \U0001f600 and again \U0001f680 end.", "Smile \U0001f600 and again \U0001f680 end."),
        # w2l passes literal "[DE80?]" text through, which is how a lone half reaches the unescaping
        ("lone [DE80?] half and [D83D?] another", f"lone {SURROGATE_MARKER}DE80 half and {SURROGATE_MARKER}D83D another"),
    ],
    ids=["emoji", "lone-halves"],
)
def test_doc2tex_writes_files_with_several_surrogates(tmp_path, paragraph, expected):
    write_odt(tmp_path / "in.odt", paragraph)

    proc = subprocess.run(
        [str(Path(sys.executable).parent / "doc2tex"), "in.odt"], cwd=tmp_path, capture_output=True, text=True
    )

    assert proc.returncode == 0
    assert "Unicode problem" not in proc.stdout
    for name in ("temp.tex", "chapter.tex"):
        assert expected in (tmp_path / name).read_text(encoding="utf-8")
