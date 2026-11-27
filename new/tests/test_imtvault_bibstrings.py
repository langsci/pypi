"""The `bibstring` of the examples of the books (`extractgll`), of the table of another source (`cldf2imtvault --sources`), and the `licence_spdx`.
Offline: Glottolog and NERD are stubbed (the fixtures of test_imtvault_json)."""

import csv
import json

import pytest
from test_fromcldf import COLUMNS, Base, row
from test_imtvault_json import ABBREVIATIONS_TEX, CHAPTER_TEX, RIGHTSHOLDER, entities, stubbed  # noqa: F401  (fixtures)

from langsci.imtvault import bibstrings, fromcldf
from langsci.imtvault.extractgll import langsciextract, main
from langsci.imtvault.providers import Provider, providers
from langsci.imtvault.schema import validate

BIB = """@book{schrock:ed:17,
  editor = {Schrock, Terrill},
  title = {The Ik language: Dictionary and grammar sketch},
  year = {2017},
  publisher = {Language Science Press},
  address = {Berlin}
}

@book{other:20,
  author = {Other, An},
  title = {Studies in French},
  year = {2020},
  publisher = {Brill},
  address = {Leiden}
}
"""


def book(tmp_path, bib=BIB, bibs=None, name="localbibliography.bib"):
    """The directory of book 98 with its chapter, its rightsholder and its bibliography."""
    (tmp_path / "98").mkdir()
    (tmp_path / "98" / "chapter.tex").write_text(CHAPTER_TEX, encoding="utf-8")
    (tmp_path / "98" / "abbreviations.tex").write_text(ABBREVIATIONS_TEX, encoding="utf-8")
    (tmp_path / "rightsholders.csv").write_text(f'id,rightsholder\n98,"{RIGHTSHOLDER}"\n', encoding="utf-8")
    if bib is not None:
        target = tmp_path / "98" / name if bibs is None else bibs / name
        target.parent.mkdir(exist_ok=True)
        target.write_text(bib, encoding="utf-8")


def extract(tmp_path, entities, **options):
    (path,) = langsciextract(str(tmp_path), out=str(tmp_path / "out"), entity_finder=entities, **options)
    return json.loads(open(path, encoding="utf-8").read())


def test_the_example_gets_the_bibtex_record_of_its_cited_source(tmp_path, stubbed, entities):  # noqa: F811
    book(tmp_path)
    (cited,) = [e for e in extract(tmp_path, entities) if e["citation"]]
    assert cited["citation"] == "schrock:ed:17"  # the key stays as it was written
    assert cited["bibstring"].startswith("@book{") and "editor = {Schrock, Terrill}" in cited["bibstring"]
    # the record is the normalised one: the first letter after the colon is protected, as in every title that normalizebib makes
    assert "title = {The Ik language: {D}ictionary and grammar sketch}" in cited["bibstring"] and "other:20" not in cited["bibstring"]
    assert validate(cited) == []


def test_an_example_without_citation_has_no_bibstring(tmp_path, stubbed, entities):  # noqa: F811
    book(tmp_path)
    examples = extract(tmp_path, entities)
    assert [("bibstring" in e) for e in examples] == [e["citation"] is not None for e in examples]
    assert any(e["citation"] is None for e in examples)


def test_a_book_without_bibliography_keeps_the_key_and_says_nothing(tmp_path, stubbed, entities, capsys):  # noqa: F811
    book(tmp_path, bib=None)
    examples = extract(tmp_path, entities)
    assert [e["citation"] for e in examples if e["citation"]] == ["schrock:ed:17"]
    assert not any("bibstring" in e for e in examples)
    assert "bibliography" not in capsys.readouterr().out
    assert all(validate(e) == [] for e in examples)


