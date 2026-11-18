"""
A couple of regexes to retrieve metadata from tex files used at Language Science Press

Atttributes:
    INCLUDEPAPERP: a regex for finding all \\include'd papers in a fiel
    BOOKAUTHORP: a regex for finding the authors of books in a tex file
    LASTAND: a regex to find "\\lastand" or "\and", used by LaTeX to join author names
    CHAPTERAUTHORP: a regex to find authors and affiliations of chapter authors
    TITLEP: a regex to find a title 
    ISBNP: a regex to retrieve the digital ISBN, from \\ISBNdigital{...} or \\renewcommand{\\lsISBNdigital}{...}
    COMMENTP: a regex for a % comment (to remove them before searching localmetadata.tex)
    CHAPTERKEYWORDSP: a regex to retrieve the keywords
    ABSTRACTP: a regex to retrieve the abstract 
    BACKBODYP: a regex to retrieve the blurb 
    KEYWORDSEPARATOR:  a regex for symbols people use to separate keywords 
    PAGERANGEP: a regex for retrieving page ranges 
    BIBAUTHORP: a regex to retrieve the author field from a BibTeX file
    BIBTITLEP: a regex to retrieve the author field from a BibTeX file
"""

import re

INCLUDEPAPERP = re.compile(
    r"\n[\t ]*\\includepaper\{chapters/(.*?)\}"
)  # only papers on new lines, ignoring % comments
BOOKAUTHORP = re.compile(r"\\author{(.*?)}")
LASTAND = re.compile(r"(\\lastand|\\and)")
CHAPTERAUTHORP = re.compile(
    r"(\\author{|and|lastand)(.*?) *(\\orcid{(.*?)})?\\affiliation{(.*?)}"
)
ORCIDSP = re.compile(r"\\(author{|and|lastand)(.*?) *\\orcid{(.*?)}")
TITLEP = re.compile(r"\\title{(.*?)}")
ISBNP = re.compile(r"(?:\\renewcommand\s*\{\\lsISBNdigital\}|\\ISBNdigital)\s*\{(.*?)\}")  # both forms the skeleton knows
COMMENTP = re.compile(r"(?<!\\)%.*")  # a LaTeX comment: % up to the end of the line, unless escaped (\%)
DOIP = re.compile(r"\\BookDOI{(.*)}")
GLOTTOCODESP = re.compile(r"\\glottocodes{(.*)}")
CHAPTERKEYWORDSP = re.compile(r"\\keywords{(.*?)}")
ABSTRACTP = re.compile(r"\\abstract{(.*?)[}\n]")
BACKBODYP = re.compile(r"\\BackBody{(.*?)[}\n]")
KEYWORDSEPARATOR = re.compile("[,;-]")

BIBAUTHORP = re.compile(r"author={([^}]+)")  # current setup adds space after author
BIBTITLEP = re.compile(r"title={{([^}]+)}}")
PAGERANGEP = re.compile("{([0-9ivx]+--[0-9ivx]+)}")

# Words that start with a capital, can stand in front of a year, and are not the surname of an author: "In 1999 he moved", "November 2000", "Windows 2000".
# A text pattern for citations (`Smith 2000` -> `\citealt{Smith2000}`, in langsci.conversion.markup) and the sanity rule that asks whether a year is part of a
# reference (langsci.latex.sanity) leave such words alone. The list is for words that are not names: a word that is also a surname (May, March, Winter, Spring,
# Prior, Till, Dal, Na, Mai, Mei, Mayo, Nell, Fino ...) is deliberately not in it, because "Winter 1999" can be a citation. Add a word here when a document shows that it is missing.
CAPITALISED_BEFORE_YEAR = frozenset(
    # prepositions and conjunctions that start a sentence (English, German, Spanish, French, Portuguese, Italian, Dutch)
    "In By Since Until From After Before During Around About Circa Between Through Throughout Over Under Early Late Mid "
    "Im Seit Bis Ab Nach Vor Um Anfang Mitte Ende "
    "En Desde Hasta Durante Despu\u00e9s Antes Entre Hacia "
    "Depuis Avant Apr\u00e8s Vers D\u00e8s Pendant "
    "At\u00e9 Ap\u00f3s Nel Dopo Tra Prima "
    "Sinds Tot Rond Omstreeks "
    # months (May and March are surnames as well and are left out; so are Mai and Mars)
    "January February April June July August September October November December Jan Feb Apr Jun Jul Aug Sept Oct Nov Dec "
    "Januar Februar M\u00e4rz Juni Juli Oktober Dezember "
    "Enero Febrero Marzo Abril Junio Julio Agosto Septiembre Setiembre Octubre Noviembre Diciembre "
    "Janvier F\u00e9vrier Avril Juin Juillet Ao\u00fbt Septembre Octobre Novembre D\u00e9cembre "
    "Janeiro Fevereiro Mar\u00e7o Maio Junho Julho Setembro Outubro Dezembro "
    "Gennaio Febbraio Aprile Maggio Giugno Luglio Settembre Ottobre Dicembre "
    "Januari Februari Maart Augustus "
    # seasons that are no surnames, and words for a point or a period of time
    "Autumn Year Years Century Decade Version Release Edition Season Fiscal "
    # products, standards and events that carry a year
    "Windows Office Excel Euro Olympics Expo Agenda ISO DIN RFC IEEE ANSI".split()
)


def not_an_author_lookahead() -> str:
    """A regular expression that fails in front of a word of `CAPITALISED_BEFORE_YEAR` (the whole word), to be put in front of the pattern of an author name."""
    words = sorted(CAPITALISED_BEFORE_YEAR, key=lambda word: (-len(word), word))
    return "(?!(?:" + "|".join(re.escape(word) for word in words) + ")(?!\\w))"
