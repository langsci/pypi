"""Run the prototype pipeline on a docx (or odt via soffice): classify the styles, run pandoc with langsci.lua, validate, report.

    python proto_run.py FILE.docx [--key KEY] [--out out.tex]

Needs pandoc (PANDOC env var, default /tmp/pandoc/pandoc) and the venv with langsci installed. Prints the unknown styles and a few checks of the result (the T2 checks of notes/pandoc_strategy.md).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from langsci.conversion.styles import UnknownStyles

PANDOC = os.environ.get("PANDOC", "/tmp/pandoc/pandoc")
LUA = Path(__file__).with_name("langsci.lua")
FORBIDDEN = [r"\\tightlist", r"\\texorpdfstring", r"\\hypertarget", r"\\real\{", r"\\begin\{longtable\}", r"\\hline", r"\\textstyle", r"\\begin\{style", r"\[[0-9A-F]{3,4}\?\]"]


def styles_used(docx: Path) -> dict[tuple[str, str], int]:
    """(kind, name) of every custom style that pandoc +styles found: Div = paragraph style, Span = character style"""
    ast = json.loads(subprocess.run([PANDOC, "-f", "docx+styles", "-t", "json", str(docx)], capture_output=True, text=True, check=True).stdout)
    found: dict[tuple[str, str], int] = {}

    def walk(node):
        if isinstance(node, dict):
            if node.get("t") in ("Div", "Span"):
                for key, value in node["c"][0][2]:
                    if key == "custom-style":
                        kind = "paragraph" if node["t"] == "Div" else "character"
                        found[(kind, value)] = found.get((kind, value), 0) + 1
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(ast)
    return found


def convert(docx: Path, key: str = "key") -> tuple[str, list[str]]:
    seen = UnknownStyles()
    with tempfile.TemporaryDirectory() as tmp:
        tsv = Path(tmp) / "styles.tsv"
        lines = []
        for (kind, name), n in styles_used(docx).items():
            style = seen.met(name, kind)
            if style:
                lines.append(f"{kind}\t{name}\t{style.action}\t{style.level}")
        tsv.write_text("\n".join(lines) + "\n", encoding="utf-8")
        env = {**os.environ, "LSP_STYLE_TSV": str(tsv), "LSP_KEY": key}
        tex = subprocess.run(
            [PANDOC, "-f", "docx+styles", "-t", "latex-smart", "--wrap=none", "--track-changes=accept", f"--lua-filter={LUA}", str(docx)],
            capture_output=True, text=True, env=env, check=True,
        ).stdout
    return tex, seen.lines()


def checks(tex: str) -> list[str]:
    problems = [f"forbidden {p}: {len(re.findall(p, tex))}" for p in FORBIDDEN if re.search(p, tex)]
    if tex.count("{") - tex.count("\\{") != tex.count("}") - tex.count("\\}"):
        problems.append("braces do not balance")
    begins = re.findall(r"\\begin\{(\w+\*?)\}", tex)
    ends = re.findall(r"\\end\{(\w+\*?)\}", tex)
    if sorted(begins) != sorted(ends):
        problems.append(f"begin/end differ: {sorted(set(begins) ^ set(ends))}")
    for m in re.finditer(r"\\begin\{tabularx\}.*?\\end\{tabularx\}", tex, flags=re.S):
        if re.search(r"\\\\\s+\S[^\n]*\\\\ [^\n]*\\\\\\\\", m.group(0)):
            problems.append("a table row ends twice")
    return problems


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--key", default="key")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    tex, unknown = convert(args.file, args.key)
    if args.out:
        args.out.write_text(tex, encoding="utf-8")
    print(f"{args.file.name}: {tex.count(chr(10))} lines; tabularx {tex.count('begin{tabularx}')}, tables {tex.count('begin{table}')}, figures {tex.count('begin{figure}')}, "
          f"captions {tex.count(chr(92) + 'caption{')}, \\uline {tex.count('uline{')}, \\textsc {tex.count('textsc{')}, examples {tex.count(chr(92) + 'ea' + chr(92))}")
    for line in unknown:
        print("  " + line)
    for problem in checks(tex):
        print("  PROBLEM " + problem)
