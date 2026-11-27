"""`langsci.imtvault.bibstrings`: the BibTeX record of the cited source as the `bibstring` of an example, and the cache that keeps it."""

import json
from types import SimpleNamespace

import pytest

from langsci.imtvault import bibstrings
from langsci.imtvault.providers import spdx

BIB = """@article{x1,
  author = {Smith, John and Doe, Jane},
  title = {A grammar of English and isiZulu},
  year = {2001},
  journal = {Language},
  volume = {1},
  pages = {1--2}
}

@book{Doe2003,
  author = {Doe, Jane},
  title = {Studies in Kiswahili},
  year = {2003},
  publisher = {Brill},
  address = {Leiden}
}
@comment{foo = bar}
"""


def test_a_record_is_normalised_and_its_title_protected():
    index, unparsed = bibstrings.records(BIB)
    assert unparsed == 0
    assert "title = {A grammar of {English} and {isiZulu}}" in index["x1"]  # the capitals of names are protected
    assert "title = {Studies in {Kiswahili}}" in index["Doe2003"]


def test_the_former_key_of_a_renamed_record_finds_it_too():
    index, _ = bibstrings.records(BIB)
    renamed = [key for key in index if key not in ("x1", "Doe2003")]
    assert len(renamed) == 1 and index[renamed[0]] == index["x1"]  # adaptkey gave the record a new key and kept the old one in ids
    assert index["x1"].startswith("@article{" + renamed[0] + ",")


def test_what_is_not_a_record_is_left_out():
    index, _ = bibstrings.records("% a preamble\n@string{lang = {Language}}\n@comment{foo = bar}\n" + BIB)
    assert "foo" not in index and "lang" not in index
    assert set(index) == set(bibstrings.records(BIB)[0])


def test_a_record_that_cannot_be_parsed_is_counted_and_left_out(capsys):
    index, unparsed = bibstrings.records("@book{Broken2000,\n  this is not a field list\n}\n\n" + BIB)
    assert unparsed == 1 and "Broken2000" not in index and "Doe2003" in index
    assert capsys.readouterr().out == ""  # the Record's own report is not printed


@pytest.mark.parametrize(
    "citation, keys",
    [
        ("Doe2003", ["Doe2003"]),
        ("michaelis:maurer:etal:22[71-98]", ["michaelis:maurer:etal:22"]),
        ("a:20, b:21", ["a:20", "b:21"]),
        ("a:20[3];b:21[4-5]", ["a:20", "b:21"]),
        ("", []),
        (None, []),
    ],
)
def test_the_keys_of_a_citation(citation, keys):
    assert bibstrings.cited_keys(citation) == keys


def test_lookup_gives_the_records_and_the_keys_that_are_not_there():
    bibliography, _ = bibstrings.records(BIB)
    text, missing = bibstrings.lookup("Doe2003[17], x1, nosuchkey", bibliography)
    assert text.count("@") == 2 and "{Kiswahili}" in text and "{isiZulu}" in text
    assert text.split("\n\n")[0] == bibliography["Doe2003"]
    assert missing == ["nosuchkey"]
    assert bibstrings.lookup("nosuchkey", bibliography) == (None, ["nosuchkey"])


def test_the_same_record_under_two_keys_is_given_once():
    bibliography, _ = bibstrings.records(BIB)
    renamed = next(key for key in bibliography if key not in ("x1", "Doe2003"))
    text, _ = bibstrings.lookup(f"x1,{renamed}", bibliography)
    assert text == bibliography["x1"]


def test_attach_sets_the_bibstring_and_collects_the_missing_keys():
    bibliography, _ = bibstrings.records(BIB)
    found, absent, none = SimpleNamespace(citation="Doe2003"), SimpleNamespace(citation="nosuchkey"), SimpleNamespace(citation=None)
    missing = set()
    for example in (found, absent, none):
        bibstrings.attach(example, bibliography, missing)
    assert found.bibstring == bibliography["Doe2003"] and not hasattr(absent, "bibstring") and not hasattr(none, "bibstring")
    assert missing == {"nosuchkey"}
    without = SimpleNamespace(citation="Doe2003")
    bibstrings.attach(without, {}, missing)  # a book without bibliography: the citation stays the key, nothing is added
    assert not hasattr(without, "bibstring") and missing == {"nosuchkey"}


# --- the cache ---------------------------------------------------------------------------------------------


@pytest.fixture
def bibfile(tmp_path):
    path = tmp_path / "0098.bib"
    path.write_text(BIB, encoding="utf-8")
    return path