def test_a_key_that_the_bibliography_does_not_have_keeps_the_key_and_is_reported(tmp_path, stubbed, entities, capsys):  # noqa: F811
    book(tmp_path, bib=BIB.replace("schrock:ed:17", "someone:else:17"))
    examples = extract(tmp_path, entities)
    assert [e["citation"] for e in examples if e["citation"]] == ["schrock:ed:17"] and not any("bibstring" in e for e in examples)
    out = capsys.readouterr().out
    assert "98: 1 cited keys are not in the bibliography" in out and "schrock:ed:17" in out


def test_the_downloaded_bibliographies_are_found_by_the_number_of_the_book(tmp_path, stubbed, entities):  # noqa: F811
    book(tmp_path, bibs=tmp_path / "bibs", name="0098.bib")
    examples = extract(tmp_path, entities, bibs=str(tmp_path / "bibs"))
    assert any(e.get("bibstring", "").startswith("@book{") for e in examples)


def test_the_bibliography_of_the_book_directory_comes_first(tmp_path, stubbed, entities):  # noqa: F811
    book(tmp_path)
    (tmp_path / "bibs").mkdir()
    (tmp_path / "bibs" / "0098.bib").write_text(BIB.replace("Dictionary and grammar sketch", "THE OTHER FILE"), encoding="utf-8")
    examples = extract(tmp_path, entities, bibs=str(tmp_path / "bibs"))
    assert not any("THE OTHER FILE" in e.get("bibstring", "") for e in examples)


def test_the_second_run_reads_the_bibstrings_from_the_cache(tmp_path, stubbed, entities, monkeypatch):  # noqa: F811
    book(tmp_path)
    first = extract(tmp_path, entities, cache_dir=str(tmp_path / "cache"))
    assert (tmp_path / "cache" / "98.json").exists()

    def fail(text):
        raise AssertionError("the bibliography was normalised again")

    monkeypatch.setattr(bibstrings, "records", fail)
    (tmp_path / "out" / "cldfexampleslangsci98.json").unlink()
    assert extract(tmp_path, entities, cache_dir=str(tmp_path / "cache")) == first


def test_the_command_keeps_a_cache_unless_told_not_to(tmp_path, stubbed, monkeypatch):  # noqa: F811
    book(tmp_path)
    monkeypatch.chdir(tmp_path)
    main([str(tmp_path), "--no-entities", "--no-cache"])
    assert not (tmp_path / "bibstringcache").exists()
    main([str(tmp_path), "--no-entities"])
    assert (tmp_path / "bibstringcache" / "98.json").exists()
    main([str(tmp_path), "--no-entities", "--cache", str(tmp_path / "elsewhere")])
    assert (tmp_path / "elsewhere" / "98.json").exists()
    examples = json.loads((tmp_path / "langscijson" / "cldfexampleslangsci98.json").read_text(encoding="utf-8"))
    assert any("bibstring" in e for e in examples)


# --- licence_spdx --------------------------------------------------------------------------------------------


def test_the_examples_of_the_press_carry_the_spdx_identifier_of_their_licence(tmp_path, stubbed, entities):  # noqa: F811
    book(tmp_path, bib=None)
    examples = extract(tmp_path, entities)
    assert {(e["licence"], e["licence_spdx"]) for e in examples} == {("https://creativecommons.org/licenses/by/4.0", "CC-BY-4.0")}
    assert all(validate(e) == [] for e in examples)


def test_the_schema_checks_that_the_spdx_identifier_belongs_to_the_licence(tmp_path, stubbed, entities):  # noqa: F811
    book(tmp_path, bib=None)
    (example, *_) = extract(tmp_path, entities)
    assert validate({**example, "licence_spdx": "CC-BY-NC-SA-4.0"}) == ["licence_spdx: 'CC-BY-NC-SA-4.0' is not the SPDX identifier of 'https://creativecommons.org/licenses/by/4.0'"]
    assert validate({**example, "bibstring": 5}) == ["bibstring: int, expected str"]


# --- the table of another source -------------------------------------------------------------------------------


