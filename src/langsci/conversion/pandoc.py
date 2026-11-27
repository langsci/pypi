"""The pandoc backend: docx, doc and odt to raw LaTeX with pandoc and the LangSci filter (`data/langsci.lua`).

Routing (history/notes/pandoc_strategy.md, section 4):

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
import signal
import subprocess
import tempfile
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from importlib.resources import as_file, files
from pathlib import Path

from langsci.conversion import charts, svm
from langsci.conversion.converter import RawConversion
from langsci.conversion.styles import UnknownStyles, classify

TIMEOUT = 180  # seconds per program run
SOFFICE_MAX_MB = 1500  # resident memory of one LibreOffice conversion (all its processes); `$SOFFICE_MAX_MB` overrides. Some documents make soffice grow without end
PANDOC_MAX_MB = 4000  # heap of one pandoc run; `$PANDOC_MAX_MB` overrides
WRITER = ["-t", "latex-smart", "--wrap=none"]  # Unicode quotes (as in the edited chapters), one paragraph per line
PLACEHOLDER_CAPTION = "please provide a caption"  # the caption of a figure that has none; the editor searches for it
FOOTNOTE_NOTE = "%% footnote left out (the guidelines do not allow footnotes in captions or section titles):"  # a comment after the float or the title, with the text of the note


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
    env = dict(os.environ if env is None else env)
    env.setdefault("GHCRTS", f"-M{os.environ.get('PANDOC_MAX_MB', PANDOC_MAX_MB)}m")  # heap limit of pandoc: it stops with "Heap exhausted" (exit 251) instead of taking all the memory
    result = subprocess.run(command, capture_output=True, text=True, env=env, cwd=cwd, timeout=TIMEOUT, check=False)
    if result.returncode:
        raise RuntimeError(f"{Path(command[0]).name} failed ({result.returncode}): {result.stderr.strip()[-500:]}")
    return result


def _text_notes(tex: str) -> list[str]:
    """Lines for the report about what the person has to finish by hand: figures without a caption, pictures that were not converted."""
    notes = []
    placeholders = tex.count(f"\\caption{{{PLACEHOLDER_CAPTION}}}")
    if placeholders:
        notes.append(f"{placeholders} figure{'s' if placeholders > 1 else ''} without a caption: the caption is '{PLACEHOLDER_CAPTION}'; search for it and write the caption")
    missing = tex.count("%% drawing missing")
    if missing:
        notes.append(f"{missing} picture{'s' if missing > 1 else ''} could not be converted (drawings and formulas of the word processor): search for '%% drawing missing'")
    extracted = tex.count(charts.REVIEW_NOTE)
    if extracted:
        notes.append(f"{extracted} chart{'s were' if extracted > 1 else ' was'} extracted from the document by a program (plain bar, line, scatter and pie charts; data, titles and axis labels only): it can be faulty, check {'each against its' if extracted > 1 else 'it against the'} original; search for '%% NOTE: this chart'")
    drawn = tex.count(svm.NOTE)
    if drawn:
        notes.append(f"{drawn} drawing{'s were' if drawn > 1 else ' was'} converted to TikZ by a program from the picture the word processor keeps of it (lines, shapes and text): check {'each against its' if drawn > 1 else 'it against the'} original; search for '%% NOTE: this picture was drawn by a program'")
    rebuilt = tex.count(svm.PLOT_NOTE)
    if rebuilt:
        notes.append(f"{rebuilt} of them {'are charts' if rebuilt > 1 else 'is a chart'}, also given as data (pgfplots, version b, read off the drawing): keep version a (the drawing) or b and delete the other; search for '%% Two versions of this picture'")
    footnotes = tex.count(FOOTNOTE_NOTE)
    if footnotes:
        notes.append(f"{footnotes} footnote{'s' if footnotes > 1 else ''} in captions or section titles left out (the guidelines do not allow them): the text is in a comment after the figure, table or title; search for '{FOOTNOTE_NOTE[:24]}'")
    underlined = tex.count("\\uline{")
    if underlined:
        notes.append(f"{underlined} underlined passage{'s' if underlined > 1 else ''}: the guidelines allow underlining only in very exceptional cases; search for '\\uline{{' and ask the author whether it is needed")
    return notes


def _profile_processes(profile: Path) -> dict[int, int]:
    """pid -> resident MB of the processes that run with this LibreOffice profile (soffice, oosplash, soffice.bin). Linux (/proc); elsewhere empty."""
    found: dict[int, int] = {}
    for entry in Path("/proc").glob("[0-9]*"):
        try:
            if str(profile) not in (entry / "cmdline").read_text(errors="replace"):
                continue
            pages = int((entry / "statm").read_text().split()[1])
        except (OSError, ValueError, IndexError):
            continue
        found[int(entry.name)] = pages * os.sysconf("SC_PAGE_SIZE") // 1048576
    return found


def _run_soffice(command: list[str], profile: Path, cwd: Path) -> None:
    """Run LibreOffice with a time and a memory fence: past `TIMEOUT` seconds or `SOFFICE_MAX_MB` it is killed, with every process it started
    (`subprocess.run` would only kill the launcher and leave soffice.bin running and growing), and `TimeoutExpired` or `RuntimeError` is raised."""
    limit = int(os.environ.get("SOFFICE_MAX_MB", SOFFICE_MAX_MB))
    started = time.monotonic()
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=cwd, start_new_session=True)
    try:
        while process.poll() is None:
            if time.monotonic() - started > TIMEOUT:
                raise subprocess.TimeoutExpired(command, TIMEOUT)
            used = sum(_profile_processes(profile).values())
            if used > limit:
                raise RuntimeError(f"soffice used {used} MB (limit {limit} MB) and was stopped")
            time.sleep(0.2)
    finally:
        for pid in _profile_processes(profile):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def to_docx(source: Path, outdir: Path) -> Path | None:
    """The docx that LibreOffice makes of `source` (odt, doc), in `outdir`; None if there is no LibreOffice or it made none."""
    soffice = soffice_program()
    if not soffice:
        return None
    profile = outdir / "lo-profile"  # a profile of its own: no lock on the user's, and it works without a home directory
    _run_soffice(
        [soffice, f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", "docx", "--outdir", str(outdir), str(source)],
        profile, outdir,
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
        picture_count = plot_count = 0
        if source.suffix != ".docx":
            to_convert = source
            if source.suffix == ".odt":  # drawings and OLE pictures that LibreOffice keeps as metafiles (svm): TikZ code at the place of a marker (langsci.conversion.svm)
                try:
                    to_convert, picture_count, plot_count, picture_problems = svm.extract(source, scratch_dir / "charts")
                    report += picture_problems
                except (ET.ParseError, zipfile.BadZipFile, KeyError):
                    pass  # an odt that cannot be read here is left to LibreOffice
            document = to_docx(to_convert, scratch_dir)
            if document is None:
                if source.suffix == ".doc":
                    raise ProgramMissing("LibreOffice (soffice) is needed to read a .doc file")
                document, reader, options = source, "odt", []
                report.append("LibreOffice is not available: pandoc's own odt reader was used; styles, underline and small caps are lost")
        chart_count = 0
        if reader == "docx+styles":  # charts: pandoc drops them; they become pgfplots code at the place of a marker (langsci.conversion.charts)
            document, chart_count, chart_problems = charts.extract(document, scratch_dir / "charts", source if source.suffix == ".odt" else None)
            report += chart_problems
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
        env = {**os.environ, "LSP_STYLE_TSV": str(styles_file), "LSP_KEY": author_key, "LSP_FIGURES": str(figures), "LSP_PLACEHOLDER": PLACEHOLDER_CAPTION, "LSP_FOOTNOTE_NOTE": FOOTNOTE_NOTE}
        if chart_count or picture_count:
            env["LSP_CHARTS"] = str(scratch_dir / "charts")
        with as_file(files("langsci.conversion").joinpath("data", "langsci.lua")) as lua:
            result = _run([pandoc_program(), "-f", reader, *WRITER, *options, f"--lua-filter={lua}", str(document)], env=env)
    if made_figures and not any(figures.iterdir()):
        figures.rmdir()
    report += unknown.lines()
    report += _text_notes(result.stdout)
    report += [line for line in result.stderr.splitlines() if line.strip()]
    return RawConversion("", "", charts.PACKAGES if chart_count or plot_count else "", "", result.stdout.rstrip() + "\n", tuple(report), figures if figures.exists() else None, author_key)


class PandocConverter:
    """Backend: pandoc with the LangSci filter (needs `pandoc`; LibreOffice for odt (styles) and doc)."""

    name = "pandoc"
    layers = ("shared",)  # the repairs of w2l are not needed

    def convert(self, fn, wd=None, tmpdir=False, key=None):
        return run(fn, wd, tmpdir, key)
