"""The citation patterns of the shared markup layer: a capitalised word in front of a year is an author unless it is on the list of words that are not
(`langsci.latex.texpatterns.CAPITALISED_BEFORE_YEAR`): `In 1999` and `November 2000` are no citations."""

import re

import pytest

from langsci.conversion.markup import citations_and_examples
from langsci.latex.texpatterns import CAPITALISED_BEFORE_YEAR, not_an_author_lookahead


@pytest.mark.parametrize(
    "text",
    [
        "In 1999 he moved.",
        "He moved to Berlin. November 2000 was cold.",
        "(In 1999) he moved.",
        "In (1999) he moved.",
        "Since 1999 and until 2001",
        "Seit 2000, im Dezember 2001",
        "Windows 2000",
        "Roles aligned with ISO 17100/18587 standards",  # not the author SO, not the year 1710
        "Smith 17100 is a number",
        "xSmith 1999",
    ],
)
def test_a_word_that_is_no_author_before_a_year_makes_no_citation(text):
    assert citations_and_examples(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Smith 1999 says", r"\citealt{Smith1999} says"),
        ("(Smith 1999)", r"\citep{Smith1999}"),
        ("Smith (1999) says", r"\citet{Smith1999} says"),
        ("Winter 1999 shows", r"\citealt{Winter1999} shows"),  # also a word, but a surname: not on the list
        ("May 2000 shows", r"\citealt{May2000} shows"),
        ("Inge 1999 shows", r"\citealt{Inge1999} shows"),  # In is only matched as a whole word
        ("In Smith 1999", r"In \citealt{Smith1999}"),
        ("In 1999 Smith 2001 agrees", r"In 1999 \citealt{Smith2001} agrees"),
    ],
)
def test_authors_are_still_cited(text, expected):
    assert citations_and_examples(text) == expected


def test_the_list_keeps_out_words_that_are_also_surnames_and_works_as_a_lookahead():
    assert {"In", "November", "Since", "Seit", "Windows"} <= CAPITALISED_BEFORE_YEAR
    assert not CAPITALISED_BEFORE_YEAR & {"May", "March", "Winter", "Spring", "Prior", "Till", "Dal", "Mai", "Mayo"}  # also surnames: a citation may be meant
    assert all(word[0].isupper() for word in CAPITALISED_BEFORE_YEAR)
    lookahead = re.compile(not_an_author_lookahead() + r"\w+")
    assert lookahead.fullmatch("Smith") and lookahead.fullmatch("Inge") and not lookahead.fullmatch("In") and not lookahead.fullmatch("November")
