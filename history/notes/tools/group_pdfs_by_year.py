"""Sort the PDFs of a collection (`DIR/<digital ISBN>.pdf`) into `DIR/<year>/<digital ISBN>.pdf`.

    python notes/tools/group_pdfs_by_year.py /shared/outbox/pdfsbyisbn            # report only
    python notes/tools/group_pdfs_by_year.py /shared/outbox/pdfsbyisbn --move

The year is the one of the suggested citation line on the imprint page of the PDF (the line before `langsci-press.org/catalog/book/N`:
"Author. 2020. Title (Series 3). Berlin: Language Science Press."), the maintainer's rule: it is always authoritative. A PDF whose citation
has no year (the books of 2014, some second editions) gets the year of the line "© YEAR"; one with neither is listed under `unknown`
and not moved (look it up on the book page of langsci-press.org: its publication date, not the creation date of the PDF). A file that
is no PDF (it does not start with %PDF) is listed and not moved. Needs pypdf (`pip install -e "new/[proofreading]"`).
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

from pypdf import PdfReader

URL = re.compile(r"langsci-press\.org\s*/\s*catalog\s*/\s*book\s*/\s*\d+")
CITATION_YEAR = re.compile(r"[.)]\s+((?:19|20)\d\d)[a-z]?\s*[.:]")
COPYRIGHT = re.compile(r"©\s*((?:19|20)\d\d)")


def year_of(path: Path):
    """(year, "citation" | "copyright") or (None, reason)"""
    if path.open("rb").read(5) != b"%PDF-":
        return None, "no PDF"
    reader = PdfReader(path)
    for number in range(min(14, len(reader.pages))):
        text = re.sub(r"\s+", " ", reader.pages[number].extract_text() or "")
        url = URL.search(text)
        if url is None:
            continue
        years = CITATION_YEAR.findall(text[max(0, url.start() - 900) : url.start()])
        if years:
            return years[0], "citation"
        copyright_line = COPYRIGHT.search(text)
        return (copyright_line.group(1), "copyright") if copyright_line else (None, "imprint page without a year")
    return None, "no imprint page in the first 14 pages"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--move", action="store_true", help="move the files (without it: report only)")
    arguments = parser.parse_args()
    unknown, counts = [], {}
    for path in sorted(arguments.directory.glob("*.pdf")):
        year, source = year_of(path)
        if year is None:
            unknown.append((path.name, source))
            continue
        counts[year] = counts.get(year, 0) + 1
        if arguments.move:
            target = arguments.directory / year / path.name
            target.parent.mkdir(exist_ok=True)
            if target.exists():
                sys.exit(f"{target} exists already")
            shutil.move(path, target)
    print({year: counts[year] for year in sorted(counts)})
    for name, reason in unknown:
        print("unknown:", name, reason)


if __name__ == "__main__":
    main()
