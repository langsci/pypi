import re

from langsci.bib.bibnouns import (
    LANGUAGENAMES,
    GEOGRAPHY,
    CALENDAR,
    CITIES,
    PERSONS,
    ORGANISATIONS,
    RELIGION,
    GERMANWORDS,
    EXCLUDES,
)


_EXCLUDED = frozenset(EXCLUDES)
# the names and the German words of bibnouns: applied to every title, also to one in Title Case, where they are what keeps its capitals.
# What was dropped on purpose (EXCLUDES) is never protected, even if somebody adds it to a list again.
PRESERVATIONPATTERN = re.compile(
    r"\b(%s)\b"
    % (
        "|".join(
            name
            for name in (
                LANGUAGENAMES
                + GEOGRAPHY
                + CALENDAR
                + CITIES
                + PERSONS
                + ORGANISATIONS
                + RELIGION
                + GERMANWORDS
            )
            if name not in _EXCLUDED
        )
    )
)
PROCEEDINGSPATTERN = re.compile(
    r"(.* (?:Proceedings|Workshop|Conference|Symposium).*)\}$"
)  # the title of proceedings is protected as a whole


def has_inner_capital(word):
    """Whether `word` (letters and digits, no hyphen) has a capital after its first character: isiZulu, ChatGPT, BibTeX, DNA, fMRI.
    Words that only begin with a capital do not: the parts of Ill-Intentioned are words of their own."""
    return any(c.isupper() for c in word[1:])


VOLUMEPATTERN = re.compile("(, )?([Vv]olume|[Vv]ol.?|Band|[Tt]ome) *([0-9IVXivx]+)")
THESISPATTERN = re.compile(f"(.*?)")

# pattern definitions
year = r"\(? *(?P<year>[12][678901][0-9][0-9])(?P<extrayear>[a-f]?) *\)?"
pages = "(?P<pages>[0-9xivlcXIVLC]+[-––]+[0-9xivlcXIVLC]+)"
pppages = r"[Pps\. ]*%s" % pages
author = "(?P<author>.*?)"  # do not slurp the year
ed = r"(?P<ed>\([Ee]ds?\.?\))?"
editor = "(?P<editor>.+)"
booktitle = "(?P<booktitle>.+)"
title = "(?P<title>.*?)"
journal = "(?P<journal>.*?)"
note = "(?P<note>.*)"
phdthesisnote = r"\(?([Dd]octoral|PhD|Ph\.D.)? ([Tt]hesis|[Dd]issertation)\)?"
phdthesisnote = "dissertation"
mathesisnote = r"\(?(MA|Master's|Masters|Master|M\. ?A\.) [Tt]hesis\)?"
numbervolume = r"(?P<volume>[-\.0-9/]+) *(\((?P<number>[-0-9/]+)\))?"
pubaddr = r"(?P<address>.+) *:(?!/) *(?P<publisher>[^:]\.?[^\.]+)"
#                      for http://                For J. Smith
seriesnumber = r"(?P<newtitle>.*) \((?P<series>.*?) +(?P<number>[-\.0-9/]+)\)"
url = r"(?P<url>(https?://)?www\.[a-zA-Z0-9-]+\.[-A-Za-z0-9\.]+(/[^ ]+)?)\.?"
NUMBERVOLUME = re.compile(numbervolume)
SERIESNUMBER = re.compile(seriesnumber)
URL = re.compile(url)
urlyear = "[12][0-9][0-9][0-9]"
urlmonth = "[10]?[0-9]"
urlday = "[0123]?[0-9]"
# the words that announce a date of access; they go with the date ("accessed 24.12.1999" gives 1999-12-24 and nothing else)
ACCESSWORDS = (
    r"(?:(?:date )?(?:last )?(?:accessed|retrieved|viewed|visited|consulted|checked|cited|seen)(?: on| at)?"
    r"|abgerufen(?: am)?|zugriff(?: am)?|besucht(?: am)?|consult\u00e9(?: le)?|visit\u00e9(?: le)?|consultado(?: el)?)"
)
# a date of access, with the words and the parentheses around it: whole numbers only ("24.12.1999", not the digits inside 24121999
# or 1999-12-2400), and a real separator (the dots were unescaped once: any character matched). Use `iso_date` on the group `date`.
URLDATE = re.compile(
    r"[\[\(]?\s*(?:{words}[:,]?\s*)?(?<![0-9])(?P<date>{urlyear}-{urlmonth}-{urlday}|{urlday}\.{urlmonth}\.{urlyear}|{urlday}/{urlmonth}/{urlyear}|{urlmonth}/{urlday}/{urlyear})(?![0-9])\s*[\]\)]?".format(
        words=ACCESSWORDS, urlyear=urlyear, urlday=urlday, urlmonth=urlmonth
    ),
    re.IGNORECASE,
)


