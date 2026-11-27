"""T5 of history/notes/pandoc_strategy.md section 9: does the LaTeX of the pandoc route compile?

    python pandoc_t5.py CORPUS_DIR [--sample N] [--files a.odt,b.docx | --list FILE] [--out DIR] [--no-compile] [--timeout SECONDS]

CORPUS_DIR holds the manuscripts in `odt/` (as for `pandoc_run.py`). A stratified sample is converted with the pandoc backend, put into the LangSci skeleton
(`Document.ziptex`) and compiled with `xelatex` (one run, `-interaction=nonstopmode`, shell escape off). The criterion is **no LaTeX error** in the log (a line that
starts with `!`); overfull boxes and warnings are fine. A project that has no `xelatex` on the PATH is only converted (`--no-compile` does the same on purpose).

The sample (`--sample`, default 25) is chosen from `odt_features.csv` (beside this file): for every language and every feature column (tables, nested tables, footnotes,
images, OLE objects, EMF/WMF, formulas, tracked changes, underline, colour, lists, cross-reference fields, shapes, comments) the smallest manuscript that has it, up to the
number asked for, never one above 3 MB. Output: `OUT/report.txt` (one line per file: errors, the first error with its context) and the projects in `OUT/<name>/`.

The LangSci class needs a TeX Live with xetex, biblatex, gb4e (langsci-gb4e), tabularx, ulem, pgfplots ... as installed by `web/deploy/install.sh`; this is not
a test that runs without it (a missing package is reported as the error that it is: read the first error before blaming the conversion).
"""

import argparse
import csv
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

FEATURES = ["tables", "nested_tables", "footnotes", "images", "ole_objects", "wmf_emf", "formulas", "tracked_changes", "underline", "color", "lists",
            "field_refs", "shapes", "comments"]  # fmt: skip
MAX_KB = 3000


def sample(rows: list[dict], count: int) -> list[str]:
    """The manuscripts that cover every language and every feature with the smallest file, at most `count`."""
    rows = [r for r in rows if int(r["size_kb"] or 0) <= MAX_KB and int(r["words"] or 0) >= 200]
    rows.sort(key=lambda r: int(r["size_kb"]))
    chosen: list[str] = []

    def take(predicate):
        for row in rows:
            if predicate(row):
                if row["odt"] not in chosen:
                    chosen.append(row["odt"])
                return

    for language in sorted({r["language"] for r in rows}):
        take(lambda r, language=language: r["language"] == language)
    for feature in FEATURES:
        take(lambda r, feature=feature: int(r[feature] or 0) > 0)
    return chosen[:count]


def errors_of(log: str) -> list[str]:
    """The LaTeX errors of a log: each line that starts with `!`, with the two lines that follow (the line number and the context)."""
    lines = log.splitlines()
    found = []
    for i, line in enumerate(lines):
        if line.startswith("!"):
            found.append(" | ".join(x.strip() for x in lines[i : i + 3]))
    return found


def compile_project(project: Path, timeout: int) -> tuple[bool, str]:
    """`(compiled, log)`: one xelatex run in the project directory."""
    environment = {"PATH": str(Path(shutil.which("xelatex")).parent) + ":/usr/bin:/bin", "HOME": str(project), "TEXMFVAR": str(project / ".texmf-var"), "TEXMFCACHE": str(project / ".texmf-var")}
    try:
        run = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-no-shell-escape", "main.tex"], cwd=project, env=environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return False, f"! the run took longer than {timeout} seconds"
    log = run.stdout.decode("utf-8", "replace")
    return (project / "main.pdf").is_file(), log


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--sample", type=int, default=25)
    parser.add_argument("--files", help="comma-separated names in CORPUS/odt instead of the sample (a name with a comma needs --list)")
    parser.add_argument("--list", type=Path, help="a file with one name in CORPUS/odt on each line, instead of the sample")
    parser.add_argument("--out", type=Path, default=Path(tempfile.mkdtemp(prefix="langsci-t5-")))
    parser.add_argument("--no-compile", action="store_true")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()

    from langsci.conversion.convertertools import convert
    from langsci.conversion.pandoc import ProgramMissing  # noqa: F401  (a missing pandoc stops the run with its own message)

    with open(HERE / "odt_features.csv", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if args.list:
        names = [line for line in args.list.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        names = args.files.split(",") if args.files else sample(rows, args.sample)
    skeleton = HERE.parents[1] / "src" / "langsci" / "conversion" / "skeleton"
    compile_it = not args.no_compile and shutil.which("xelatex") is not None
    if not args.no_compile and not compile_it:
        print("xelatex is not on the PATH: the files are only converted", file=sys.stderr)
    args.out.mkdir(parents=True, exist_ok=True)
    report, failed = [], 0
    for name in names:
        source = args.corpus / "odt" / name
        project = args.out / re.sub(r"\W+", "_", Path(name).stem)
        work = project.with_suffix(".work")
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        (work / "zip").mkdir()
        try:
            document = convert(str(source), wd=str(work), tmpdir=str(work), converter="pandoc")
            document.ziptex(skeletondir=str(skeleton), outdir=str(work / "zip"), workdir=str(work))
        except Exception as error:  # noqa: BLE001 - a conversion that fails is a result of this test
            report.append(f"{name}: CONVERSION FAILED: {type(error).__name__}: {str(error)[:200]}")
            failed += 1
            continue
        shutil.rmtree(project, ignore_errors=True)
        shutil.copytree(work / "skeleton", project)
        if not compile_it:
            report.append(f"{name}: converted ({len(document.modtext)} characters), not compiled")
            continue
        compiled, log = compile_project(project, args.timeout)
        errors = errors_of(log)
        if errors or not compiled:
            failed += 1
        report.append(f"{name}: {'OK' if compiled and not errors else 'FAILED'}, {len(errors)} error(s)" + (f"; first: {errors[0][:300]}" if errors else ""))
    (args.out / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"{len(names)} files, {failed} failed; projects and report in {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
