import re

import pytest

from langsci.bib.bibtools import Record, normalize

BOOK = "@book{Smith2001,\n  author = {Smith, John},\n  title = {A grammar},\n  year = {2001},\n  publisher = {CUP}\n}\n"
SECOND = "\n@book{Jones2002,\n  author = {Jones, Mary},\n  title = {Another grammar},\n  year = {2002},\n  publisher = {CUP}\n}\n"


def keys(bib: str) -> list[str]:
    return [line.split("{")[1].rstrip(",") for line in bib.splitlines() if line.startswith("@")]


def test_first_record_of_a_file_is_normalized_like_the_others():
    out = normalize(BOOK + SECOND)
    assert sorted(keys(out)) == ["Jones2002", "Smith2001"]
    assert "title = {{A} grammar}" in out or "title = {A grammar}" in out
    assert "  author = " not in out  # the verbatim two-space indentation of the input is gone


def test_preamble_before_the_first_record_is_kept():
    out = normalize("% my bibliography\n" + BOOK)
    assert out.startswith("% my bibliography\n")
    assert keys(out) == ["Smith2001"]


def test_record_without_author_and_editor_is_kept():
    out = normalize("@misc{Anon1999,\n  title = {A note},\n  year = {1999}\n}\n" + SECOND)
    assert sorted(keys(out)) == ["Anon1999", "Jones2002"]


def test_unparsable_record_is_kept_verbatim_and_a_bare_at_sign_is_dropped():
    broken = "@book{Broken2000,\n  title = {x},\n  nofield\n}"
    out = normalize(SECOND + "\n" + broken + "\n\n@\n")
    assert broken in out
    assert "\n@\n" not in out and not out.rstrip().endswith("@")


def test_non_entry_records_are_kept():
    out = normalize(SECOND + '\n@string{foo = "bar"}\n')
    assert '@string{foo = "bar"}' in out


def test_restrict_matches_cited_key_after_the_key_was_renamed():
    two_authors = "@book{smith2001,\n  author = {Smith, John and Doe, Jane},\n  title = {T},\n  year = {2001},\n  publisher = {CUP}\n}\n"
    out = normalize(SECOND + "\n" + two_authors, inkeysd={"smith2001": True}, restrict=True)
    assert keys(out) == ["smithDoe2001"]
    assert "ids = {smith2001}" in out


def test_duplicate_keys_are_reported_per_call_not_across_calls():
    seen: dict = {}
    first = Record(BOOK[1:], bibtexformat=True, keys=seen)
    again = Record(BOOK[1:], bibtexformat=True, keys=seen)
    other_file = Record(BOOK[1:], bibtexformat=True)
    assert first.errors == [] or all("duplicate" not in e for e in first.errors)
    assert any("duplicate key Smith2001" in e for e in again.errors)
    assert all("duplicate" not in e for e in other_file.errors)


def test_default_arguments_are_not_shared_between_records():
    a = Record(BOOK[1:], bibtexformat=True)
    b = Record(BOOK[1:], bibtexformat=True)
    assert a.inkeysd is not b.inkeysd and a.reporting is not b.reporting


def test_record_with_quotation_marks_is_reported_and_kept_verbatim(capsys):
    rec = '@book{Smith2001,\n  author = "Smith, John",\n  title = {A grammar},\n  year = {2001},\n  publisher = {CUP}\n}'
    out = normalize(SECOND + "\n" + rec)
    assert rec in out
    printed = capsys.readouterr().out
    assert "quotation marks" in printed and "author" in printed


def test_braces_only_record_gives_no_message(capsys):
    normalize(BOOK)
    assert "could not parse" not in capsys.readouterr().out


def test_bare_integers_do_not_swallow_the_next_field():
    rec = Record(
        "article{Jones2002,\n  author = {Jones, Mary},\n  title = {T},\n  journal = {J},\n  volume = 12,\n  number = 3,\n  year = 2002,\n  pages = {1--2}\n}\n",
        bibtexformat=True,
    )
    assert rec.fields["volume"] == "{12}"
    assert rec.fields["number"] == "{3}"
    assert rec.fields["year"] == "{2002}"
    assert rec.fields["pages"] == "{1--2}"
    assert rec.errors == []


