"""Build one single-file Linux binary per command and per script with PyInstaller.

    python packaging/build_binaries.py --list
    python packaging/build_binaries.py --outdir dist/bin            # build all
    python packaging/build_binaries.py --only normalizebib refubium # build some
    python packaging/build_binaries.py --smoke --outdir dist/bin    # compare each binary with its Python script

One binary per function (decision of the maintainer): the installed commands (`[project.scripts]` in
`pyproject.toml`) and every plain script below `scripts/`. Run this inside a venv in which `langsci`
(with the extras of the scripts, see `pip install ".[all]"`) and `pyinstaller` are installed. Build on the
oldest Linux the binaries must run on (see history/notes/binaries_strategy.md).
"""

import argparse
import hashlib
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the top directory of the repository
SCRIPTS = ROOT / "scripts"


@dataclass(frozen=True)
class Target:
    name: str  # name of the binary
    kind: str  # "command" or "script"
    source: str  # "package.module:function" for a command, a path for a script

    @property
    def script_path(self) -> Path:
        assert self.kind == "script"
        return Path(self.source)


def discover() -> list[Target]:
    """All commands and scripts, sorted by name; raises if two have the same name."""
    with open(ROOT / "pyproject.toml", "rb") as pyproject:
        commands = tomllib.load(pyproject)["project"]["scripts"]
    targets = [Target(name, "command", entry) for name, entry in commands.items()]
    for path in sorted(SCRIPTS.rglob("*.py")):
        targets.append(Target(path.stem, "script", str(path)))
    names = [t.name for t in targets]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(f"binary names are not unique: {duplicates}")
    return sorted(targets, key=lambda t: t.name)


# PyInstaller follows every import, also the optional ones (`try: import numpy`) of the packages in the build venv. Measured on 2026-11-17: sanitylocal 33.5 -> 15.9 MB
# without numpy (Pillow's optional import), generate_ku 45 -> 28 MB, the rest of it the 4.6 MB (compressed) of cryptography that pypdf imports for AES-encrypted PDFs.
# Only the tools that plot need numpy and matplotlib. Nothing here changes what a tool does, except that pypdf cannot open AES-encrypted PDFs (proofreading_email).
EXCLUDE = ("tkinter", "setuptools", "pkg_resources", "distutils", "cryptography", "pycurl")
NEEDS_NUMPY = frozenset({"downloadstats", "proofreadingdensity"})


def excluded_modules(name: str) -> tuple[str, ...]:
    return EXCLUDE if name in NEEDS_NUMPY else (*EXCLUDE, "numpy")


def _entry_file(target: Target, workdir: Path) -> Path:
    """The file PyInstaller is given: the script itself, or a shim that calls the command's function"""
    if target.kind == "script":
        return target.script_path
    module, function = target.source.split(":")
    shim = workdir / f"{target.name}_entry.py"
    shim.write_text(f"import sys\nfrom {module} import {function}\nsys.exit({function}())\n", encoding="utf-8")
    return shim


def build(target: Target, outdir: Path) -> Path:
    with tempfile.TemporaryDirectory(prefix=f"pyi-{target.name}-") as work:
        workdir = Path(work)
        entry = _entry_file(target, workdir)
        command = [
            sys.executable, "-m", "PyInstaller", "--onefile", "--noconfirm", "--clean",
            "--name", target.name,
            "--distpath", str(outdir),
            "--workpath", str(workdir / "build"),
            "--specpath", str(workdir),
            "--collect-data", "langsci",  # data files (books.csv, ...), not only modules
            *[arg for module in excluded_modules(target.name) for arg in ("--exclude-module", module)],
            str(entry),
        ]
        result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"building {target.name} failed:\n{result.stderr[-2000:]}")
    return outdir / target.name


def _last_line(text: str) -> str:
    """Last line of the output; PyInstaller's own "[PYI-nnn:ERROR] Failed to execute script" line is ignored"""
    lines = [line for line in text.strip().splitlines() if line.strip() and not line.startswith("[PYI-")]
    return re.sub(r"\s+", " ", lines[-1]) if lines else ""


# scripts whose top-level code does real work at once, so `--help` is not a harmless start check
SMOKE_SKIP = {
    "analyzepaperhive": "starts querying PaperHive for 334 books as soon as it runs; --help does not stop it",
    "getforthcoming": "starts requesting 200 book pages as soon as it runs; --help does not stop it",
}


