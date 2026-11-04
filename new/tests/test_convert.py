import os
import shutil
import subprocess
import sys

import pytest

from langsci.conversion.convertertools import convert

needs_w2l = pytest.mark.skipif(shutil.which("w2l") is None, reason="w2l not installed")
needs_soffice = pytest.mark.skipif(shutil.which("soffice") is None, reason="soffice not installed")


@needs_w2l
def test_odt_with_awkward_path_is_converted_without_changing_the_working_directory(tmp_path, make_odt):
    # the directory contains "odt" and "doc", the file name quotes, spaces and shell metacharacters
    directory = tmp_path / "doctor odt files"
    directory.mkdir()
    odt = directory / "it's a \"test\" $(x) `y`.odt"
    make_odt(odt, "Swahili is spoken in Africa.")
    before = os.getcwd()

    doc = convert(str(odt), wd=str(tmp_path), tmpdir=str(directory))

    assert "Swahili is spoken in Africa." in doc.modtext
    assert os.getcwd() == before
    assert (directory / "it's a \"test\" $(x) `y`.tex").exists()


@needs_w2l
@needs_soffice
@pytest.mark.parametrize("extension", ["docx", "doc"])
def test_docx_and_doc_are_converted_via_soffice(tmp_path, make_odt, extension):
    directory = tmp_path / "doctor"  # a directory name containing "doc"
    directory.mkdir()
    make_odt(directory / "in.odt", "Quechua has verb agreement.")
    subprocess.run(
        ["soffice", "--headless", "--convert-to", extension, "--outdir", str(directory), str(directory / "in.odt")],
        check=True,
        capture_output=True,
    )
    (directory / "in.odt").unlink()
    before = os.getcwd()

    doc = convert(str(directory / f"in.{extension}"), wd=str(tmp_path))

    assert "Quechua has verb agreement." in doc.modtext
    assert os.getcwd() == before
    assert (directory / "in.odt").exists() and (directory / "in.tex").exists()


@needs_w2l
def test_unknown_extension_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        convert(str(tmp_path / "x.pdf"), wd=str(tmp_path))


@needs_w2l
def test_ipa_warning_does_not_depend_on_the_hash_seed(tmp_path, make_odt):
    make_odt(tmp_path / "ipa.odt", "Vowels \u0251 \u025b \u026a \u0254 \u028a \u0259 \u0268 \u0289 end.")
    code = (
        "import sys; from langsci.conversion.convertertools import convert; "
        "d = convert('ipa.odt', wd='.', tmpdir='.'); print(d.modtext.splitlines()[0])"
    )

    def first_line(seed: str) -> str:
        env = {**os.environ, "PYTHONHASHSEED": seed}
        return subprocess.run(
            [sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, check=True
        ).stdout.strip().splitlines()[-1]

    lines = {first_line(seed) for seed in ("1", "2", "3", "4")}
    assert len(lines) == 1
    assert "ATTENTION" in lines.pop()