@pytest.mark.parametrize(
    "author",
    [
        '"John Smith"',
        '"John} Smith"',
        '"John\n  Smith"',
        '"John" # " Smith"',
        "jan",
    ],
)
def test_anything_but_braces_or_integer_is_kept_verbatim(author):
    rec = "@book{Smith2001,\n  author = %s,\n  title = {T},\n  year = {2001}\n}" % author
    assert rec in normalize(SECOND + "\n" + rec)


def test_record_without_any_field_is_kept_verbatim():
    rec = "@book{Empty2000,\n}"
    out = normalize(SECOND + "\n" + rec)
    assert rec in out and "biberror" not in out


def test_unspaced_bare_integers_and_month_macros_are_converted_to_numbers():
    rec = Record(
        "article{Jones2002,\n  author = {Jones, Mary},\n  title = {T},\n  journal = {J},\n  volume=2,\n  year=1999,\n  month=Jan,\n  pages = {1--2}\n}",
        bibtexformat=True,
    )
    assert rec.fields["volume"] == "{2}"
    assert rec.fields["year"] == "{1999}"
    assert rec.fields["month"] == "{1}"
    assert not any("month" in e for e in rec.errors)


@pytest.mark.parametrize("month, expected", [("{3}", "{3}"), ("{mar}", "{3}"), ("{March}", "{3}"), ("dec", "{12}")])
def test_months_are_numbered_without_error(month, expected):
    rec = Record(f"book{{A2001,\n author = {{A, B}},\n title = {{T}},\n year = {{2001}},\n month = {month}\n}}", bibtexformat=True)
    assert rec.fields["month"] == expected
    assert not any("month" in e for e in rec.errors)


def test_month_macro_only_in_month_field_and_bad_months_are_reported():
    rec = "@book{A2001,\n  author = {A, B},\n  title = {T},\n  year = {2001},\n  note = jan\n}"
    assert rec in normalize(SECOND + "\n" + rec)
    bad = Record("book{B2001,\n author = {A, B},\n title = {T},\n year = {2001},\n month = {13}\n}", bibtexformat=True)
    assert any("month" in e for e in bad.errors)


def test_a_plain_reference_with_latex_escapes_gives_the_record_of_the_same_reference_with_the_characters():
    escaped = r'Schr\"oder, Jan. 1999. Stra\ss e und {\o}resund. Language 1(4). 130-156.'
    plain = "Schröder, Jan. 1999. Straße und øresund. Language 1(4). 130-156."
    record = Record(escaped)
    assert record.bibstring == Record(plain).bibstring
    assert "@article{Schröder1999," in record.bibstring
    assert "title = {Straße und øresund}" in record.bibstring


@pytest.mark.parametrize("key", ["Cangemi.etal2015", "Cangemietal2015", "CangemiEtAl2015"])
def test_a_key_that_says_et_al_already_is_not_given_EtAl_again(key):
    bib = f"@incollection{{{key},\n  author = {{Cangemi, Francesco and Krüger, Martina and Grice, Martine}},\n  title = {{T}},\n  booktitle = {{B}},\n  year = {{2015}},\n  publisher = {{Peter Lang}},\n  pages = {{123-145}}\n}}\n"
    out = normalize(SECOND + "\n" + bib)
    assert key in keys(out) and "ids" not in out


def test_a_key_that_names_the_second_author_already_is_not_given_the_name_again():
    bib = "@article{Pierrehumbert.Pierrehumbert1990,\n  author = {Pierrehumbert, Janet and Pierrehumbert, Jeremy},\n  title = {T},\n  journal = {J},\n  volume = {1},\n  year = {1990},\n  pages = {1-2}\n}\n"
    assert "Pierrehumbert.Pierrehumbert1990" in keys(normalize(SECOND + "\n" + bib))


