"""
A bridge between the LangSci LaTeX skeleton and the Zenodo API

"""

import requests
import json
import pprint

from langsci.latex.texpatterns import (
    ABSTRACTP,
    BACKBODYP,
    BIBAUTHORP,
    BIBTITLEP,
    BOOKAUTHORP,
    CHAPTERAUTHORP,
    CHAPTERKEYWORDSP,
    COMMENTP,
    DOIP,
    GLOTTOCODESP,
    INCLUDEPAPERP,
    ISBNP,
    KEYWORDSEPARATOR,
    LASTAND,
    PAGERANGEP,
    TITLEP,
)


class MetadataError(Exception):
    """Required metadata is missing in localmetadata.tex; the message says which and how to fix it"""


def addcomma(self, s):
    try:
        first, last = s.strip().split()
        return f"{last}, {first}"
    except (
        ValueError
    ):  # complex name, we have to rely on humans to sort first/last names
        return s


class Publication:
    """
    A Publication holds all the metadata which are
    generic for books and papers
    """

    def __init__(self, extracommunities=[]):
        communities = ["langscipress"] + extracommunities
        self.metadata = {
            "upload_type": "publication",
            "access_right": "open",
            "license": "cc-by",
            "imprint_publisher": "Language Science Press",
            "imprint_place": "Berlin",
            "communities": [{"identifier": c} for c in communities],
            "prereserve_doi": True,
            "language": "eng",
        }

    def register(self, token):
        """
        register the publication with Zenodo
        """

        data = {"metadata": self.metadata}
        pprint.pprint(json.dumps(data))

        r = requests.post(
            "https://zenodo.org/api/deposit/depositions",
            params={"access_token": token},
            headers={"Content-Type": "application/json"},
            data=json.dumps(data),
        )
        pprint.pprint(r.json())
        try:
            return r.json()["metadata"]["prereserve_doi"]["doi"]
        except KeyError:
            print(r.json()["errors"])
            raise


class Book(Publication):
    """
    A full-length publication, either a monograph or an edited volume
    """

    def __init__(self, extracommunities=[], glottolog=False):
        Publication.__init__(self)
        self.title = None
        self.authors = []
        self.abstract = "Abstract could not be found"
        self.keywords = []
        self.digitalisbn = None
        self.getBookMetadata()
        self.chapter = []
        self.extracommunities = extracommunities
        self.getChapters(glottolog=glottolog)
        self.metadata["publication_type"] = "book"
        self.metadata["related_identifiers"] = [
            {"relation": "isAlternateIdentifier", "identifier": self.digitalisbn}
        ]
        self.metadata["title"] = self.title
        self.metadata["description"] = self.abstract
        self.metadata["creators"] = [
            {"name": addcomma(self, au)} for au in self.authors
        ]
        self.metadata["keywords"] = self.keywords

    def getBookMetadata(self):
        """
        Parse the file localmetadata.tex and retrieve the metadata. One command per line is assumed; `%` comments are ignored (the
        template has `% \\BookDOI{}`).

        Required: title, author, blurb (`\\BackBody`), digital ISBN (`\\ISBNdigital{...}` or `\\renewcommand{\\lsISBNdigital}{...}`) and
        book DOI (`\\BookDOI`). A required field that is missing, empty or still the template's placeholder raises a MetadataError
        that names every such field and what to write; nothing is registered with such data.
        """

        localmetadataf = open("localmetadata.tex", encoding="utf-8")
        localmetadata = COMMENTP.sub("", localmetadataf.read())
        localmetadataf.close()
        problems = []

        def required(name, pattern, how, placeholder=None):
            match = pattern.search(localmetadata)
            value = match.group(1).strip() if match else ""
            if not match:
                problems.append(f"{name}: not found. Add {how}.")
            elif not value:
                problems.append(f"{name}: empty. Fill in {how}.")
            elif placeholder and value.startswith(placeholder):
                problems.append(f"{name}: still the template's placeholder ({value}). Replace it in {how}.")
            else:
                return value
            return ""

        self.title = required("title", TITLEP, "\\title{...}", placeholder="Change your booktitle")
        authorstring = required("author", BOOKAUTHORP, "\\author{...}", placeholder="Change author")
        authors = []
        for i, au in enumerate(LASTAND.split(authorstring)):
            if (
                i % 2 == 0
            ):  # get rid of splitters, i.e. "and" and "lastand" at odd positions
                authors.append(au.strip())
        self.authors = [au for au in authors if au]
        self.abstract = required("blurb", BACKBODYP, "\\BackBody{...}", placeholder="Change your blurb")
        try:
            self.keywords = [
                x.strip()
                for x in KEYWORDSEPARATOR.split(
                    CHAPTERKEYWORDSP.search(localmetadata).group(1)
                )
            ]
        except:
            pass
        self.digitalisbn = required(
            "digital ISBN", ISBNP, "\\ISBNdigital{...} or \\renewcommand{\\lsISBNdigital}{...}", placeholder="000-0-000000"
        )
        self.bookDOI = required("book DOI", DOIP, "\\BookDOI{...}")
        if problems:
            raise MetadataError("localmetadata.tex is incomplete; cannot register:\n  " + "\n  ".join(problems))
        print(self.title)

    def getChapters(self, glottolog=False):
        """
        find all chapters in edited volumes which are referenced in main.tex
        """

        mainf = open("main.tex", encoding="utf-8")
        main = mainf.read()
        mainf.close()
        chapterpaths = INCLUDEPAPERP.findall(main)
        self.chapters = [
            Chapter(
                cp,
                booktitle=self.title,
                isbn=self.digitalisbn,
                bookDOI=self.bookDOI,
                extracommunities=self.extracommunities,
                glottolog=glottolog,
            )
            for cp in chapterpaths
        ]


