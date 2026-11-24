import hashlib
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

USER_AGENT = "langsci-tools (https://langsci-press.org)"
TIMEOUT = 60  # seconds


# CITEPATTERN = re.compile("(?P<creators>[^(]*)(?P<ed>\(eds?\.\))?\. (?P<year>[0-9]+)\. +(?P<title>.*)\. \((?P<series>(.*)) (?P<seriesnumber>[0-9]*)\)\. Berlin: Language Science Press. DOI: (?P<doi>[^ ]*)")

CITEPATTERN = re.compile(
    r"(?P<creators>[^(]*)(?P<ed>\(eds?\.\))?\. (?P<year>20[1-9][0-9]|Forthcoming)\. +(?P<title>.*)\. \((?P<series>(.*?)) ?(?P<seriesnumber>[0-9]*)\)\. Berlin: Language Science Press.( DOI: (?P<doi>[^ ]*))?"
)


def ID2title(book_ID):
    soup = get_soup(book_ID)
    citeinfo = get_citeinfo(soup)
    title = get_title_subtitle(citeinfo)[0]
    return title

def ID2creator(book_ID):
    soup = get_soup(book_ID)
    citeinfo = get_citeinfo(soup)
    return citeinfo['creators']


RETRY_STATUS = (429, 500, 502, 503, 504)  # the press answers 503 "temporarily unavailable" when it is asked too fast
RETRIES = 4


def _get(url, **kwargs):
    """GET with a user agent and a time limit; a busy server (429, 5xx) or a broken connection is tried again after 5, 15, 45 s (or the Retry-After of the server)."""
    for attempt in range(RETRIES + 1):
        try:
            response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, **kwargs)
            if response.status_code not in RETRY_STATUS or attempt == RETRIES:
                response.raise_for_status()
                return response
            retry_after = response.headers.get("Retry-After", "")
            wait = int(retry_after) if retry_after.isdigit() else 5 * 3**attempt
        except (requests.ConnectionError, requests.Timeout):
            if attempt == RETRIES:
                raise
            wait = 5 * 3**attempt
        time.sleep(wait)


def get_soup(book_ID):
    """The parsed page of book `book_ID`, None if there is no such book (the press answers 200 for it, with a page that lacks the details block)."""
    try:
        response = _get(f"https://langsci-press.org/catalog/book/{book_ID}")
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code == 404:
            return None
        raise
    soup = BeautifulSoup(response.text, "html.parser")
    if soup.find("div", "entry_details") is None:
        return None
    return soup


def get_citeinfo(soup):
    try:
        citeinfo = (
            soup.find("div", "series")
            .find_next("div", "label")
            .next_sibling.next_sibling.text.strip()
        )
    except AttributeError:
        print("could not retrieve citeinfo")
        return None
    # if "orthcoming" in citeinfo:
    # print("not published yet")
    # return None
    # print(citeinfo)
    citegroups = CITEPATTERN.match(citeinfo)
    if citegroups is None:
        print("could not match citeinfo")
    else:
        pass
        # print()
    return citegroups


def get_blurb(soup):
    try:
        synopsis = soup.find("div", "main_entry").find_next("div", "value").text.strip()
    except AttributeError:
        # print("could not retrieve blurb")
        return None
    return synopsis


def get_chapters(soup):
    try:
        chapterlis = soup.find("div", "chapters").find_all("li")
    except AttributeError:
        return []
    chapters = {}
    for chapterli in chapterlis:
        title = (
            chapterli.find("div", "title")
            .text.strip()
            .replace("\t", "")
            .replace("\n", ": ")
        )
        authors = chapterli.find("div", "authors").text.strip()
        identifier = chapterli.find("a").text.strip()
        try:
            numerical_identifer = int(identifier.replace("Chapter ", ""))
        except ValueError:
            numerical_identifer = None
        chapters[identifier] = {"title": title, "authors": authors}
        chapters[numerical_identifer] = {"title": title, "authors": authors}
    return chapters


def get_publication_date(soup):
    try:
        # date = soup.find("div", "date_published").findNext('div','value').text.strip()
        date = soup.find("meta", {"name": "citation_publication_date"}).attrs["content"]
        # months = {m:i+1 for i,m in enumerate("January February March April May June July August September October November December".split())}
        # print(date)
        # month, day, year = date.split()
        # numerical_month = months[month]
        # if int(numerical_month) < 10:
        # numerical_month = f"0{numerical_month}"
        # formatted_date =  "%s-%s-%s" % (year.strip(),numerical_month,day.replace(",",''))
        # return formatted_date
        return date
    except AttributeError:
        print("could not retrieve publication date")
        return None
    return date


