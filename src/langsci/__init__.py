"""Tools for Language Science Press."""


def get_pdf(ID, directory="."):
    """Download the PDF of the book langsci-press.org/catalog/book/ID from Zenodo to `directory`/<digital ISBN>.pdf and return its path.
    Raises `langsci.catalog.langscipressorg_webcrawler.PdfError` if there is no such book, no digital ISBN or no PDF. Needs the network
    and the extra `online` (requests, beautifulsoup4); they are imported when the function is called, not when `langsci` is imported."""
    from langsci.catalog.langscipressorg_webcrawler import get_pdf as download

    return download(ID, directory)