def test_a_line_that_no_pattern_converts_is_marked_as_not_converted():
    assert not Record("this is not a reference").converted
    assert Record("Bloomfield, Leonard. 1925. On the sound system of Germanic. Language 1(2). 130-156.").converted


def _record(fields: str) -> str:
    bib = "@article{Smith2001,\n  author = {Smith, John},\n  title = {T},\n  journal = {J},\n  volume = {1},\n  pages = {1--2},\n  year = {2001},\n" + fields + "\n}\n"
    return normalize(SECOND + "\n" + bib)


def test_missing_year_marker_does_not_replace_a_supplied_year():
    out = _record(r"year = {\biberror{no year}}")
    assert "year = {2001}" in out
    assert r"\biberror{no year}" not in out


@pytest.mark.parametrize(
    "field",
    [
        "url = {https://doi.org/10.1000/xyz.5}",
        "url = {http://dx.doi.org/10.1000/xyz.5}",
        "url = {doi.org/10.1000/xyz.5}",
        "doi = {https://doi.org/10.1000/xyz.5}",
        "doi = {10.1000/xyz.5}",
        "doi = {10.1000/xyz.5},\n  url = {https://doi.org/10.1000/xyz.5}",
        "doi = {https://doi.org/10.1000/xyz.5},\n  url = {https://doi.org/10.1000/xyz.5}",
    ],
)
def test_a_doi_address_becomes_the_doi_and_no_url_is_left(field):
    out = _record(field)
    assert "doi = {10.1000/xyz.5}" in out
    assert "url" not in out and "http" not in out and out.count("doi =") == 1


def test_an_url_is_dropped_with_its_urldate_if_there_is_a_doi():
    out = _record("doi = {10.1000/xyz},\n  url = {https://repository.example.org/paper.pdf},\n  urldate = {2024-01-05}")
    assert "doi = {10.1000/xyz}" in out and "url" not in out


def test_an_url_that_is_no_doi_address_stays_without_a_doi():
    out = _record("url = {https://repository.example.org/paper.pdf},\n  urldate = {2024-01-05}")
    assert "url = {https://repository.example.org/paper.pdf}" in out and "urldate = {2024-01-05}" in out and "doi" not in out


def test_the_doi_of_an_existing_doi_field_wins_over_the_one_in_the_url():
    out = _record("doi = {10.1000/one},\n  url = {https://doi.org/10.1000/two}")
    assert "doi = {10.1000/one}" in out and "two" not in out


def test_a_doi_in_a_plain_reference_is_given_as_doi_field():
    record = Record("Bloomfield, Leonard. 1925. On the sound system of Germanic. Language 1(2). 130-156. https://doi.org/10.2307/409540")
    assert "doi = {10.2307/409540}" in record.bibstring and "url" not in record.bibstring


PLAIN = "Bloomfield, Leonard. 1925. On the sound system of Germanic. Language 1(2). 130-156."


@pytest.mark.parametrize(
    "doi",
    [
        "10.12345/abc24121999def",
        "10.12345/abc24-12-1999def",
        "10.12345/abc24.12.1999def",
        "10.12345/abc24/12/1999",
        "10.1017/9781009024310",
    ],
)
@pytest.mark.parametrize("form", ["{}", "doi:{}", "https://doi.org/{}", "doi: {}."])
def test_a_doi_in_a_plain_reference_gives_the_doi_and_no_date_of_access(form, doi):
    bibstring = Record(f"{PLAIN} {form.format(doi)}").bibstring
    assert f"doi = {{{doi}}}" in bibstring
    assert "urldate" not in bibstring and "url" not in bibstring and "note" not in bibstring
    assert "pages = {130--156}" in bibstring and "volume = {1}" in bibstring


