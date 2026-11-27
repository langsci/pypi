import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "bibscripts" / "deduplicate_bib.py"


def dedup(tmp_path, text: str) -> str:
    bib = tmp_path / "in.bib"
    bib.write_text(text, encoding="utf-8")
    proc = subprocess.run([sys.executable, "-W", "ignore", str(SCRIPT), str(bib)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def test_every_unmerged_record_is_printed_and_the_rest_is_kept(tmp_path):
    text = (
        "@book{A2001,\n  author = {A, A},\n  title = {First},\n  year = {2001}\n}\n\n"
        "@book{B2001,\n  author = {A, A},\n  title = {Second},\n  year = {2001}\n}\n\n"
        "@incollection{C2002,\n  crossref = {X2000},\n  title = {Chapter},\n  year = {2002}\n}\n\n"
        '@string{foo = "bar"}\n\n'
        "@book{NoYear,\n  author = {D, D},\n  title = {Undated}\n}\n"
    )
    out = dedup(tmp_path, text)
    for expected in ("@book{A2001", "@book{B2001", "@incollection{C2002", '@string{foo = "bar"}', "@book{NoYear"):
        assert expected in out
    assert "@@" not in out


def test_duplicates_are_merged_keeping_the_longer_value_of_each_field_and_both_keys(tmp_path):
    text = (
        "@book{A2001,\n  author = {A, A},\n  title = {The Grammar},\n  year = {2001},\n"
        "  publisher = {Cambridge University Press}\n}\n\n"
        "@book{A2001a,\n  author = {A, A},\n  title = {The {G}rammar},\n  year = {2001},\n"
        "  publisher = {CUP},\n  address = {Cambridge},\n  ids = {Old2001}\n}\n"
    )
    out = dedup(tmp_path, text)
    assert out.count("@book{") == 1
    assert "@book{A2001," in out
    assert "publisher= {Cambridge University Press}" in out  # the shorter value of the later record does not win
    assert "address= {Cambridge}" in out  # a field only the later record has is added
    assert "title= {The {G}rammar}" in out  # the title with more braces protects capitalization
    assert "ids= {A2001a, Old2001}" in out  # the key of the dropped record stays citable