# compiled regexes
BOOK = re.compile(
    r"{author}[., ]* {ed}[\., ]*{year}[\., ]*{title}\. +{pubaddr}\. *{note}".format(
        author=author, ed=ed, year=year, title=title, pubaddr=pubaddr, note=note
    )
)
ARTICLE = re.compile(
    r"{author}[., ]*{year}[., ]*{title}\. +{journal}[\.,]? *{numbervolume}[\.,:] *{pages}{note}".format(
        pages=pppages,
        author=author,
        year=year,
        journal=journal,
        numbervolume=numbervolume,
        title=title,
        note=note,
    )
)
ONLINEARTICLE = re.compile(
    r"{author}[., ]*{year}[., ]*{title}\. +{journal}[\.,]? *{numbervolume}[\.,:] *{url}.{note}".format(
        pages=pppages,
        author=author,
        year=year,
        journal=journal,
        numbervolume=numbervolume,
        url=url,
        title=title,
        note=note,
    )
)
INCOLLECTION = re.compile(
    r"{author}[., ]*{year}[., ]*{title}\. In {editor} \([Ee]ds?\.? *\)[\.,]? {booktitle}[\.,] {pages}\. +{pubaddr}\.{note}".format(
        author=author,
        year=year,
        title=title,
        editor=editor,
        booktitle=booktitle,
        pages=pppages,
        pubaddr=pubaddr,
        note=note,
    )
)

MASTERSTHESIS = re.compile(
    fr"{author}[., ]*{year}[\., ]*{title}\. +{pubaddr}\. *{mathesisnote}"
)

PHDTHESIS = re.compile(
    fr"{author}[., ]*{year}[\., ]*{title}\. +{pubaddr}\.?.*{phdthesisnote}"
)

MISC = re.compile(
    r"{author}[., ]*{year}[., ]*{title}\. *(?P<note>.*)".format(
        author=author, year=year, title=title
    )
)

# regexes for telling entry types
EDITOR = re.compile(
    r"[0-9]{4}.*(\([Ee]ds?\.?\))"
)  # make sure the editor of @incollection is only matched after the year
PAGES = re.compile(pages)
PUBADDR = re.compile(pubaddr)


TYPKEYFIELDS = r"^([^\{]+)\{([^,]+),[\s\n\t]*((?:.|\n)*)\}"

# an address of a doi (https://doi.org/10.1000/xyz, http://dx.doi.org/10.1000/xyz, doi.org/10.1000/xyz): the doi alone is the group
DOIURL = re.compile(r"\s*(?:[a-z][a-z0-9+.-]*://)?(?:[\w-]+\.)*doi\.org/+(?P<doi>[^\s{}]+?)\.?\s*$", re.IGNORECASE)

# a doi in a text, with or without the address (https://doi.org/, doi:) in front of it; the doi itself ends before a closing punctuation mark
DOIINTEXT = re.compile(
    r"(?:(?:[a-z][a-z0-9+.-]*://)?(?:[\w-]+\.)*doi\.org/+|\bdoi:?\s*)?(?P<doi>(?<![\w.])10\.[0-9]{4,9}/[^\s{}]*[^\s{}.,;:)\]])", re.IGNORECASE
)
