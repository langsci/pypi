"""Which tex file of test_input/tex is the converted form of which odt file of test_input/odt?

    python new/tests/corpus/map_odt_tex.py [--corpus test_input] [--out new/tests/corpus/odt_tex_mapping.csv]

The corpus is private (not in git); the mapping is a small file that is. The two sets are not paired: a book directory in `tex/chaptersNN/`
holds the chapters that were converted, edited and typeset, the odt directory holds manuscripts of several books, some in several versions.
The files are matched by their text: 1/8 of all word 5-grams (those whose CRC32 is divisible by 8: the same sample on both sides, so that the index
of 1800 tex files fits in memory), `odt_in_tex` = the part of the odt's sample found in the tex file, `tex_in_odt` = the other way round.

`match`: `strong` if both shares are at least 0.5 (the same text, possibly edited), `part` if only one is (the tex file is a chapter of a longer odt, or the odt the
abstract or one table of a longer chapter; `odt_in_tex` high: the odt is part of the tex), `weak` if one share is at least 0.2, `none` if no tex file reaches
that. Tex files of fewer than MIN_TEX sampled 5-grams (acknowledgments, abbreviations: about 240 words) are never candidates, they are contained in everything.
`tex_kind` is a guess from the markup: `raw_w2l` (Writer2LaTeX output with its `\\textstyle...`/`\\begin{style...}` cruft: the user said to ignore these),
`postprocessed` (the old doc2tex postprocessing is visible: `\\lsptoprule`, `\\citep`, `\\ea`, `\\REF`, `tabularx`...), `edited` (the same, and more: typeset
chapters have `\\begin{document}`-less bodies with labels and hand-made macros; no way to tell them from postprocessed ones by markup alone, so only
the clear cases are named) or `plain`. Up to three candidates per odt, best first (`rank`).

The output is deterministic (sorted, no hash randomisation).
"""

import argparse
import collections
import csv
import re
import sys
import zlib
import zipfile
from pathlib import Path

from lxml import etree

STRONG, WEAK, MIN_TEX = 0.5, 0.2, 30
RAW_MARKERS = re.compile(r"\\textstyle\w+|\\begin\{style\w+\}|\[Warning: ")
POST_MARKERS = re.compile(r"\\lsptoprule|\\citep?\b|\\citet\b|\\citealt\b|\\ea\b|\\REF\{|\\begin\{tabularx\}|\\sectref|\\tabref|\\figref")


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower())


def sample(ws: list[str], n: int = 5) -> set[int]:
    out = set()
    for i in range(len(ws) - n + 1):
        h = zlib.crc32(" ".join(ws[i : i + n]).encode())
        if h % 8 == 0:
            out.add(h)
    return out


def odt_text(path: Path) -> str | None:
    try:
        with zipfile.ZipFile(path) as z:
            root = etree.fromstring(z.read("content.xml"), parser=etree.XMLParser(resolve_entities=False, huge_tree=True))
    except Exception:  # noqa: BLE001 (a damaged file is a result, not an error)
        return None
    return " ".join(root.itertext())


def tex_text(source: str) -> str:
    source = re.sub(r"(?<!\\)%.*", "", source)
    source = re.sub(r"\\(?:begin|end|label|ref|cite[a-z]*|REF|il|includegraphics)\*?(?:\[[^\]]*\])?(?:\{[^}]*\})?", " ", source)
    return re.sub(r"\\[a-zA-Z]+\*?", " ", source)


def tex_kind(source: str) -> str:
    raw, post = len(RAW_MARKERS.findall(source)), len(POST_MARKERS.findall(source))
    if raw >= 20 and raw > post:
        return "raw_w2l"
    if post >= 5:
        return "postprocessed"
    return "plain"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--corpus", type=Path, default=Path(__file__).parents[3] / "test_input")
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("odt_tex_mapping.csv"))
    options = parser.parse_args()

    texs = sorted((options.corpus / "tex").rglob("*.tex"))
    sources = [p.read_text(encoding="utf-8", errors="replace") for p in texs]
    shingles = [sample(words(tex_text(s))) for s in sources]
    kinds = [tex_kind(s) for s in sources]
    index = collections.defaultdict(list)
    for i, sh in enumerate(shingles):
        for h in sh:
            index[h].append(i)
    rows = []
    for odt in sorted((options.corpus / "odt").glob("*.odt")):
        text = odt_text(odt)
        sh = sample(words(text)) if text else set()
        hits = collections.Counter(i for h in sh for i in index.get(h, ()))
        scored = sorted(
            ((c / len(sh), c / max(1, len(shingles[i])), i) for i, c in hits.items() if sh and len(shingles[i]) >= MIN_TEX),
            key=lambda t: (-max(t[0], t[1]), str(texs[t[2]])),
        )
        scored = [t for t in scored if max(t[0], t[1]) >= WEAK][:3]
        if not scored:
            note = "damaged or no content.xml" if text is None else ("too short for the sample" if len(sh) < 3 else "")
            rows.append({"odt": odt.name, "rank": "", "tex": "", "odt_in_tex": "", "tex_in_odt": "", "match": "none", "tex_kind": "", "note": note})
            continue
        for rank, (a, b, i) in enumerate(scored, 1):
            rows.append({
                "odt": odt.name, "rank": rank, "tex": str(texs[i].relative_to(options.corpus / "tex")), "odt_in_tex": f"{a:.3f}", "tex_in_odt": f"{b:.3f}",
                "match": "strong" if min(a, b) >= STRONG else "part" if max(a, b) >= STRONG else "weak", "tex_kind": kinds[i], "note": "",
            })  # fmt: skip
    with open(options.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    best = [r for r in rows if r["rank"] in (1, "")]
    print(collections.Counter(r["match"] for r in best), collections.Counter(r["tex_kind"] for r in best if r["tex"]), file=sys.stderr)


if __name__ == "__main__":
    main()