ISBN13 = re.compile(r"97[89](?:[- ]?[0-9]){10}")


def _isbn(publicationformat, dropee):
    """The ISBN of a publication format block, without the text around it (the page of book 505 has `978-3-98554-156-0 (` there)."""
    text = publicationformat.find("div", "identification_code").find("div").text
    match = ISBN13.search(text)
    return (match.group() if match else text.strip()).replace(dropee, "")


def get_ISBNs(soup, drophyphens=True):
    dropee = ""
    if drophyphens:
        dropee = "-"
    isbns = {}
    publicationformats = soup.find_all("div", "publication_format")
    for publicationformat in publicationformats:
        item_heading = publicationformat.find("div", "item_heading")
        try:
            label = item_heading.find("div").text.strip()
        except AttributeError:
            continue
        if label == "Softcover":
            isbns["softcover"] = _isbn(publicationformat, dropee)
            continue
        if label == "Hardcover":
            isbns["hardcover"] = _isbn(publicationformat, dropee)
            continue
        if "PDF" in label:
            try:
                isbns["digital"] = _isbn(publicationformat, dropee)
            except AttributeError:
                pass
    return isbns


def get_ISBN_digital(soup, drophyphens=True):
    return get_ISBNs(soup, drophyphens=True)["digital"]


def get_ISBN_softcover(soup, drophyphens=True):
    return get_ISBNs(soup, drophyphens=True)["softcover"]


def get_ISBN_hardcover(soup, drophyphens=True):
    return get_ISBNs(soup, drophyphens=True)["hardcover"]


# def get_ISBN_softcover(soup, drophyphens=True):
# ISBNlabel = soup.find("div", "identification_code").findNext('h3')
# labeltext = ISBNlabel.text.strip()
# if labeltext == "ISBN-13 (15)":
# ISBNvalue = ISBNlabel.findNext("div","value")
# if drophyphens:
# return ISBNvalue.text.strip().replace("-","")
# else:
# return ISBNvalue.text.strip()


# def get_ISBN_hardcover(soup, drophyphens=True):
# ISBNlabel = soup.find("div", "identification_code").findNext('h3')
# labeltext = ISBNlabel.text.strip()
# if labeltext == "ISBN-13 (15)":
# ISBNvalue = ISBNlabel.findNext("div","value")
# if drophyphens:
# return ISBNvalue.text.strip().replace("-","")
# else:
# return ISBNvalue.text.strip()


def get_biosketches(soup):
    container = soup.find("div", "author_bios")
    creators = container.find_all("div", "sub_item")
    result = [
        (
            creator.find("div", "label").text.strip(),
            creator.find("div", "value").text.strip(),
        )
        for creator in creators
    ]
    return result


def get_title_subtitle(citegroup):
    try:
        titlestring = citegroup["title"]
    except TypeError:
        return None, None
    title_elements = titlestring.split(": ")
    title = title_elements[0].strip().replace(r"\t", " ").replace(r"\n", " ")
    try:
        subtitle = title_elements[1].strip().replace(r"\t", " ").replace(r"\n", " ")
    except IndexError:
        subtitle = ""
    return title, subtitle


def biosketches2names(biosketches):
    resultlist = []
    for i, biosketch in enumerate(biosketches):
        name = biosketch[0]
        sketch = biosketch[1]
        nameparts = name.split(",")[0].split()  # throw away affiliation
        firstname = " ".join(nameparts[0:-1])
        lastname = nameparts[-1]
        resultlist.append((firstname, lastname, sketch))
    return resultlist


class PdfError(LookupError):
    """The PDF of a book could not be found or fetched; the message says why"""


ZENODO_RECORD = re.compile(r"(?:10\.5281/zenodo\.|zenodo\.org/(?:api/)?records?/)(?P<id>[0-9]+)")


def pdf_format(soup):
    """The div of the publication format PDF of a book page (the one whose heading is PDF; the others are Hardcover, Softcover ...), or None."""
    for publication_format in soup.find_all("div", "publication_format"):
        heading = publication_format.find("div", "item_heading")
        if heading is not None and heading.get_text(strip=True).upper().startswith("PDF"):
            return publication_format
    return None


def pdf_record_id(soup):
    """The number of the Zenodo record that the div of the publication format PDF names (as the DOI https://doi.org/10.5281/zenodo.1306618), or None."""
    publication_format = pdf_format(soup)
    if publication_format is not None:
        for link in publication_format.find_all("a", href=True):
            match = ZENODO_RECORD.search(link["href"])
            if match:
                return match.group("id")
    return None