def test_the_bibstrings_are_made_once_and_then_read_from_the_cache(bibfile, tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    made = bibstrings.read_bibliography(bibfile, cache, name="98")
    stored = json.loads((cache / "98.json").read_text(encoding="utf-8"))
    assert stored["records"] == made and len(stored["bibliography_sha256"]) == len(stored["code_sha256"]) == 64

    def fail(*args, **kwargs):
        raise AssertionError("the bibliography was normalised again")

    monkeypatch.setattr(bibstrings, "records", fail)
    assert bibstrings.read_bibliography(bibfile, cache, name="98") == made


def test_without_a_name_the_cache_file_has_the_stem_and_a_hash_of_the_path(bibfile, tmp_path):
    bibstrings.read_bibliography(bibfile, tmp_path / "cache")
    (name,) = [p.name for p in (tmp_path / "cache").iterdir()]
    assert name.startswith("0098-") and name.endswith(".json") and len(name) == len("0098-12345678.json")


def test_two_bibliographies_with_the_same_file_name_have_two_cache_files(tmp_path):
    for directory, title in (("a", "First"), ("b", "Second")):
        (tmp_path / directory).mkdir()
        (tmp_path / directory / "sources.bib").write_text(BIB.replace("Kiswahili", title), encoding="utf-8")
        bibstrings.read_bibliography(tmp_path / directory / "sources.bib", tmp_path / "cache")
    assert len(list((tmp_path / "cache").iterdir())) == 2


def test_an_edited_bibliography_makes_new_bibstrings(bibfile, tmp_path):
    cache = tmp_path / "cache"
    before = bibstrings.read_bibliography(bibfile, cache, name="98")
    bibfile.write_text(BIB.replace("Kiswahili", "Hausa"), encoding="utf-8")
    after = bibstrings.read_bibliography(bibfile, cache, name="98")
    assert "{Kiswahili}" in before["Doe2003"] and "{Hausa}" in after["Doe2003"]
    assert json.loads((cache / "98.json").read_text(encoding="utf-8"))["records"] == after


def test_changed_code_makes_new_bibstrings(bibfile, tmp_path, monkeypatch):
    """A noun added to bibnouns changes the protection: the bibstrings of the cache are those of the old code."""
    cache = tmp_path / "cache"
    first = bibstrings.read_bibliography(bibfile, cache, name="98")
    calls = []
    real = bibstrings.records
    monkeypatch.setattr(bibstrings, "records", lambda text: calls.append(1) or real(text))
    bibstrings.read_bibliography(bibfile, cache, name="98")
    assert calls == []  # the same code: from the cache
    monkeypatch.setattr(bibstrings, "code_hash", lambda: "another version of bibnouns")
    assert bibstrings.read_bibliography(bibfile, cache, name="98") == first and calls == [1]
    assert json.loads((cache / "98.json").read_text(encoding="utf-8"))["code_sha256"] == "another version of bibnouns"


def test_a_damaged_cache_is_made_again(bibfile, tmp_path):
    cache = tmp_path / "cache"
    made = bibstrings.read_bibliography(bibfile, cache, name="98")
    (cache / "98.json").write_text("{not json", encoding="utf-8")
    assert bibstrings.read_bibliography(bibfile, cache, name="98") == made
    (cache / "98.json").write_text('{"records": {}}', encoding="utf-8")  # no hashes
    assert bibstrings.read_bibliography(bibfile, cache, name="98") == made


def test_without_a_cache_directory_nothing_is_written(bibfile, tmp_path):
    bibstrings.read_bibliography(bibfile)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["0098.bib"]


# --- SPDX ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url, identifier",
    [
        ("https://creativecommons.org/licenses/by/4.0", "CC-BY-4.0"),
        ("https://creativecommons.org/licenses/by/4.0/", "CC-BY-4.0"),
        ("http://creativecommons.org/licenses/by/4.0/deed.de", "CC-BY-4.0"),
        ("https://creativecommons.org/licenses/by-nc-sa/4.0/", "CC-BY-NC-SA-4.0"),
        ("https://creativecommons.org/licenses/by-sa/3.0", "CC-BY-SA-3.0"),
        ("https://creativecommons.org/licenses/by-nc-nd/4.0/", "CC-BY-NC-ND-4.0"),
        ("https://creativecommons.org/publicdomain/zero/1.0/", "CC0-1.0"),
        ("https://example.org/licence", None),
        ("https://creativecommons.org/licenses/by/", None),
        ("", None),
        (None, None),
    ],
)
def test_spdx_identifier_of_a_licence_url(url, identifier):
    assert spdx(url) == identifier


# --- the bibliography under another name: main.tex says which ---------------------------------------------------------


def book_dir(tmp_path, main_tex, **files):
    for name, content in files.items():
        path = tmp_path / name.replace("__", "/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (tmp_path / "main.tex").write_text(main_tex, encoding="utf-8")
    return tmp_path


def test_localbibliography_is_the_bibliography_when_the_book_has_one(tmp_path):
    directory = book_dir(tmp_path, "\\bibliography{references}", **{"localbibliography.bib": BIB, "references.bib": BIB})
    assert bibstrings.bibliography_files(directory) == [tmp_path / "localbibliography.bib"]


def test_main_tex_names_the_bibliography_when_it_is_not_localbibliography(tmp_path):
    directory = book_dir(tmp_path, "\\begin{document}\n\\bibliography{references}\n", **{"references.bib": BIB})
    assert bibstrings.bibliography_files(directory) == [tmp_path / "references.bib"]  # the suffix may be missing
    directory = book_dir(tmp_path / "b", "\\addbibresource[location=local]{relevant/papers.bib}", **{"relevant__papers.bib": BIB})
    assert bibstrings.bibliography_files(directory) == [tmp_path / "b" / "relevant" / "papers.bib"]  # a path below the directory


def test_several_named_files_are_one_bibliography_and_missing_ones_are_ignored(tmp_path):
    directory = book_dir(tmp_path, "\\bibliography{a,b, nowhere}\n\\addbibresource{a.bib}", **{"a.bib": BIB, "b.bib": BIB.replace("Doe2003", "Doe2004")})
    assert bibstrings.bibliography_files(directory) == [tmp_path / "a.bib", tmp_path / "b.bib"]  # a is named twice, nowhere does not exist
    index = bibstrings.read_bibliography(bibstrings.bibliography_files(directory), name="x")
    assert "Doe2003" in index and "Doe2004" in index


def test_a_commented_out_bibliography_is_no_bibliography(tmp_path):
    directory = book_dir(tmp_path, "% \\bibliography{references}\n\\section{A} text % \\addbibresource{references.bib}", **{"references.bib": BIB})
    assert bibstrings.bibliography_files(directory) == []


def test_no_main_tex_and_no_localbibliography_means_no_bibliography(tmp_path):
    assert bibstrings.bibliography_files(tmp_path) == []
    assert bibstrings.bibliography_files(tmp_path / "nonexistent") == []
