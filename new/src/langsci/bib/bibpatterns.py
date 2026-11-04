import re

from langsci.bib.bibnouns import (
    LANGUAGENAMES,
    OCEANNAMES,
    COUNTRIES,
    CONTINENTNAMES,
    CITIES,
    OCCURREDREPLACEMENTS,
)


PRESERVATIONPATTERN = re.compile(
    r"\b(%s)\b"
    % (
        "|".join(
            LANGUAGENAMES
            + COUNTRIES
            + OCEANNAMES
            + CONTINENTNAMES
            + CITIES
            + OCCURREDREPLACEMENTS
        )
    )
)
CONFERENCEPATTERN = re.compile(
    "([A-Z][^ ]*[A-Z][A-Z-a-z]]+)"
)  # Binnenmajuskeln should be kept
PROCEEDINGSPATTERN = re.compile(
    r"(.* (?:Proceedings|Workshop|Conference|Symposium).*)\}$"
)  # Binnenmajuskeln should be kept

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
URLDATE = re.compile(
    r"[\[\(]?({urlyear}-{urlmonth}-{urlday}|{urlday}.{urlmonth}.{urlyear}|{urlday}/{urlmonth}/{urlyear}|{urlmonth}/{urlday}/{urlyear})[\]\)]?".format(
        urlyear=urlyear, urlday=urlday, urlmonth=urlmonth
    )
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