def convert(rows, tmp_path, **options):
    options = {"lookups": Base().lookups, "citations": fromcldf.read_citations(), "extract_entities": False, "extract_parent_entities": False} | options
    (path,) = fromcldf.convert(rows, out=str(tmp_path / "out"), **options)
    return json.loads(open(path, encoding="utf-8").read())


def test_inel_examples_are_cc_by_nc_sa_and_say_so_in_spdx(tmp_path):
    (example,) = convert([row()], tmp_path)
    assert (example["licence"], example["licence_spdx"]) == ("https://creativecommons.org/licenses/by-nc-sa/4.0/", "CC-BY-NC-SA-4.0")
    assert validate(example) == [e for e in validate(example) if e.startswith("ID:")]  # only the external ID is not the one of the press


def test_a_source_in_the_bibliography_of_the_dataset_gives_the_bibstring(tmp_path, capsys):
    bibliography, _ = bibstrings.records(BIB)
    first, second = convert([row(Source="schrock:ed:17[71-98]"), row(ID="ex2", Source="nowhere:1")], tmp_path, bibliography=bibliography)
    assert first["citation"] == "schrock:ed:17[71-98]" and first["bibstring"].startswith("@book{")
    assert second["citation"] == "nowhere:1" and "bibstring" not in second  # the key stays, nothing is made up
    assert "1 cited keys are not in the bibliography" in capsys.readouterr().out


def test_without_a_bibliography_the_citation_is_the_source_as_before(tmp_path):
    (example,) = convert([row(Source="schrock:ed:17")], tmp_path)
    assert example["citation"] == "schrock:ed:17" and "bibstring" not in example


def test_a_volume_of_open_text_collections_has_no_bibstring(tmp_path):
    bibliography, _ = bibstrings.records(BIB)
    table = {**providers(), "otc": Provider("https://otc.example.org/", "https://creativecommons.org/licenses/by/4.0")}
    otc_row = {k: v for k, v in row().items() if k not in ("Contribution_ID", "Source", "Meta_Language_ID")}
    (example,) = convert([otc_row], tmp_path, otc=4, provider_table=table, bibliography=bibliography)
    assert "bibstring" not in example and example["licence_spdx"] == "CC-BY-4.0"


