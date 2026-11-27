"""What is in the odt files of test_input/odt, as one CSV row per file (the basis for choosing and judging pandoc test cases).

    python new/tests/corpus/survey_odt.py [--corpus test_input] [--out new/tests/corpus/odt_features.csv]

Columns: size_kb, words, language (the most frequent `fo:language` of the styles and text properties), headings, paragraph_styles (the
ten most used, with counts), tables (`table:table`), nested_tables (a table in a table cell), footnotes, images (`draw:image` frames), ole_objects
(`draw:object`/`draw:object-ole`), wmf_emf (Pictures/ or Object replacements in WMF/EMF), formulas, comments (`office:annotation`), tracked_changes,
underline, color (character styles with underline / a font color), lists, field_refs (cross-reference fields `text:bookmark-ref`/`text:sequence-ref`),
bookmarks, sequences (captions numbered by `text:sequence`), shapes (drawings without image: `draw:custom-shape`, `draw:line`, ...).
"""

import argparse
import collections
import csv
import re
import zipfile
from pathlib import Path

from lxml import etree

NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "draw": "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "xlink": "http://www.w3.org/1999/xlink",
}
STYLE_NAME = "{%s}name" % NS["style"]


def count(root, xpath: str) -> int:
    return len(root.xpath(xpath, namespaces=NS))


def survey(path: Path) -> dict:
    row = {"odt": path.name, "size_kb": path.stat().st_size // 1024}
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            parser = etree.XMLParser(resolve_entities=False, huge_tree=True)
            content = etree.fromstring(z.read("content.xml"), parser=parser)
            styles = etree.fromstring(z.read("styles.xml"), parser=parser) if "styles.xml" in names else None
            math_objects = [n for n in names if re.fullmatch(r"Object \d+/content\.xml", n) and b"<math" in z.read(n)[:2000]]
    except Exception as error:  # noqa: BLE001
        return {**row, "note": f"unreadable: {type(error).__name__}"}
    text = " ".join(content.itertext())
    row["words"] = len(re.findall(r"\w+", text))
    languages = collections.Counter(
        v for root in (content, styles) if root is not None for v in root.xpath("//@fo:language", namespaces=NS) if v != "zxx"
    )
    row["language"] = languages.most_common(1)[0][0] if languages else ""
    row["headings"] = count(content, "//text:h")
    used = collections.Counter(content.xpath("//text:p/@text:style-name | //text:h/@text:style-name", namespaces=NS))
    row["paragraph_styles"] = ";".join(f"{k}:{v}" for k, v in used.most_common(10))
    row["tables"] = count(content, "//table:table")
    row["nested_tables"] = count(content, "//table:table-cell//table:table")
    row["footnotes"] = count(content, "//text:note")
    row["images"] = count(content, "//draw:image")
    row["ole_objects"] = count(content, "//draw:object | //draw:object-ole")
    row["wmf_emf"] = sum(1 for n in names if n.lower().endswith((".wmf", ".emf")))
    row["formulas"] = len(math_objects)
    row["comments"] = count(content, "//office:annotation")
    row["tracked_changes"] = count(content, "//text:changed-region")
    # character formatting that a reader could see: automatic (direct) styles of the text, and named character styles other than the links
    def text_styles(condition: str) -> set[str]:
        found = set()
        for root in (content, styles):
            if root is None:
                continue
            for s in root.xpath(f"//style:style[@style:family='text'][style:text-properties[{condition}]]", namespaces=NS):
                name = s.get(STYLE_NAME)
                if not re.match(r"(Internet|Visited|Unresolved|Hyperlink|Index)", name or ""):
                    found.add(name)
        return found

    spans = collections.Counter(content.xpath("//text:span/@text:style-name", namespaces=NS))
    underlined = text_styles("@style:text-underline-style and @style:text-underline-style!='none'")
    colored = text_styles("@fo:color and @fo:color!='#000000' and @fo:color!='transparent' and @fo:color!='#333333'")
    row["underline"] = sum(spans[s] for s in underlined if s in spans)
    row["color"] = sum(spans[s] for s in colored if s in spans)
    row["lists"] = count(content, "//text:list")
    row["field_refs"] = count(content, "//text:bookmark-ref | //text:sequence-ref | //text:reference-ref")
    row["bookmarks"] = count(content, "//text:bookmark | //text:bookmark-start")
    row["sequences"] = count(content, "//text:sequence")
    row["shapes"] = count(content, "//draw:custom-shape | //draw:line | //draw:rect | //draw:polygon | //draw:path")
    row["note"] = ""
    return row


FIELDS = ["odt", "size_kb", "words", "language", "headings", "paragraph_styles", "tables", "nested_tables", "footnotes", "images", "ole_objects", "wmf_emf",
          "formulas", "comments", "tracked_changes", "underline", "color", "lists", "field_refs", "bookmarks", "sequences", "shapes", "note"]  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--corpus", type=Path, default=Path(__file__).parents[3] / "test_input")
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("odt_features.csv"))
    options = parser.parse_args()
    rows = [survey(p) for p in sorted((options.corpus / "odt").glob("*.odt"))]
    with open(options.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