def test_a_doi_in_the_middle_of_a_plain_reference_does_not_disturb_the_other_fields():
    bibstring = Record("Wolff, H. Ekkehard. 2022. A Historical Phonology of Central Chadic. Cambridge: Cambridge University Press. doi:10.1017/9781009024310").bibstring
    assert "doi = {10.1017/9781009024310}" in bibstring and "publisher = {Cambridge University Press}" in bibstring and "urldate" not in bibstring


def test_a_real_date_of_access_in_a_plain_reference_is_still_found():
    bibstring = Record(f"{PLAIN} http://www.example.org/paper.pdf (accessed 24.12.1999)").bibstring
    assert "urldate = {1999-12-24}" in bibstring and "note" not in bibstring and "url = {http://www.example.org/paper.pdf}" in bibstring


@pytest.mark.parametrize("note", ["24121999", "note 1999-12-2400", "12/24/19999"])
def test_digits_that_only_look_like_a_date_are_no_date_of_access(note):
    assert "urldate" not in _record(f"note = {{{note}}},\n  url = {{https://example.org/x}}")


@pytest.mark.parametrize("note", ["doi:10.12345/abc24-12-1999def", "https://doi.org/10.12345/abc24-12-1999def", "see http://www.example.org/a24-12-1999b"])
def test_a_date_inside_a_doi_or_an_address_in_the_note_is_no_date_of_access(note):
    out = _record(f"note = {{{note}}}")
    assert "urldate" not in out and note in out


def test_a_date_of_access_in_the_note_of_a_record_is_moved_to_urldate():
    out = _record("note = {accessed 2020-03-01},\n  url = {https://example.org/x}")
    assert "urldate = {2020-03-01}" in out


@pytest.mark.parametrize(
    "note, date",
    [
        ("accessed 2020-03-01", "2020-03-01"),
        ("(accessed 2020-3-1)", "2020-03-01"),
        ("Last accessed on 24.12.1999", "1999-12-24"),
        ("[retrieved 3/4/2021]", "2021-04-03"),
        ("accessed: 12/24/1999", "1999-12-24"),
        ("abgerufen am 1.2.2020", "2020-02-01"),
        ("24/12/1999", "1999-12-24"),
    ],
)
def test_a_date_of_access_in_the_note_becomes_urldate_in_iso_form_without_the_words_around_it(note, date):
    out = _record(f"note = {{{note}}},\n  url = {{https://example.org/x}}")
    assert f"urldate = {{{date}}}" in out and "note" not in out and "accessed" not in out.lower().replace("urldate", "")


def test_text_around_the_date_of_access_in_the_note_stays_but_the_words_of_access_do_not():
    out = _record("note = {Slides. Accessed 2020-03-01. Online},\n  url = {https://example.org/x}")
    assert "urldate = {2020-03-01}" in out and "note = {Slides. Online}" in out


@pytest.mark.parametrize("given, date", [("{24.12.1999}", "1999-12-24"), ("{[2020-3-1]}", "2020-03-01"), ("{accessed 5/6/2019}", "2019-06-05"), ("{2020-03-01}", "2020-03-01")])
def test_an_urldate_field_is_converted_to_iso_form(given, date):
    assert f"urldate = {{{date}}}" in _record(f"url = {{https://example.org/x}},\n  urldate = {given}")


@pytest.mark.parametrize("given", ["{March 2020}", "{2020}", "{31.2.2020}", "{2020-13-01}"])
def test_an_urldate_that_is_no_date_is_left_alone(given):
    assert f"urldate = {given}" in _record(f"url = {{https://example.org/x}},\n  urldate = {given}")


def test_the_date_behind_an_url_becomes_urldate_in_iso_form():
    out = _record("url = {https://example.org/x [24.12.1999]}")
    assert "url = {https://example.org/x}" in out and "urldate = {1999-12-24}" in out