def test_the_command_keeps_the_bibstrings_of_the_sources_in_the_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(fromcldf, "web_lookups", lambda: Base().lookups)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "sources.bib").write_text(BIB, encoding="utf-8")
    with open("examples.csv", "w", encoding="utf-8", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerow(row(Source="other:20[3]"))
    fromcldf.main(["--no-entities", "--no-parents", "--sources", "sources.bib"])
    assert len(list((tmp_path / "bibstringcache").glob("sources-*.json"))) == 1  # the name has a hash of the path: two sources.bib never share a file
    (example,) = json.loads((tmp_path / "langscijson" / "cldfexamplesinelselkup12.json").read_text(encoding="utf-8"))
    assert "title = {Studies in {French}}" in example["bibstring"]  # normalised: the name of a language keeps its capital


# --- a key means something in one bibliography only ---------------------------------------------------------------


def test_the_same_key_in_two_books_is_two_different_works(tmp_path, stubbed, entities):  # noqa: F811
    for number, title in ((98, "The Ik language"), (99, "A completely different book")):
        (tmp_path / str(number)).mkdir()
        (tmp_path / str(number) / "chapter.tex").write_text(CHAPTER_TEX, encoding="utf-8")  # both cite schrock:ed:17
        (tmp_path / str(number) / "localbibliography.bib").write_text(BIB.replace("The Ik language", title), encoding="utf-8")
    (tmp_path / "rightsholders.csv").write_text(f'id,rightsholder\n98,"{RIGHTSHOLDER}"\n99,"{RIGHTSHOLDER}"\n', encoding="utf-8")
    paths = langsciextract(str(tmp_path), out=str(tmp_path / "out"), entity_finder=entities, cache_dir=str(tmp_path / "cache"))
    cited = {}
    for path in paths:
        (example,) = [e for e in json.loads(open(path, encoding="utf-8").read()) if e["citation"]]
        cited[example["doc_ID"]] = example["bibstring"]
    assert set(cited) == {98, 99} and all(key for key in cited.values())
    assert "title = {The Ik language: {D}ictionary" in cited[98] and "title = {A completely different book: {D}ictionary" in cited[99]
    assert sorted(p.name for p in (tmp_path / "cache").iterdir()) == ["98.json", "99.json"]  # a cache file per book


def test_the_same_key_in_two_contributions_of_one_table_is_two_different_works(tmp_path):
    (tmp_path / "bibs").mkdir()
    (tmp_path / "bibs" / "inelselkup12.bib").write_text(BIB, encoding="utf-8")
    (tmp_path / "bibs" / "inelselkup13.bib").write_text(BIB.replace("Studies in French", "Studies in Latin"), encoding="utf-8")
    directory = tmp_path / "bibs"
    rows = [row(Source="other:20"), row(Contribution_ID="inelselkup13", ID="ex2", Source="other:20"), row(Contribution_ID="inelselkup14", ID="ex3", Source="other:20")]
    lookups = Base().lookups
    options = {"lookups": lookups, "citations": fromcldf.read_citations(), "extract_entities": False, "extract_parent_entities": False}
    cache = str(tmp_path / "cache")
    bibliographies = {name: bibstrings.read_bibliography(directory / f"{name}.bib", cache, name=name) for name in ("inelselkup12", "inelselkup13")}
    paths = fromcldf.convert(rows, out=str(tmp_path / "out"), bibliography=lambda contribution: bibliographies.get(contribution, {}), **options)
    found = {}
    for path in paths:
        (example,) = json.loads(open(path, encoding="utf-8").read())
        found[example["ID"]] = example.get("bibstring")
    assert "{French}" in found["ex1"] and "{Latin}" in found["ex2"] and found["ex3"] is None  # no bibliography for the third: the key stays


def test_the_command_takes_a_directory_with_a_bibliography_per_contribution(tmp_path, monkeypatch):
    monkeypatch.setattr(fromcldf, "web_lookups", lambda: Base().lookups)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bibs").mkdir()
    (tmp_path / "bibs" / "inelselkup12.bib").write_text(BIB, encoding="utf-8")
    with open("examples.csv", "w", encoding="utf-8", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows([row(Source="other:20"), row(Contribution_ID="inelselkup13", ID="ex2", Source="other:20")])
    fromcldf.main(["--no-entities", "--no-parents", "--sources", "bibs"])
    (first,) = json.loads((tmp_path / "langscijson" / "cldfexamplesinelselkup12.json").read_text(encoding="utf-8"))
    (second,) = json.loads((tmp_path / "langscijson" / "cldfexamplesinelselkup13.json").read_text(encoding="utf-8"))
    assert "bibstring" in first and "bibstring" not in second
    assert [p.name for p in (tmp_path / "bibstringcache").iterdir()] == ["inelselkup12.json"]


def test_the_bibliography_that_main_tex_names_gives_the_bibstring(tmp_path, stubbed, entities):  # noqa: F811
    book(tmp_path, bib=None)
    (tmp_path / "98" / "main.tex").write_text("\\begin{document}\n\\bibliography{references}\n", encoding="utf-8")
    (tmp_path / "98" / "references.bib").write_text(BIB, encoding="utf-8")
    (cited,) = [e for e in extract(tmp_path, entities, cache_dir=str(tmp_path / "cache")) if e["citation"]]
    assert cited["citation"] == "schrock:ed:17" and cited["bibstring"].startswith("@book{")
    assert (tmp_path / "cache" / "98.json").exists()  # the cache is named after the book, not after the file
