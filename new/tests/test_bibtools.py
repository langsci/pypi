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