from langsci.bib import bibnouns
from langsci.bib.bibpatterns import PRESERVATIONPATTERN
from langsci.bib.bibtools import protect


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Using BibTeX and ChatGPT for isiZulu", "Using {BibTeX} and {ChatGPT} for {isiZulu}"),
        ("The DPs in an fMRI study of DNA", "The {DPs} in an {fMRI} study of {DNA}"),
        ("Ill-Intentioned Title-Case Words", "Ill-Intentioned Title-Case Words"),  # a capital that begins a part of a hyphenated word is no inner capital
        ("A {DP} and {{ChatGPT}} stay", "A {DP} and {{ChatGPT}} stay"),
        ("{Whole Title With BibTeX}", "{Whole Title With {BibTeX}}"),  # the braces around a field value are no protection
        ("{{Whole Title With BibTeX}}", "{{Whole Title With BibTeX}}"),
        (r"A formula $McX$ and \LaTeX and \textsc{DNA}", r"A formula $McX$ and \LaTeX and \textsc{DNA}"),
        ("Plain lower case title", "Plain lower case title"),
    ],
)
def test_words_with_a_capital_after_the_first_letter_are_protected_once(title, expected):
    assert protect(title) == expected


def test_a_name_is_protected_as_a_word_and_not_inside_longer_words_or_braces():
    assert protect("Teilnehmer und Teil der {Bantu} Bantusprachen Bantu", PRESERVATIONPATTERN, inner_capitals=False) == "Teilnehmer und {Teil} der {Bantu} Bantusprachen {Bantu}"


def test_german_words_keep_their_capital_and_the_lower_case_ones_are_untouched():
    assert protect("Mehrsprachigkeit und Theorie der Bildung", PRESERVATIONPATTERN, inner_capitals=False) == "{Mehrsprachigkeit} und {Theorie} der {Bildung}"
    assert "Mehrsprachigkeit" in "".join(bibnouns.GERMANWORDS) and "{Theorie}" in protect("Theorie", PRESERVATIONPATTERN, inner_capitals=False)


def test_the_german_words_are_plain_capitalised_words_that_no_other_list_has():
    other = set().union(*(set(getattr(bibnouns, name)) for name in ("CITIES", "GEOGRAPHY", "CALENDAR", "LANGUAGENAMES", "PERSONS", "ORGANISATIONS", "RELIGION", "EXCLUDES")))
    words = bibnouns.GERMANWORDS
    assert len(words) == len(set(words))
    assert all(re.fullmatch(r"[\w-]+", word) and all(part[0].isupper() and not any(c.isupper() for c in part[1:]) for part in word.split("-")) for word in words)
    assert not other & set(words)


def test_a_plain_reference_gets_no_field_for_a_missing_title_part():
    assert "booktitle" not in Record("Smith, John. 2001. The grammar of English. Cambridge: Cambridge University Press.").bibstring


def test_a_title_of_a_record_is_protected_in_the_normalized_file():
    bib = "@article{Smith2001,\n  author = {Smith, John},\n  title = {Mehrsprachigkeit in isiZulu und Ill-Intentioned Teilnehmer},\n  journal = {J},\n  volume = {1},\n  pages = {1--2},\n  year = {2001}\n}\n"
    assert "title = {{Mehrsprachigkeit} in {isiZulu} und Ill-Intentioned Teilnehmer}" in normalize(SECOND + "\n" + bib)


@pytest.mark.parametrize(
    "title, expected",
    [
        ("A study: the details", "A study: {T}he details"),
        ("A study: a first look. and more? yes! done", "A study: {A} first look. {A}nd more? {Y}es! {D}one"),
        ("A study of things", "A study of things"),
    ],
)
def test_the_first_letter_after_a_colon_or_a_full_stop_is_made_a_protected_capital(title, expected):
    """decided by the maintainer: the letter after `:` (and `.`, `?`, `!`) is upper-cased and protected, so that the subtitle starts with a capital; one pair of braces is enough"""
    bib = f"@article{{Smith2001,\n  author = {{Smith, John}},\n  title = {{{title}}},\n  journal = {{J}},\n  volume = {{1}},\n  pages = {{1--2}},\n  year = {{2001}}\n}}\n"
    assert f"title = {{{expected}}}" in normalize(SECOND + "\n" + bib)