def smoke(target: Target, outdir: Path) -> str | None:
    """Run the Python original and the binary with `--help`; return a problem description or None.

    Both must end the same way (exit status and last line of output; only the program name differs).
    Commands and scripts are run in an empty temporary directory.
    """
    binary = (outdir / target.name).resolve()  # the checks run in another directory
    if not binary.exists():
        return "binary missing"
    if target.kind == "command":
        original = [sys.executable, "-c", f"import sys; from {target.source.split(':')[0]} import "
                    f"{target.source.split(':')[1]} as f; sys.exit(f())", "--help"]
    else:
        original = [sys.executable, str(target.script_path), "--help"]
    with tempfile.TemporaryDirectory(prefix="smoke-") as cwd:
        try:
            expected = subprocess.run(original, capture_output=True, text=True, cwd=cwd, timeout=60)
            actual = subprocess.run([str(binary), "--help"], capture_output=True, text=True, cwd=cwd, timeout=60)
        except subprocess.TimeoutExpired:
            return "timeout"
    norm = lambda r: (r.returncode, _last_line(r.stdout + "\n" + r.stderr))  # noqa: E731
    if norm(expected) != norm(actual):
        return f"python {norm(expected)} != binary {norm(actual)}"
    return None


DESCRIPTIONS = {
    "analyzepaperhive": "PaperHive comment statistics for book IDs 16-349; writes paperhive.json",
    "assignproofreaders": "template e-mails for community proofreaders (GITHUBID AUTHOR; reads chapternames and assignments)",
    "autoindex": "adds \\ili{} / \\isi{} index markup to chapters/*.tex (reads locallanguages.txt and localsubjectterms.txt)",
    "bodxml2": "book-on-demand ordering files (MasteringOrder xml and zip) for a book ID",
    "cldf2imtvault": "examples of a CLDF examples.csv (INEL, Glossa, CLLD, Open Text Collections: --otc N) into JSON for the example store (FILE [--out DIR])",
    "cleanse_eaf": "removes the text, names and paths from ELAN files so that they can be shared: masks or salt-hashes the annotations (INPUT_DIR OUTPUT_DIR [--salt S | --empty] [--keep-metadata])",
    "deduplicate_bib": "prints a bib file with duplicate records merged (FILE.bib)",
    "dezoterorize": "turns Zotero keys into LangSci keys (FILE.bib)",
    "doc2tex": "converts odt/docx/doc to LaTeX (FILE); needs w2l, and soffice for docx/doc",
    "downloadstats": "adds up the download reports (OMP, OAPEN, Zenodo, history) and writes plots and tables (--dir DIR)",
    "eafsurvey": "surveys a directory of ELAN files: what the tools find in them (counts by category, one CSV row per file; DIR [--csv F] [--languages any])",
    "eaf2cldf": "glossed sentences from ELAN files as a CLDF table and LaTeX (FILE.eaf... [--out DIR] [--languages en|any] [--latex examples|lines|columns|pages|translation])",
    "flex2cldf": "glossed phrases from FLEx text exports as a CLDF table and LaTeX (FILE.flextext... [--out DIR] [--latex ...])",
    "extractgll": "extracts interlinear glossed examples from the tex files of the books into JSON",
    "fixindex": "fixes the sorting of the XeLaTeX index files main.adx/.ldx/.sdx in place",
    "generate_catalog": "tab-separated catalog table of the books (--chapters adds chapter rows)",
    "generate_ebsco": "EBSCO eBooks spreadsheet from the book data (needs the EBSCO template)",
    "generate_distributors": "Scopus, ProQuest and EBSCO files in one go for the books published in a year (--year, --template)",
    "generate_ku": "KU csv of all books published this year (--year for another year; --format xlsx for the sheet)",
    "generate_proquest": "ProQuest ONIX files (3.0 or 2.1) from the book data",
    "generate_scopus": "Scopus ONIX files from the book data",
    "generate_vlb": "VLB ONIX files from the book data",
    "getforthcoming": "lists title and creators of the forthcoming books",
    "integrate_entities": "merges the example JSON with the Wikidata closure into fulljson/",
    "normalizebib": "normalizes a bib file and writes sorted.bib (FILE.bib [--restrict])",
    "proofreading_email": "prints the e-mail asking proofreaders to take chapters",
    "proofreadingdensity": "PaperHive comments per page of a book (ID): ID.tsv and a plot",
    "proofreadingqueue": "prints the HTML list items for the proofreading page (IDs)",
    "refubium": "prints title, series, creators, DOI and URL of books (IDs) for the Refubium deposit",
    "registerzenodo": "registers a book and its chapters with Zenodo (reads zenodo.token)",
    "sanitygit": "clones or pulls a GitHub/Overleaf repository and checks it against the LangSci guidelines",
    "sanitylocal": "checks a local project directory against the LangSci guidelines",
    "transitiveclosure": "Wikidata superclasses.json -> closure.csv",
    "validate_onix": "checks ONIX files against the official EDItEUR schemas (--fetch downloads them; ONIX 2.1 needs java)",
    "wikicite": "prints a Wikipedia Cite book reference for a book ID",
    "wikidatagraph": "retrieves all Wikidata superclasses of the IDs in wikidata_ids into superclasses.json",
}


