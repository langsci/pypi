"""Build the PyPI release files of `langsci` and `eldpy` with hatch, check them, and try them in a clean virtual environment.

    python packaging/build_release.py              # build, check, trial install (needs network for the dependencies)
    python packaging/build_release.py --no-trial   # build and check only

Run it with the Python of a venv in which `hatch` is installed (`pip install ".[release]"`). Writes `dist/release/langsci/` and
`dist/release/eldpy/` and uploads nothing: `hatch publish` is the maintainer's step, see the end of the output and docs/publishing.md.

The web services are not part of these packages (they are the project `web/`, installed by web/deploy/install.sh, which takes `langsci` from a path or from PyPI).

What is checked:
- metadata: name, version, license, README are in the wheel and the sdist;
- neither the wheel nor the sdist has anything of the web services: no `langsci_web`, no Flask;
- every data file below `src/langsci/` (CSV, templates, skeleton, ...) is in the wheel, nothing from the working directory (`.env`, `test_input`) is;
- in a new venv, the two wheels install, `langsci` imports with its data, and `eldpy` turns a small ELAN file into CSV and LaTeX.
"""

import argparse
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the top directory of the repository: the package langsci
ELDPY = ROOT / "eldpy"
RELEASE = ROOT / "dist" / "release"  # the other files of dist/ (binaries) stay
FORBIDDEN = (".env", "test_input", "pseudorun", ".pem", "token")

SMOKE = '''
import csv, io, sys, tempfile
from pathlib import Path

import eldpy, langsci

assert "site-packages" in langsci.__file__ and "site-packages" in eldpy.__file__, (langsci.__file__, eldpy.__file__)
site = Path(langsci.__file__).parent  # the data directories, looked at without importing the packages
for package, name in (("catalog", "data"), ("elan", "data"), ("conversion", "skeleton")):
    assert any((site / package / name).iterdir()), (package, name)
assert not (site / "web").exists(), "the web application is not part of the PyPI package"

EAF = """<?xml version="1.0" encoding="UTF-8"?>
<ANNOTATION_DOCUMENT AUTHOR="" DATE="2020-01-01T00:00:00+00:00" FORMAT="3.0" VERSION="3.0">
<HEADER MEDIA_FILE="" TIME_UNITS="milliseconds"/>
<TIME_ORDER><TIME_SLOT TIME_SLOT_ID="ts1" TIME_VALUE="0"/><TIME_SLOT TIME_SLOT_ID="ts2" TIME_VALUE="1000"/></TIME_ORDER>
<TIER LINGUISTIC_TYPE_REF="tx" TIER_ID="tx"><ANNOTATION><ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="ts1" TIME_SLOT_REF2="ts2"><ANNOTATION_VALUE>ba-ka tu lo</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION></TIER>
<TIER LINGUISTIC_TYPE_REF="wd" PARENT_REF="tx" TIER_ID="words"><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a2" ANNOTATION_REF="a1"><ANNOTATION_VALUE>ba-ka</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a3" ANNOTATION_REF="a1"><ANNOTATION_VALUE>tu</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a4" ANNOTATION_REF="a1"><ANNOTATION_VALUE>lo</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION></TIER>
<TIER LINGUISTIC_TYPE_REF="gloss" PARENT_REF="words" TIER_ID="gl"><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a5" ANNOTATION_REF="a2"><ANNOTATION_VALUE>child-PL</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a6" ANNOTATION_REF="a3"><ANNOTATION_VALUE>go</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a7" ANNOTATION_REF="a4"><ANNOTATION_VALUE>river</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION></TIER>
<TIER LINGUISTIC_TYPE_REF="free translation" PARENT_REF="tx" TIER_ID="ft"><ANNOTATION><REF_ANNOTATION ANNOTATION_ID="a8" ANNOTATION_REF="a1"><ANNOTATION_VALUE>The children go to the river</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION></TIER>
<LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="tx" TIME_ALIGNABLE="true" GRAPHIC_REFERENCES="false"/>
<LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="wd" CONSTRAINTS="Symbolic_Subdivision" TIME_ALIGNABLE="false" GRAPHIC_REFERENCES="false"/>
<LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="gloss" CONSTRAINTS="Symbolic_Association" TIME_ALIGNABLE="false" GRAPHIC_REFERENCES="false"/>
<LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="free translation" CONSTRAINTS="Symbolic_Association" TIME_ALIGNABLE="false" GRAPHIC_REFERENCES="false"/>
</ANNOTATION_DOCUMENT>"""

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "text.eaf"
    path.write_text(EAF, encoding="utf-8")
    eaf = eldpy.ElanFile(path)
    eaf.populate()
    rows = eaf.examples()
assert len(rows) == 1, rows
assert rows[0].gloss == "child-PL\\tgo\\triver", rows[0]
assert list(csv.reader(io.StringIO(eldpy.to_csv(rows))))[1][3] == "child-PL\\tgo\\triver"
assert "\\\\gll" in eldpy.to_tex(rows, output_type="examples")
print("smoke ok: langsci and eldpy from", Path(langsci.__file__).parents[1])
'''


