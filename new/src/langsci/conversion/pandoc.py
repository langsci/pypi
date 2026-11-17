"""The pandoc backend: docx, doc and odt to raw LaTeX with pandoc and the LangSci filter (`data/langsci.lua`).

Routing (notes/pandoc_strategy.md, section 4):

* `.docx`: `pandoc -f docx+styles` (no LibreOffice);
* `.doc`: LibreOffice makes a docx, then as above;
* `.odt`: LibreOffice makes a docx (styles, underline and small caps survive; pandoc's own odt reader drops them), then as above;
  without LibreOffice `pandoc -f odt` is the fallback and says so in the report.

The word-processor styles of the document are classified with `langsci.conversion.styles` (data/styles.csv) and handed to the filter in a
tab-separated file; the styles that are not known come back in the report. Pictures are written to `<tmpdir>/figures`.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from importlib.resources import as_file, files
from pathlib import Path

from langsci.conversion.converter import RawConversion
from langsci.conversion.styles import UnknownStyles, classify

TIMEOUT = 180  # seconds per program run
WRITER = ["-t", "latex-smart", "--wrap=none"]  # Unicode quotes (as in the edited chapters), one paragraph per line


class ProgramMissing(FileNotFoundError):
    """pandoc (or, for doc, LibreOffice) is not installed."""


def pandoc_program() -> str:
    """The pandoc executable: `$PANDOC`, else the one on the PATH."""
    program = os.environ.get("PANDOC") or shutil.which("pandoc")
    if not program:
        raise ProgramMissing("pandoc is not installed (Debian: apt install pandoc; or set PANDOC)")
    return program


def soffice_program() -> str | None:
    return os.environ.get("SOFFICE") or shutil.which("soffice") or shutil.which("libreoffice")


def _run(command, *, env=None, cwd=None):
    result = subprocess.run(command, capture_output=True, text=True, env=env, cwd=cwd, timeout=TIMEOUT, check=False)
    if result.returncode:
        raise RuntimeError(f"{Path(command[0]).name} failed ({result.returncode}): {result.stderr.strip()[-500:]}")
    return result


def to_docx(source: Path, outdir: Path) -> Path | None:
    """The docx that LibreOffice makes of `source` (odt, doc), in `outdir`; None if there is no LibreOffice or it made none."""
    soffice = soffice_program()
    if not soffice:
        return None
    profile = outdir / "lo-profile"  # a profile of its own: no lock on the user's, and it works without a home directory
    subprocess.run(
        [soffice, f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", "docx", "--outdir", str(outdir), str(source)],
        capture_output=True, timeout=TIMEOUT, check=False, cwd=outdir,
    )
    docx = outdir / (source.stem + ".docx")
    return docx if docx.exists() else None


def styles_of(document: Path, reader: str) -> tuple[dict[tuple[str, str], int], list]:
    """The custom styles of the document that pandoc's reader found, with how often ((kind, name) -> count), and its blocks (the JSON of the AST)."""
    ast = json.loads(_run([pandoc_program(), "-f", reader, "-t", "json", str(document)]).stdout)
    found: dict[tuple[str, str], int] = {}

    def walk(node):
        if isinstance(node, dict):
            if node.get("t") in ("Div", "Span"):
                for key, value in node["c"][0][2]:
                    if key == "custom-style":
                        kind = "paragraph" if node["t"] == "Div" else "character"
                        found[(kind, value)] = found.get((kind, value), 0) + 1
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(ast)
    return found, ast["blocks"]


def _fold(name: str) -> str:
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


def derive_key(blocks: list, source: Path) -> str:
    """The author key for labels and figure names, when none is given: the surname of the first author (the first paragraph of the author style),
    else the first word of the file name, else `key`."""
    for block in blocks:
        if block.get("t") == "Div":
            attributes = dict(block["c"][0][2])
            style = classify(attributes.get("custom-style", ""), "paragraph")
            if style and style.action == "author":
                text = _stringify(block)
                first = re.split(r"\s+(?:and|und|y|et|&)\s+|[,;&\n]", text.strip())[0].strip()
                surname = _fold(first.split()[-1]) if first.split() else ""
                if len(surname) >= 2:
                    return surname
                break
    word = re.match(r"[A-Za-z]{3,}", unicodedata.normalize("NFKD", source.stem).encode("ascii", "ignore").decode())
    return word.group(0).lower() if word else "key"


def _stringify(node) -> str:
    if isinstance(node, dict):
        if node.get("t") == "Str":
            return node["c"]
        if node.get("t") in ("Space", "SoftBreak", "LineBreak"):
            return " "
        return _stringify(node.get("c"))
    if isinstance(node, list):
        return "".join(_stringify(x) for x in node)
    return ""


def run(fn, wd=None, tmpdir=False, key=None) -> RawConversion:
    """Convert a file in docx, doc or odt format to raw tex (see `RawConversion`). Pictures go to `<tmpdir>/figures` (tmpdir defaults to the directory of `fn`)."""
    source = Path(fn).absolute()
    if source.suffix not in (".docx", ".doc", ".odt"):
        raise ValueError(f"not a docx, doc or odt file: {source}")
    outdir = Path(source.parent.absolute() if tmpdir is False else tmpdir)
    report: list[str] = []
    with tempfile.TemporaryDirectory(prefix="langsci-pandoc-") as scratch:
        scratch_dir = Path(scratch)
        document, reader, options = source, "docx+styles", ["--track-changes=accept"]
        if source.suffix != ".docx":
            document = to_docx(source, scratch_dir)
            if document is None:
                if source.suffix == ".doc":
                    raise ProgramMissing("LibreOffice (soffice) is needed to read a .doc file")
                document, reader, options = source, "odt", []
                report.append("LibreOffice is not available: pandoc's own odt reader was used; styles, underline and small caps are lost")
        found, blocks = styles_of(document, reader)
        unknown = UnknownStyles()
        rows = []
        for (kind, name), count in found.items():
            style = classify(name, kind)
            if style:
                rows.append(f"{kind}\t{name}\t{style.action}\t{style.level}")
            else:
                unknown.counts[(kind, name)] = count  # the report counts every use of a style
        styles_file = scratch_dir / "styles.tsv"
        styles_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
        figures = outdir / "figures"
        made_figures = not figures.exists()
        figures.mkdir(exist_ok=True)
        author_key = key or derive_key(blocks, source)
        env = {**os.environ, "LSP_STYLE_TSV": str(styles_file), "LSP_KEY": author_key, "LSP_FIGURES": str(figures)}
        with as_file(files("langsci.conversion").joinpath("data", "langsci.lua")) as lua:
            result = _run([pandoc_program(), "-f", reader, *WRITER, *options, f"--lua-filter={lua}", str(document)], env=env)
    if made_figures and not any(figures.iterdir()):
        figures.rmdir()
    report += unknown.lines()
    report += [line for line in result.stderr.splitlines() if line.strip()]
    return RawConversion("", "", "", "", result.stdout.rstrip() + "\n", tuple(report), figures if figures.exists() else None, author_key)


class PandocConverter:
    """Backend: pandoc with the LangSci filter (needs `pandoc`; LibreOffice for odt (styles) and doc)."""

    name = "pandoc"
    layers = ("shared",)  # the repairs of w2l are not needed

    def convert(self, fn, wd=None, tmpdir=False, key=None):
        return run(fn, wd, tmpdir, key)