def package(targets: list[Target], bindir: Path, destdir: Path) -> Path:
    """Collect built binaries for download: the binaries, README.txt, SHA256SUMS, and one tar.gz with all of it."""
    missing = [t.name for t in targets if not (bindir / t.name).is_file()]
    if missing:
        raise FileNotFoundError(f"not built: {missing}")
    undescribed = [t.name for t in targets if t.name not in DESCRIPTIONS]
    if undescribed:
        raise ValueError(f"no description for: {undescribed}")
    with open(ROOT / "pyproject.toml", "rb") as pyproject:
        version = tomllib.load(pyproject)["project"]["version"]
    destdir.mkdir(parents=True, exist_ok=True)
    rows = "\n".join(f"  {t.name:22} {DESCRIPTIONS[t.name]}" for t in targets)
    system = platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    readme = (
        f"LangSci tools {version}, Linux x86-64, standalone (no Python needed)\n\n"
        "Each file is one program. Make it executable (chmod +x NAME) and run NAME --help. The tools work on the\n"
        f"files in the current directory and write their results there. They were built on {system} and need a\n"
        "glibc not older than that system's.\n\n"
        "Not included, install separately where needed: w2l (Java) and LibreOffice/soffice for doc2tex, git for sanitygit.\n"
        "Tools that talk to langsci-press.org, Zenodo, PaperHive, Glottolog, Wikidata or a NERD service need network access.\n"
        "Check the files with: sha256sum -c SHA256SUMS\n\n" + rows + "\n"
    )
    for t in targets:
        shutil.copy2(bindir / t.name, destdir / t.name)
    (destdir / "README.txt").write_text(readme, encoding="utf-8")
    archive = destdir / f"langsci-tools-{version}-linux-{platform.machine()}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(destdir / "README.txt", arcname="README.txt")
        for t in targets:
            tar.add(destdir / t.name, arcname=t.name)
    sums = [
        f"{hashlib.sha256((destdir / name).read_bytes()).hexdigest()}  {name}"
        for name in sorted([t.name for t in targets] + ["README.txt", archive.name])
    ]
    (destdir / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return archive


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--outdir", type=Path, default=Path("dist/bin"))
    parser.add_argument("--only", nargs="+", metavar="NAME", help="build only these binaries")
    parser.add_argument("--list", action="store_true", help="list the binaries and exit")
    parser.add_argument("--smoke", action="store_true", help="compare existing binaries with the Python originals")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--package", type=Path, metavar="DIR", help="collect the built binaries from --outdir into DIR "
                        "for download: the binaries, README.txt, SHA256SUMS and one tar.gz of everything")
    args = parser.parse_args(argv)

    targets = discover()
    if args.only:
        unknown = set(args.only) - {t.name for t in targets}
        if unknown:
            parser.error(f"unknown names: {sorted(unknown)}")
        targets = [t for t in targets if t.name in args.only]
    if args.list:
        for t in targets:
            print(f"{t.name:28} {t.kind:8} {t.source}")
        return 0

    args.outdir.mkdir(parents=True, exist_ok=True)
    failed = 0
    if args.package:
        archive = package(targets, args.outdir, args.package)
        print(f"packaged {len(targets)} binaries in {args.package} ({archive.name})")
        return 0
    if args.smoke:
        for t in targets:
            if t.name in SMOKE_SKIP:
                print(f"skip {t.name}: {SMOKE_SKIP[t.name]}")
                continue
            problem = smoke(t, args.outdir)
            print(f"{'FAIL' if problem else 'ok  '} {t.name}" + (f": {problem}" if problem else ""))
            failed += bool(problem)
        return 1 if failed else 0

    def one(t: Target):
        try:
            return t, build(t, args.outdir), None
        except Exception as error:  # report all failures, not only the first
            return t, None, error

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for t, binary, error in pool.map(one, targets):
            if error:
                failed += 1
                print(f"FAIL {t.name}: {error}")
            else:
                print(f"ok   {t.name}  {binary.stat().st_size / 1e6:5.1f} MB")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