def _metadata_and_names(path: Path) -> tuple[str, list[str]]:
    """The METADATA (wheel) or PKG-INFO (sdist) text and the names of the files in the archive."""
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            return next(archive.read(n).decode() for n in names if n.endswith(".dist-info/METADATA")), names
    with tarfile.open(path) as archive:
        names = archive.getnames()
        return archive.extractfile(f"{names[0].split('/')[0]}/PKG-INFO").read().decode(), names


def check_metadata(files: list[Path], license_expression: str = "MIT") -> None:
    """Name, version, license and README are in every file; nothing of the web services is."""
    for path in files:
        metadata, names = _metadata_and_names(path)
        header = metadata.split("\n\n", 1)[0]
        for field in ("Name: ", "Version: ", "Summary: ", f"License-Expression: {license_expression}"):
            if not re.search(rf"^{re.escape(field)}", header, flags=re.MULTILINE):
                raise SystemExit(f"{path.name}: no '{field.strip()}' in the metadata")
        if len(metadata.split("\n\n", 1)[1].strip()) < 200:
            raise SystemExit(f"{path.name}: the README is not in the metadata")
        if not any(n.endswith("LICENSE") for n in names):
            raise SystemExit(f"{path.name}: no LICENSE file")
        web = [n for n in names if re.search(r"langsci_web|(^|/)web/|test_web", n)]
        flask = re.findall(r"^Requires-Dist: Flask.*$", metadata, flags=re.MULTILINE | re.IGNORECASE)
        if web or flask:
            raise SystemExit(f"{path.name} has parts of the web services: {web[:5]} {flask}")
    print("metadata ok, no web services in", ", ".join(p.name for p in files))


def run(*command, cwd=None):
    print("$", " ".join(str(c) for c in command), flush=True)
    subprocess.run([str(c) for c in command], cwd=cwd, check=True)


def build(project: Path, directory: Path) -> list[Path]:
    """`hatch build` of the project into `directory`: NAME-VERSION.tar.gz and a wheel (the directory is made empty first)."""
    shutil.rmtree(directory, ignore_errors=True)
    run(Path(sys.executable).with_name("hatch"), "build", directory, cwd=project)
    return sorted(directory.iterdir())


def check_wheel_contents(wheel: Path, source: Path) -> None:
    """Every non-Python file under src/langsci is in the wheel, and nothing that looks like a secret or test data."""
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    missing = sorted(
        str(p.relative_to(source))
        for p in (source / "langsci").rglob("*")
        if p.is_file() and p.suffix not in {".py", ".pyc"} and "__pycache__" not in p.parts and str(p.relative_to(source)) not in names
    )
    suspicious = sorted(n for n in names if any(f in n for f in FORBIDDEN))
    if missing or suspicious:
        raise SystemExit(f"{wheel.name}: data files missing from the wheel {missing[:10]} ({len(missing)}); suspicious files {suspicious}")
    print(f"{wheel.name}: {len(names)} files, all data files of src/langsci included")


def trial(wheels: list[Path]) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        venv = Path(tmp) / "venv"
        run(sys.executable, "-m", "venv", "--without-pip", venv)  # pip of this interpreter installs into it: no ensurepip needed (Debian lacks it)
        python = venv / "bin" / "python"
        run(sys.executable, "-m", "pip", "--python", python, "install", "--quiet", *wheels)
        run(python, "-c", SMOKE, cwd=tmp)  # not the checkout: the installed packages must be the ones imported
        # the commands that need no extra (or only elan and flex, which eldpy brings) load; doc2tex treats --help as a file name, so it is not run
        run(python, "-c", "from importlib.metadata import distribution\n"
            "for e in distribution('langsci').entry_points:\n"
            "    if e.name in ('doc2tex', 'normalizebib', 'eaf2cldf', 'flex2cldf'): print(e.name, e.load())", cwd=tmp)
        run(venv / "bin" / "eaf2cldf", "--help", cwd=tmp)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--no-trial", action="store_true", help="build and check, no trial install")
    options = parser.parse_args()

    langsci_files = build(ROOT, RELEASE / "langsci")
    eldpy_files = build(ELDPY, RELEASE / "eldpy")
    langsci_wheel = next(f for f in langsci_files if f.suffix == ".whl")
    eldpy_wheel = next(f for f in eldpy_files if f.suffix == ".whl")
    check_metadata(langsci_files + eldpy_files)
    check_wheel_contents(langsci_wheel, ROOT / "src")
    if not options.no_trial:
        trial([langsci_wheel, eldpy_wheel])
    print(
        "\nNothing was uploaded. To publish (langsci first, because eldpy depends on it; HATCH_INDEX_USER=__token__, HATCH_INDEX_AUTH=your token):\n"
        f"  (cd {ROOT} && hatch publish {RELEASE / 'langsci'})\n"
        f"  (cd {ELDPY} && hatch publish {RELEASE / 'eldpy'})\n"
        "A trial on test.pypi.org first: hatch publish -r test (langsci must be there before eldpy can be installed from it)."
    )


if __name__ == "__main__":
    main()
