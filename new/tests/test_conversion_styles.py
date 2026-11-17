"""langsci.conversion.styles: known styles, known-useless styles, and the report of unknown ones."""

import pytest

from langsci.conversion.styles import UnknownStyles, classify, normalize


@pytest.mark.parametrize("name", ["ls_Section1", "LangSci_Section1", "lsSection1", "ls_5f_Section1", "LangSci Section1"])
def test_the_spellings_of_one_style_are_one_style(name):
    style = classify(name)
    assert style.action == "section" and style.level == 1


def test_the_press_styles_have_their_meaning():
    assert classify("ls_Langinfo").action == "example-langinfo"
    assert classify("ls_Sourceline").action == "example-source"
    assert classify("ls_IMT").action == "example-gloss"
    assert classify("ls_Translation").action == "example-translation"
    assert classify("ls_Table").action == "table-cell" and classify("ls_TableHeading").action == "table-head"
    assert classify("ls_Category", "character").action == "smallcaps"
    assert classify("Emphasis", "character").action == "italic"


@pytest.mark.parametrize("name", ["Standard", "Default", "Normal (Web)", "Text body", "Plain Text", "Frame contents", "First paragraph", "lsTextNoIndent", "Body Text"])
def test_known_useless_styles_are_dropped_and_not_reported(name):
    assert classify(name).action == "drop"


def test_a_style_has_one_meaning_per_kind():
    assert classify("Standard", "character") is None
    assert classify("Strong", "character").action == "bold" and classify("Strong") is None


def test_unknown_styles_are_counted_and_reported_not_dropped_silently():
    seen = UnknownStyles()
    assert seen.met("Standard").action == "drop"
    assert seen.met("MyOwnStyle") is None and seen.met("MyOwnStyle") is None
    assert seen.met("ipa", "character") is None
    assert sorted(seen.lines()) == [
        "unknown character style 'ipa': 1 time, ignored",
        "unknown paragraph style 'MyOwnStyle': 2 times, converted as a plain paragraph",
    ]


def test_names_are_compared_without_case_spaces_and_the_odf_escapes():
    assert normalize("Heading_20_1") == normalize("heading 1") == "heading1"
