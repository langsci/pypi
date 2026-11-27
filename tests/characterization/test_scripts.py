"""Scripts run as subprocesses in a temp copy of data/; stdout, exit code and written files are golden."""

import re
import shutil

import pytest

from conftest import DATA, TARGET


# Behavior changed on purpose in the refactored code (sanity rules that never fired, bib normalization keeping the
# first record / authorless / unparsable records, deduplicate_bib printing every record). The goldens
# of these tests come from the new code, reviewed against the old output, and do not apply to history/old/.
_changed_in_new = pytest.mark.skipif(TARGET == "old", reason="behavior changed on purpose in the refactored code")


def _report(proc, workdir) -> str:
    # temp dir differs per run
    return f"rc={proc.returncode}\n--stdout--\n{proc.stdout}".replace(str(workdir), "<WORK>")


def _without_file_lists(report: str) -> str:
    """SanityDir.findallfiles used to print each list of files it found (e.g. "['./a.tex']").
    The print was removed on purpose; drop those lines so old and new output compare equal."""
    return "".join(
        line for line in report.splitlines(keepends=True) if not re.fullmatch(r"\[.*\]\n?", line)
    )


@_changed_in_new
def test_normalizebib(run_script, workdir, golden):
    proc = run_script("normalizebib", "sample.bib")
    golden("normalizebib.out", _report(proc, workdir))
    golden("normalizebib.sorted.bib", (workdir / "sorted.bib").read_text(encoding="utf-8"))


@_changed_in_new
def test_normalizebib_restrict(run_script, workdir, golden):
    proc = run_script("normalizebib", "sample.bib", "--restrict")
    golden("normalizebib_restrict.out", _report(proc, workdir))
    golden("normalizebib_restrict.sorted.bib", (workdir / "sorted.bib").read_text(encoding="utf-8"))


def test_normalizebib_help(run_script, workdir, golden):
    proc = run_script("normalizebib", "--help")
    # argparse prints the program name; commands will differ in it
    golden("normalizebib_help.out", re.sub(r"usage: \S+", "usage: PROG", _report(proc, workdir)))


def test_dezoterorize(run_script, workdir, golden):
    proc = run_script("dezoterorize", "zotero.bib")
    golden("dezoterorize.out", _report(proc, workdir))
    golden("dezoterorize.new.bib", (workdir / "new.bib").read_text(encoding="utf-8"))
    golden("dezoterorize.new_zotero.bib", (workdir / "new_zotero.bib").read_text(encoding="utf-8"))


@_changed_in_new
def test_deduplicate_bib(run_script, workdir, golden):
    proc = run_script("deduplicate_bib", "sample.bib")
    golden("deduplicate_bib.out", _report(proc, workdir))


@_changed_in_new
def test_fixindex(run_script, workdir, golden):
    proc = run_script("fixindex", "l", "main")
    golden("fixindex.out", _report(proc, workdir))
    golden("fixindex.main.ldx", (workdir / "main.ldx").read_text(encoding="utf-8"))
    assert (workdir / "main.ldx.bak").read_text(encoding="utf-8") == (DATA / "main.ldx").read_text(
        encoding="utf-8"
    )


def test_autoindex(run_script, workdir, golden):
    proc = run_script("autoindex")
    golden("autoindex.out", _report(proc, workdir))
    for name in ("ch1.tex", "ch2.tex"):
        golden(f"autoindex.{name}", (workdir / "indexed" / name).read_text(encoding="utf-8"))


@_changed_in_new
def test_sanitylocal(run_script, workdir, golden):
    proc = run_script("sanitylocal", ".", cwd=workdir / "sanity")
    golden("sanitylocal.out", _without_file_lists(_report(proc, workdir)))


@_changed_in_new
def test_sanitylocal_ignorecodes(run_script, workdir, golden):
    proc = run_script("sanitylocal", ".", "818734398", "126435714", cwd=workdir / "sanity")
    golden("sanitylocal_ignore.out", _without_file_lists(_report(proc, workdir)))


@_changed_in_new
def test_normalizebib_real(run_script, workdir, golden):
    proc = run_script("normalizebib", "real/test.bib")
    golden("real_normalizebib.out", _report(proc, workdir))
    golden("real_normalizebib.sorted.bib", (workdir / "sorted.bib").read_text(encoding="utf-8"))


@_changed_in_new
def test_deduplicate_bib_real(run_script, workdir, golden):
    proc = run_script("deduplicate_bib", "real/test.bib")
    golden("real_deduplicate_bib.out", _report(proc, workdir))


def test_dezoterorize_real(run_script, workdir, golden):
    # the script writes new_<argument>, so the argument must not contain a directory
    proc = run_script("dezoterorize", "test.bib", cwd=workdir / "real")
    golden("real_dezoterorize.out", _report(proc, workdir))
    golden("real_dezoterorize.new.bib", (workdir / "real/new.bib").read_text(encoding="utf-8"))
    golden("real_dezoterorize.new_test.bib", (workdir / "real/new_test.bib").read_text(encoding="utf-8"))


@_changed_in_new  # keys of two-author references (F40)
@pytest.mark.skipif(shutil.which("w2l") is None, reason="w2l not installed")
def test_doc2tex_real_odt(run_script, workdir, golden):
    """odt input skips soffice; only w2l is needed."""
    proc = run_script("doc2tex", "--converter", "w2l", "test.odt", cwd=workdir / "real")
    # w2l echoes the input path; the new code gives it an absolute path
    golden("real_doc2tex.out", _report(proc, workdir).replace("<WORK>/real/", ""))
    for name in ("temporig.tex", "temp.tex", "chapter.tex"):
        golden(f"real_doc2tex.{name}", (workdir / "real" / name).read_text(encoding="utf-8"))