def pdf_link(soup):
    """The Zenodo link of the PDF file in the downloads block of a book page (https://zenodo.org/records/N/files/NAME.pdf?download=1), or None.
    A link to anything but a .pdf file is not taken (the Open Text Collections link a zip there); older pages link the viewer of the press."""
    for link in soup.select("div.entry_details div.files a[href]"):
        href = link["href"]
        if link.get_text().strip() == "PDF" and "zenodo.org" in href and href.split("?")[0].lower().endswith(".pdf"):
            return href
    return None


def zenodo_pdf(record_id, filename=None, exact=False):
    """(url, checksum) of the PDF file of a Zenodo record: the file `filename` if the record has it, else (not with `exact`) the largest PDF.
    The checksum is "md5:..." or None. PdfError if the record has no PDF file (the Open Text Collections hold a zip of CLDF data there)."""
    data = _get(f"https://zenodo.org/api/records/{record_id}").json()
    files = data.get("files", [])
    pdfs = [entry for entry in files if entry.get("key", "").lower().endswith(".pdf")]
    if not pdfs:
        held = ", ".join(entry.get("key", "?") for entry in files) or "no files"
        raise PdfError(f"Zenodo record {record_id}, named by the DOI of the publication format PDF, has no PDF file (it holds: {held})")
    named = [entry for entry in pdfs if entry["key"] == filename]
    if exact and not named:
        raise PdfError(f"Zenodo record {record_id} has no file {filename}")
    chosen = named[0] if named else max(pdfs, key=lambda entry: entry.get("size", 0))
    return chosen["links"]["self"], chosen.get("checksum")


def _download(url, path, checksum=None):
    """Stream `url` to `path` (through `path.part`, so a failed download leaves no half file); it must be a PDF and, if given, match the md5 checksum."""
    part = path.with_name(path.name + ".part")
    digest = hashlib.md5()
    try:
        with _get(url, stream=True) as response, open(part, "wb") as out:
            first = True
            for chunk in response.iter_content(1 << 16):
                if first:
                    if not chunk.startswith(b"%PDF"):
                        raise PdfError(f"{url} is no PDF file")
                    first = False
                out.write(chunk)
                digest.update(chunk)
            if first:
                raise PdfError(f"{url} is empty")
        if checksum and checksum.startswith("md5:") and digest.hexdigest() != checksum[4:]:
            raise PdfError(f"the checksum of {url} is wrong: the download is damaged")
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return path


def fetch_pdf(soup, path):
    """Download the publication format PDF of the book page `soup` to `path`. The page must have the div of the publication format PDF
    (`pdf_format`); the Zenodo record that its DOI names gives the file (the one that the downloads block links if it is a PDF of that record,
    else the largest PDF of the record) and its checksum. A format without a Zenodo DOI falls back on a PDF link of the downloads block, then
    on the download link of the press (`citation_pdf_url`). What is downloaded must be a PDF. Raises PdfError. Returns the path."""
    path = Path(path)
    if pdf_format(soup) is None:
        raise PdfError("the book page has no publication format PDF")
    link = pdf_link(soup)
    link_record = ZENODO_RECORD.search(link) if link else None
    record_id = pdf_record_id(soup) or (link_record.group("id") if link_record else None)  # a new book may have no DOI in its format yet: the link names the record
    if record_id is not None:
        name = link.split("?")[0].rsplit("/", 1)[-1] if link_record and link_record.group("id") == record_id else None
        try:
            url, checksum = zenodo_pdf(record_id, name)
        except requests.RequestException:
            if link is None:
                raise
            return _download(link, path)  # the API is out of reach, the page named the file
        return _download(url, path, checksum)
    if link is not None:
        return _download(link, path)
    meta = soup.find("meta", {"name": "citation_pdf_url"})
    if meta is None or not meta.get("content"):
        raise PdfError("the publication format PDF of the book page names no file")
    return _download(meta["content"], path)


def pdf_target(book_ID, directory="."):
    """(page of the book, `directory`/<digital ISBN>.pdf): where get_pdf puts the PDF of book `book_ID`. Raises PdfError if there is no such book or it has no digital ISBN."""
    soup = get_soup(book_ID)
    if soup is None:
        raise PdfError(f"langsci-press.org has no book {book_ID}")
    isbn = get_ISBNs(soup).get("digital")
    if not isbn:
        raise PdfError(f"book {book_ID} has no digital ISBN: it is not published yet")
    return soup, Path(directory) / f"{isbn}.pdf"


