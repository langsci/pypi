"""What was dropped from, or moved inside, `langsci.bib.bibnouns` stays that way (history/notes/bibnouns_dropped.md has the reasons)."""

import importlib
import unicodedata

import pytest

from langsci.bib import bibnouns, bibpatterns
from langsci.bib.bibtools import protect

LISTS = ("CITIES", "GEOGRAPHY", "LANGUAGENAMES", "CALENDAR", "PERSONS", "ORGANISATIONS", "RELIGION", "GERMANWORDS")


def entries(name):
    return [entry.strip() for entry in getattr(bibnouns, name)]


def lists_with(word):
    return [name for name in LISTS if word in entries(name)]


def names_only(text):
    """what the lists of names protect (not the rule for capitals inside a word)"""
    return protect(text, bibpatterns.PRESERVATIONPATTERN, inner_capitals=False)


def test_no_list_contains_a_dropped_string():
    assert {name: [w for w in entries(name) if w in set(bibnouns.EXCLUDES)] for name in LISTS if set(entries(name)) & set(bibnouns.EXCLUDES)} == {}


def test_the_dropped_strings_are_not_protected_in_a_title():
    protected = [word for word in bibnouns.EXCLUDES if "{" + word + "}" in names_only(f"A study of {word} and more")]
    assert protected == []


@pytest.mark.parametrize("word", ["Motion", "Visualization", "Neutralization", "Neutral", "Slave", "Machine", "Surface", "Version", "Rules", "Poster", "Festschrift", "To", "La", "E"])
def test_the_words_the_maintainer_dropped_are_dropped(word):
    assert word in bibnouns.EXCLUDES and lists_with(word) == []
    assert names_only(f"The {word} of Everything").count("{") == 0


def test_a_dropped_string_that_is_added_to_a_list_again_is_still_not_protected(monkeypatch):
    monkeypatch.setattr(bibnouns, "LANGUAGENAMES", list(bibnouns.LANGUAGENAMES) + ["Machine", "Visualization"])
    try:
        importlib.reload(bibpatterns)
        assert protect("A Machine for Visualization of Bantu", bibpatterns.PRESERVATIONPATTERN, inner_capitals=False) == "A Machine for Visualization of {Bantu}"
    finally:
        monkeypatch.undo()
        importlib.reload(bibpatterns)


@pytest.mark.parametrize("word", ["WordNet", "YouTube", "mtDNA", "NPs", "McDavid", "VIIth", "ciCewa", "SiSwati", "GOing", "TIGERSearch", "ChaSen", "ArcGIS"])
def test_the_words_dropped_as_redundant_are_still_protected_by_the_rule(word):
    assert lists_with(word) == [] and protect(f"On {word} today") == f"On {{{word}}} today"


MONTHS = "January February March April May June July August September October November December".split()
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
GERMAN = "Januar Februar März Mai Juni Juli Oktober Dezember Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonnabend Sonntag".split()


@pytest.mark.parametrize("word", MONTHS + DAYS + [day + "s" for day in DAYS] + GERMAN)
def test_every_month_and_every_day_of_the_week_is_in_calendar_only(word):
    assert lists_with(word) == ["CALENDAR"]
    assert f"{{{word}}}" in names_only(f"Held on {word} in Berlin")


def test_continents_and_oceans_are_geography():
    assert not hasattr(bibnouns, "CONTINENTNAMES") and not hasattr(bibnouns, "OCEANNAMES") and not hasattr(bibnouns, "COUNTRIES")
    for word in ("Africa", "Asia", "Europe", "African", "Atlantic Ocean", "Pacific", "Mediterranean"):
        assert "GEOGRAPHY" in lists_with(word)
    assert names_only("Fish of the Atlantic Ocean") == "Fish of the {Atlantic Ocean}"


def test_the_words_that_were_moved_are_where_the_maintainer_wanted_them():
    assert lists_with("Mikro") == ["GERMANWORDS"]
    assert all(lists_with(word) == ["LANGUAGENAMES"] for word in ("Roman", "Creole", "Creoles", "Pidgin", "Pidgins", "Englishes", "Englishness", "Welshness", "Babel"))
    assert all(lists_with(word) == ["GEOGRAPHY"] for word in ("East", "Eastern", "North", "Northern", "Northeast", "Northwest", "South", "Southern", "Southeast", "Southeastern", "West", "Western", "South-East", "Neanderthal"))
    assert "August" not in entries("LANGUAGENAMES") and "August" in entries("CALENDAR")
    assert "Slave" not in sum((entries(name) for name in LISTS), [])


def test_occurredreplacements_is_dissolved():
    assert not hasattr(bibnouns, "OCCURREDREPLACEMENTS") and not hasattr(bibpatterns, "OCCURREDREPLACEMENTS")
    assert lists_with("Aboriginal") == ["GEOGRAPHY"] and lists_with("Carry-the-Kettle") == ["GEOGRAPHY"]
    assert lists_with("Singlish") == ["LANGUAGENAMES"] and lists_with("Wyclifite") == ["RELIGION"]
    assert all(word in bibnouns.EXCLUDES and lists_with(word) == [] for word in ("Nano", "Phoca", "Swish"))


@pytest.mark.parametrize("name", LISTS + ("EXCLUDES",))
def test_no_list_has_an_entry_twice(name):
    words = entries(name)
    assert [word for word in set(words) if words.count(word) > 1] == []


@pytest.mark.parametrize("name", LISTS + ("EXCLUDES",))
def test_every_entry_is_in_unicode_normalization_form_nfc(name):
    assert [word for word in entries(name) if unicodedata.normalize("NFC", word) != word] == []


def test_a_word_with_a_combining_accent_is_one_entry():
    for name, word in (("GEOGRAPHY", "Quer\u00e9taro"), ("LANGUAGENAMES", "P\u0101li")):
        assert entries(name).count(word) == 1 and unicodedata.normalize("NFD", word) not in entries(name)
