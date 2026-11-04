"""Scripts run as subprocesses in a temp copy of data/; stdout, exit code and written files are golden."""

import re

from conftest import DATA


def _report(proc, workdir) -> str:
    # temp dir differs per run
    return f"rc={proc.returncode}\n--stdout--\n{proc.stdout}".replace(str(workdir), "<WORK>")


def test_normalizebib(run_script, workdir, golden):
    proc = run_script("normalizebib", "sample.bib")
    golden("normalizebib.out", _report(proc, workdir))
    golden("normalizebib.sorted.bib", (workdir / "sorted.bib").read_text(encoding="utf-8"))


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


def test_deduplicate_bib(run_script, workdir, golden):
    proc = run_script("deduplicate_bib", "sample.bib")
    golden("deduplicate_bib.out", _report(proc, workdir))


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


def test_sanitylocal(run_script, workdir, golden):
    proc = run_script("sanitylocal", ".", cwd=workdir / "sanity")
    golden("sanitylocal.out", _report(proc, workdir))


def test_sanitylocal_ignorecodes(run_script, workdir, golden):
    proc = run_script("sanitylocal", ".", "818734398", "126435714", cwd=workdir / "sanity")
    golden("sanitylocal_ignore.out", _report(proc, workdir))