def get_pdf(book_ID, directory="."):
    """Download the PDF of book `book_ID` of langsci-press.org/catalog/book/ID to `directory`/<digital ISBN>.pdf (the ISBN of the format PDF
    without hyphens, e.g. 9783961101146.pdf) from Zenodo and return the path. An existing file is replaced. Raises PdfError if the book, its
    digital ISBN or its PDF does not exist. Needs the network."""
    soup, path = pdf_target(book_ID, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    return fetch_pdf(soup, path)


CATALOG_SEARCH = "https://langsci-press.org/LangSci-Press/catalogSearch"
FORTHCOMING = "1"  # data-pubstate of a row of the catalog: 1 forthcoming, 2 published, 3 superseded
PAUSE = 1.5  # seconds between two requests of a loop over the books


def _read_catalog(include_superseded, pause):
    """(IDs of the books that are not forthcoming, number of titles the catalog announces), read page by page."""
    per_page = 100
    ids, total, page = {}, None, 1
    while total is None or len(ids) < total:
        params = {"query": "", "sort": "title", "dir": "asc", "perPage": per_page, "filter": 1, "catalogSearchPage": page}
        if include_superseded:
            params["superseded"] = 1  # filter=1 without `forthcoming` leaves the forthcoming titles out
        soup = BeautifulSoup(_get(CATALOG_SEARCH, params=params).text, "html.parser")
        if total is None:
            count = soup.find("p", "monograph_count")
            match = re.search(r"[0-9]+", count.get_text()) if count else None
            if match is None:
                raise ValueError("the catalog page of langsci-press.org has no count of titles: its HTML has changed")
            total = int(match.group())
        rows = soup.select("#catalog_table tbody tr")
        before = len(ids)
        for row in rows:
            link = row.find("a", href=re.compile(r"/catalog/book/[0-9]+"))
            if link is not None and row.get("data-pubstate") != FORTHCOMING:
                ids[int(re.search(r"/catalog/book/([0-9]+)", link["href"]).group(1))] = True
        if not rows or len(ids) == before:  # past the last page
            break
        page += 1
        time.sleep(pause)
    return sorted(ids), total


def get_published_IDs(include_superseded=True, pause=PAUSE):
    """The IDs of all books of langsci-press.org that are not forthcoming, in ascending order: published books and, unless
    `include_superseded` is False, the superseded editions. They are read from the search page of the catalog, 100 to a page. If the number of
    IDs differs from the count that the catalog announces (a book was published or changed while the pages were read, the titles are sorted
    and the pages shift) the pages are read again, three times at most; then ValueError."""
    for attempt in range(3):
        ids, total = _read_catalog(include_superseded, pause)
        if len(ids) == total:
            return ids
        time.sleep(pause * 4)
    raise ValueError(f"the catalog says {total} titles, {len(ids)} were found (three times): the catalog keeps changing or the HTML of langsci-press.org has changed")


def download_pdfs(directory=".", include_superseded=True, pause=PAUSE, progress=print, skip_in=()):
    """Download the PDF of every book that is not forthcoming (`get_published_IDs`) to `directory`/<digital ISBN>.pdf, unless that file
    exists there or in one of the directories `skip_in` (a collection that is read but not written to). One request for the page of each
    book (it names the ISBN) and a pause of `pause` seconds after it; a book that fails is reported and skipped. `progress` gets one line per
    book (None: silent). Returns {"downloaded": [IDs], "existing": [IDs], "failed": {ID: reason}}."""
    say = progress or (lambda message: None)
    result = {"downloaded": [], "existing": [], "failed": {}}
    for book_ID in get_published_IDs(include_superseded=include_superseded, pause=pause):
        try:
            soup, path = pdf_target(book_ID, directory)
            if path.exists() or any((Path(other) / path.name).exists() for other in skip_in):
                result["existing"].append(book_ID)
                say(f"{book_ID}: {path.name} exists")
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                fetch_pdf(soup, path)
                result["downloaded"].append(book_ID)
                say(f"{book_ID}: {path.name} downloaded")
        except (PdfError, requests.RequestException) as error:
            result["failed"][book_ID] = str(error)
            say(f"{book_ID}: failed: {error}")
        time.sleep(pause)
    return result


# out = codecs.open("wikiinfo.txt","w",encoding="utf-8")
# out.write("""<ref name="xxx">{{Cite book
# | %s
# | title =   %s%s
# | place = Berlin
# | publisher = Language Science Press
# | date = %s
# | format = pdf
# | url = http://langsci-press.org/catalog/book/%s
# | doi =
# | doi-access=free
# | isbn = %s
# }}
# </ref>