class Chapter(Publication):
    """
    A chapter in an edited volume
    """

    def __init__(
        self,
        path,
        booktitle="",
        isbn=False,
        bookDOI=False,
        extracommunities=[],
        glottolog=False,
    ):
        print("reading", path)
        Publication.__init__(self, extracommunities=extracommunities)
        chapterf = open("chapters/%s.tex" % path, encoding="utf-8")
        chapter = chapterf.read()
        chapterf.close()
        preamble = chapter.split("\\begin{document}")[0]
        abstract = ABSTRACTP.search(preamble).group(1)
        if "noabstract" in abstract:
            abstract = "replace this dummy abstract in Zenodo"
        keywords = []
        try:
            keywords = [
                x.strip()
                for x in KEYWORDSEPARATOR.split(
                    CHAPTERKEYWORDSP.search(preamble).group(1)
                )
            ]
        except AttributeError:
            pass
        glottocodes = []
        try:
            glottocodes = [
                x.strip()
                for x in KEYWORDSEPARATOR.split(GLOTTOCODESP.search(preamble).group(1))
            ]
        except AttributeError:
            pass
        self.path = path.strip()
        self.abstract = abstract
        self.keywords = keywords
        self.pagerange = ""
        self.title = "TITLE NOT RETRIEVED"
        for l in open("collection_tmp.bib", encoding="utf-8").readlines():
            if l.startswith("@incollection{chapters/%s," % path):
                # print(path)
                self.pagerange = PAGERANGEP.search(l).group(1)
                self.authors = [
                    au.strip() for au in BIBAUTHORP.search(l).group(1).split(" and ")
                ]
                self.title = BIBTITLEP.search(l).group(1)
                break  # we have found the entry we are interested in
        self.title = self.title.replace("{", "").replace("}", "")
        self.booktitle = booktitle
        if isbn:
            self.bookisbn = isbn
        if isbn:
            self.bookDOI = bookDOI
        self.metadata["publication_type"] = "section"
        self.metadata["imprint_isbn"] = self.bookisbn
        self.metadata["partof_title"] = self.booktitle
        self.metadata["title"] = self.title
        self.metadata["description"] = self.abstract
        try:
            self.metadata["partof_pages"] = self.pagerange.replace("--", "-")
        except TypeError:
            self.metadata["partof_pages"] = self.pagerange
        # retrieve affiliations from texfile
        authorlist = CHAPTERAUTHORP.findall(preamble)
        # print(authorlist)
        creatorslist = []
        for au in authorlist:
            name = addcomma(self, au[1])
            orcid = au[3]
            affiliation = au[4]
            creatorslist.append(dict(name=name, affiliation=affiliation, orcid=orcid))
        self.metadata["creators"] = creatorslist
        for i, c in enumerate(self.metadata["creators"]):
            if c["orcid"] in (None, "", " "):
                del self.metadata["creators"][i]["orcid"]
        self.metadata["keywords"] = self.keywords
        self.metadata["related_identifiers"] = [
            {"relation": "isPartOf", "identifier": self.bookisbn},
            {"relation": "isPartOf", "identifier": self.bookDOI},
        ]
        if glottolog:
            self.metadata["subjects"] = [
                {
                    "term": glottolog.languoid(code).name,
                    "identifier": f"https://glottolog.org/resource/languoid/id/{code}",
                    "scheme": "url",
                }
                for code in glottocodes
            ]
        pprint.pprint(self.metadata)
