"""Download the open access PDF of a book for the distributors that want the file next to the metadata (EBSCO, Scopus)."""

from pathlib import Path

from langsci.catalog import langscipressorg_webcrawler as crawler
from langsci.catalog.record import BookRecord


def download_pdf(record: BookRecord, directory: str | Path) -> Path | None:
    """Fetch `<directory>/<digital ISBN>.pdf` from langsci-press.org unless it exists; returns the path, None if the book
    page has no PDF (the crawler reports why). Needs the network."""
    path = Path(directory) / f"{record.isbn_digital}.pdf"
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    soup = crawler.get_soup(record.id)
    if soup is None:
        return None
    print(f"fetching pdf for {record.id}")
    try:
        return crawler.fetch_pdf(soup, path)
    except crawler.PdfError as error:
        print(f"no pdf for {record.id}: {error}")
        return None
