"""Book titles and book IDs, both ways, for matching the title lists of download reports (OMP, OAPEN, ...) to books.

The data are three CSV files in `data/` next to this module (UTF-8, header row; edit them in a spreadsheet or a text editor):

`titles.csv`          `id,title`: the title of every book as it was in the catalog, including a "Superseded: " or "Forthcoming: "
                      prefix where the catalog had one. An ID may occur twice (the title changed); the **last** row is the title
                      that `ID_to_title` gives, all of them are found by `title_to_ID`.
`title_aliases.csv`   `title,id`: other spellings under which a book shows up in reports (transliterations, "Volume 4" suffixes,
                      byte-garbled umlauts, older titles). A report whose title is not found anywhere is the sign that a row is missing here.
`second_editions.csv` `first_edition,later_editions`: the later editions of a book, separated by spaces; download figures of all
                      editions are counted for the first one.

    >>> title_to_ID("  Language change for the worse ")
    292
    >>> ID_to_title[101]
    'Einführung in die grammatische Beschreibung des Deutschen'

Attributes:
    ID_to_title: {book ID: title without the prefixes "Superseded: " and "Forthcoming: "}
    reversematcher: {title or alias, as written in the data: book ID}
    secondeditions: [(first edition, later edition, ...), ...]
"""

import csv
from importlib.resources import files


def _rows(name: str) -> list[dict]:
    with files("langsci.catalog").joinpath("data", name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


_titles = [(int(row["id"]), row["title"]) for row in _rows("titles.csv")]

ID_to_title = {book_ID: title.replace("Superseded: ", "").replace("Forthcoming: ", "") for book_ID, title in _titles}

reversematcher = {title: book_ID for book_ID, title in _titles}
reversematcher.update({row["title"]: int(row["id"]) for row in _rows("title_aliases.csv")})  # aliases win over titles, as they always did

secondeditions = [(int(row["first_edition"]), *(int(i) for i in row["later_editions"].split())) for row in _rows("second_editions.csv")]


def title_to_ID(s: str) -> int:
    """The book ID of a title or alias (surrounding blanks and doubled blanks do not matter); -1 if there is none"""
    return reversematcher.get(s.strip().replace("  ", " "), -1)
