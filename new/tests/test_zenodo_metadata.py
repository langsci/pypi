"""registerzenodo reads localmetadata.tex: both ISBN commands are understood, comments are ignored, missing fields stop the run
with a message that says what to write."""

import subprocess
import sys
from pathlib import Path

import pytest

from langsci.services.zenodo import Book, MetadataError

COMPLETE = r"""\title{A Grammar}
\author{Ann Smith \and Bob Jones}
\BackBody{The blurb.}
@ISBN@
\BookDOI{10.5281/zenodo.1}
"""


def read(tmp_path, monkeypatch, text):
    (tmp_path / "localmetadata.tex").write_text(text, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    book = Book.__new__(Book)  # the metadata only: no chapters, no network
    book.getBookMetadata()
    return book


@pytest.mark.parametrize(
    "isbn_line",
    [r"\renewcommand{\lsISBNdigital}{978-3-98554-001-1}", r"\ISBNdigital{978-3-98554-001-1}", r"\renewcommand {\lsISBNdigital} {978-3-98554-001-1}"],
)
def test_both_isbn_forms_are_read(tmp_path, monkeypatch, isbn_line):
    book = read(tmp_path, monkeypatch, COMPLETE.replace("@ISBN@", isbn_line))
    assert book.digitalisbn == "978-3-98554-001-1" and book.bookDOI == "10.5281/zenodo.1"
    assert book.title == "A Grammar" and book.authors == ["Ann Smith", "Bob Jones"] and book.abstract == "The blurb."


def test_commented_out_lines_do_not_count(tmp_path, monkeypatch):
    text = COMPLETE.replace("@ISBN@", "%\\ISBNdigital{978-3-1}\n\\ISBNdigital{978-3-2}")
    assert read(tmp_path, monkeypatch, text).digitalisbn == "978-3-2"  # not the commented one
    with pytest.raises(MetadataError, match=r"book DOI: not found. Add \\BookDOI"):
        read(tmp_path, monkeypatch, text.replace(r"\BookDOI{10.5281/zenodo.1}", r"% \BookDOI{10.5281/zenodo.1}"))


def test_every_missing_required_field_is_named_with_what_to_write(tmp_path, monkeypatch):
    with pytest.raises(MetadataError) as error:
        read(tmp_path, monkeypatch, "% nothing here\n")
    message = str(error.value)
    assert message.startswith("localmetadata.tex is incomplete; cannot register:")
    for expected in ("title: not found. Add \\title{...}", "author: not found. Add \\author{...}", "blurb: not found. Add \\BackBody{...}",
                     "digital ISBN: not found. Add \\ISBNdigital{...} or \\renewcommand{\\lsISBNdigital}{...}", "book DOI: not found. Add \\BookDOI{...}"):
        assert expected in message


def test_empty_and_placeholder_values_fail_too(tmp_path, monkeypatch):
    text = (
        "\\title{Change your booktitle in localmetadata.tex}\n\\author{Change author in localmetadata.tex}\n\\BackBody{Change your blurb in localmetadata.tex}\n"
        "\\renewcommand{\\lsISBNdigital}{000-0-000000-00-0}\n\\BookDOI{}\n"
    )
    with pytest.raises(MetadataError) as error:
        read(tmp_path, monkeypatch, text)
    lines = str(error.value).splitlines()[1:]
    assert len(lines) == 5 and all("placeholder" in line for line in lines[:4]) and "book DOI: empty" in lines[4]


def test_the_script_prints_the_message_and_exits_with_status_1(tmp_path):
    (tmp_path / "localmetadata.tex").write_text("\\title{T}\n", encoding="utf-8")
    (tmp_path / "main.tex").write_text("", encoding="utf-8")
    script = Path(__file__).parents[1] / "scripts" / "zenodotools" / "registerzenodo.py"
    result = subprocess.run([sys.executable, str(script)], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1 and "author: not found" in result.stderr and "Traceback" not in result.stderr
