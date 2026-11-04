import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from langsci.conversion.convertertools import SURROGATE_MARKER, Document, replace_surrogates


def test_every_surrogate_is_replaced():
    text = "a\ud83db\ude00c\udc00"
    result = replace_surrogates(text)
    assert result == f"a{SURROGATE_MARKER}b{SURROGATE_MARKER}c{SURROGATE_MARKER}"
    result.encode("utf-8")


def test_text_without_surrogates_is_unchanged():
    text = "Smile \U0001f600 \u00e9 \ue000 plain"
    assert replace_surrogates(text) == text


def test_document_replaces_w2l_surrogate_escapes():
    doc = Document("", "", "", "", "x [D83D?][DE00?] y [DE80?]")
    assert doc.modtext.count(SURROGATE_MARKER) == 3
    doc.modtext.encode("utf-8")
    assert doc.papertext.count(SURROGATE_MARKER) == 3


@pytest.mark.skipif(shutil.which("w2l") is None, reason="w2l not installed")
def test_doc2tex_writes_file_with_several_surrogates(tmp_path):
    ns = (
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
    )
    content = (
        f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns} office:version="1.2">'
        "<office:body><office:text><text:p>Smile \U0001f600 and again \U0001f680 end.</text:p>"
        "</office:text></office:body></office:document-content>"
    )
    manifest = (
        '<?xml version="1.0" encoding="UTF-8"?><manifest:manifest '
        'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
        '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.text"/>'
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/></manifest:manifest>'
    )
    odt = tmp_path / "emoji.odt"
    with zipfile.ZipFile(odt, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/manifest.xml", manifest)
        z.writestr("content.xml", content)

    proc = subprocess.run(
        [str(Path(sys.executable).parent / "doc2tex"), odt.name], cwd=tmp_path, capture_output=True, text=True
    )

    assert proc.returncode == 0
    assert "Unicode problem" not in proc.stdout
    temp = (tmp_path / "temp.tex").read_text(encoding="utf-8")
    assert temp.count(SURROGATE_MARKER) == 4  # two characters, each a surrogate pair
    assert (tmp_path / "chapter.tex").read_text(encoding="utf-8").count(SURROGATE_MARKER) == 4
