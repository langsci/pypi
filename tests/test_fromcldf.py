"""The second route into IMTVault: `langsci.imtvault.fromcldf` (CLDF examples.csv of INEL, Glossa, CLLD, Open Text Collections),
`langsci.imtvault.providers` (document URL and licence per provider) and `langsci.services.glottolog_tree` (the ancestors of a
language from the Newick tree). Offline: Glottolog and NERD are stubbed."""

import csv
import json
import re

import pytest

from langsci.imtvault import fromcldf, providers
from langsci.imtvault.interlinear import GlottologLookups
from langsci.imtvault.schema import validate
from langsci.services import glottolog_tree

CC_BY = "https://creativecommons.org/licenses/by/4.0"
CC_BY_NC_SA = "https://creativecommons.org/licenses/by-nc-sa/4.0/"

# --- glottolog_tree ---------------------------------------------------------------------------------------

TREE = (
    "('B [bbbb1234]':1.5,('C [cccc1234][ccc]':1)'D''s group [dddd1234]':1,(E:1,'F [ffff1234]':1):1)'A [aaaa1234]':1;\n"
    "'Isolate [isol1234]';"
)


def test_ancestors_are_the_families_above_a_node_top_family_first():
    result = glottolog_tree.ancestors(TREE)
    assert result["aaaa1234"] == []
    assert result["bbbb1234"] == [("aaaa1234", "A")]
    assert result["cccc1234"] == [("aaaa1234", "A"), ("dddd1234", "D's group")]  # the ISO code is not part of the name; '' is a quote
    assert result["isol1234"] == []  # the second tree of the file


def test_a_node_without_glottocode_is_transparent():
    result = glottolog_tree.ancestors(TREE)
    assert result["ffff1234"] == [("aaaa1234", "A")]  # the unlabelled parent (E, F) is not an ancestor
    assert set(result) == {"aaaa1234", "bbbb1234", "cccc1234", "dddd1234", "ffff1234", "isol1234"}


@pytest.mark.parametrize("broken", ["('A [aaaa1234]':1", "('A [aaaa1234]' 'B [bbbb1234]')'C [cccc1234]';", "'A [aaaa1234]"])
def test_a_broken_tree_is_refused(broken):
    with pytest.raises(glottolog_tree.NewickError):
        glottolog_tree.ancestors(broken)


def test_the_json_file_is_what_fromcldf_reads(tmp_path):
    (tmp_path / "tree.txt").write_text(TREE, encoding="utf-8")
    glottolog_tree.main([str(tmp_path / "tree.txt"), str(tmp_path / "ancestors.json")])
    assert glottolog_tree.read_json(tmp_path / "ancestors.json") == glottolog_tree.ancestors(TREE)


# --- the providers: document URL and licence -----------------------------------------------------------------


def test_langsci_and_glossa_have_a_url_per_document_the_others_one_generic_url():
    assert providers.doc_url("langsci", 98) == "https://langsci-press.org/catalog/book/98"
    assert providers.doc_url("glossa", 4567) == "https://www.glossa-journal.org/article/id/4567"
    assert providers.doc_url("inelselkup", 12) == providers.doc_url("inelselkup", 99) == "https://inel.corpora.uni-hamburg.de/portal/corpora/selkup"
    assert providers.doc_url("wals", 0) == "https://wals.info/"


def test_an_unknown_provider_has_no_url_and_no_licence_and_an_empty_cell_means_not_known_yet():
    assert providers.doc_url("nosuchprovider", 1) is None and providers.licence("nosuchprovider") is None
    assert providers.doc_url("otc", 1) is None  # in the file, but the URL of the Open Text Collections is not known yet
    assert providers.licence("otc") == CC_BY


def test_the_provider_table_is_complete_for_the_providers_that_fromcldf_can_make():
    table = providers.providers()
    made = {f"inel{corpus}" for corpus in fromcldf.INEL_CORPORA} | set(fromcldf.clld_providers().values()) | {"langsci", "glossa"}
    datasets_by_title = {"Differential object marking in symmetrical voice languages", "Indefinite pronoun markers"}  # no site known
    not_checked_yet = {"elcat", "igasttdir", "jacquesestimative", "malchukovditransitives"}  # their sites did not answer when the table was made
    assert made - datasets_by_title - set(table) <= not_checked_yet  # a provider is in the table with URL and licence, or it is not in it
    for provider in sorted(made & set(table)):
        assert table[provider].doc_url.startswith("https://") and table[provider].licence.startswith("https://creativecommons.org/licenses/"), provider
    # the front end of imtvault.org chooses the licence icon by string equality with exactly these two URLs
    assert {v.licence for v in table.values()} == {CC_BY, CC_BY_NC_SA}
    assert {p for p, v in table.items() if v.licence != CC_BY} == {f"inel{corpus}" for corpus in fromcldf.INEL_CORPORA}


# --- the table of examples ----------------------------------------------------------------------------------

COLUMNS = "ID Contribution_ID Language_ID Analyzed_Word Gloss Translated_Text Meta_Language_ID Abbreviations Source".split()
CITATIONS = {**fromcldf.read_citations(), "glossa4567": "Smith, J. 2020. A paper. Glossa 5.", "cldf1": "Dryer, M. & Haspelmath, M. 2013. WALS Online."}


def row(**changes):
    values = {
        "ID": "ex1",
        "Contribution_ID": "inelselkup12",
        "Language_ID": "selk1253",
        "Analyzed_Word": "ama\tkoči",
        "Gloss": "mother\tdog-ABL",
        "Translated_Text": "‘the mother and the dog’",
        "Meta_Language_ID": "stan1293",
        "Abbreviations": '{"ABL": "ablative", "PL": "plural"}',
        "Source": "Some Corpus, text 12",
    } | changes
    return values


class Base:
    """Glottolog stubbed; counts what it was asked."""

    def __init__(self):
        self.asked = []
        self.lookups = GlottologLookups(
            glottocode=lambda name: None,
            name=lambda code: {"selk1253": "Selkup", "stan1293": "English"}[code],
            iso=lambda code: {"selk1253": "sel", "stan1293": "eng"}[code],
            countries=lambda code: self._ask("countries", code, [{"ISO3166": "RU", "label": "Russia"}]),
            coords=lambda code: self._ask("coords", code, (82.5, 62.1)),
            ancestors=lambda code: [{"id": "web00001", "label": "from the web"}],
        )

    def _ask(self, kind, code, answer):
        self.asked.append((kind, code))
        return answer


def entities(text):
    return [{"wdid": "Q25", "label": "mother"}] if "mother" in text else []


def parents(found):
    return [{"wdid": "Q9", "label": "person"}] if found else []


def convert(rows, tmp_path, **options):
    options = {
        "lookups": Base().lookups,
        "entity_finder": entities,
        "parent_entity_finder": parents,
        "citations": CITATIONS,
    } | options
    return fromcldf.convert(rows, out=str(tmp_path / "out"), **options)


def load(path):
    return json.loads(open(path, encoding="utf-8").read())


def problems(example, ignore=("ID:",)):
    """The problems `validate` finds, except that the `ID` of these examples is the external one (not `<provider><doc_ID>-<hash>`)."""
    return [p for p in validate(example) if not p.startswith(ignore)]


def test_an_inel_example(tmp_path, capsys):
    (path,) = convert([row(), row(ID="ex2")], tmp_path)
    assert path.endswith("cldfexamplesinelselkup12.json")
    first, second = load(path)
    assert (first["ID"], second["ID"]) == ("ex1", "ex2")
    assert first["provider"] == "inelselkup" and first["doc_ID"] == 12
    assert first["doc_URL"] == "https://inel.corpora.uni-hamburg.de/portal/corpora/selkup"
    assert first["licence"] == CC_BY_NC_SA
    assert first["rightsholder"].startswith("Brykina, Maria; Orlova, Svetlana; Wagner-Nagy, Beáta. 2021.")  # one citation for the corpus
    assert first["citation"] == "Some Corpus, text 12"  # where the example comes from is not the citation of the corpus
    assert first["srcwordsbare"] == ["ama", "koči"] and first["imtwordsbare"] == ["mother", "dog-ABL"]
    assert first["categories"] == ["ABL"] and first["abbrkey"] == {"ABL": "ablative"}  # only the abbreviations of this gloss line
    assert first["book_metalanguage"] == "stan1293"
    assert first["coordination"] == "and"
    assert problems(first) == []
    assert "writing" in capsys.readouterr().out


def test_the_ancestors_of_the_entities_are_added_to_the_entities(tmp_path):
    (path,) = convert([row()], tmp_path)
    (example,) = load(path)
    assert example["parententities"] == [{"wdid": "Q9", "label": "person"}]
    assert example["entities"] == [{"wdid": "Q25", "label": "mother"}, {"wdid": "Q9", "label": "person"}]


def test_the_language_fields_come_from_glottolog(tmp_path):
    (path,) = convert([row()], tmp_path)
    (example,) = load(path)
    assert (example["language_glottocode"], example["language_name"], example["language_iso6393"]) == ("selk1253", "Selkup", "sel")
    assert example["countries"] == [{"ISO3166": "RU", "label": "Russia"}] and example["coords"] == [82.5, 62.1]
    assert example["ancestors"] == [{"id": "web00001", "label": "from the web"}]
    assert example["macroareas"] == ["Eurasia"]


def test_an_example_without_language_has_no_language_fields(tmp_path):
    (path,) = convert([row(Language_ID="")], tmp_path)
    (example,) = load(path)
    assert not {"language_glottocode", "ancestors", "macroareas", "coords", "countries"} & set(example)
    assert problems(example) == []


def test_a_contribution_without_citation_is_skipped_not_written_with_an_unknown_rightsholder(tmp_path, capsys):
    assert convert([row(Contribution_ID="glossa999"), row(Contribution_ID="glossa999", ID="ex2"), row(ID="ex3")], tmp_path, citations={"glossa4567": "x"}) == []
    out = capsys.readouterr().out
    assert out.count("glossa999: no rightsholder") == 1 and out.count("inelselkup12: no rightsholder") == 1  # once per contribution
    assert not list((tmp_path / "out").glob("*"))


def test_a_glossa_article_with_the_citation_of_the_contributions_file(tmp_path):
    (tmp_path / "contributions.csv").write_text('ID,Citation\nglossa4567,"Smith, J. 2020. A paper. Glossa 5."\n', encoding="utf-8")
    citations = fromcldf.read_citations(tmp_path / "contributions.csv")
    (path,) = convert([row(Contribution_ID="glossa4567")], tmp_path, citations=citations)
    (example,) = load(path)
    assert example["rightsholder"] == "Smith, J. 2020. A paper. Glossa 5."
    assert example["doc_URL"] == "https://www.glossa-journal.org/article/id/4567"
    assert example["licence"] == CC_BY
    assert problems(example) == []


def test_the_built_in_citations_win_over_the_contributions_file(tmp_path):
    (tmp_path / "contributions.csv").write_text("ID,Citation\nineldolgan,mine\nowncorpus1,theirs\n", encoding="utf-8")
    citations = fromcldf.read_citations(tmp_path / "contributions.csv")
    assert citations["ineldolgan"].startswith("Däbritz, Chris Lasse")
    assert citations["owncorpus1"] == "theirs"


def test_a_dataset_of_clld_gets_the_name_of_the_dataset_as_provider(tmp_path):
    (path,) = convert([row(Contribution_ID="cldf1")], tmp_path)
    assert path.endswith("cldfexamplescldf1.json")
    (example,) = load(path)
    assert (example["provider"], example["doc_ID"]) == ("wals", 0)
    assert example["doc_URL"] == "https://wals.info/" and example["licence"] == CC_BY
    assert example["rightsholder"] == CITATIONS["cldf1"]


def test_a_provider_without_url_or_licence_stops_the_run_and_names_the_file_to_fill(tmp_path):
    with pytest.raises(ValueError, match="no document URL for the provider 'newcorpus'.*providers.csv"):
        convert([row(Contribution_ID="newcorpus3")], tmp_path)
    table = {**providers.providers(), "newcorpus": providers.Provider("https://example.org/", "")}
    with pytest.raises(ValueError, match="no licence for the provider 'newcorpus'"):
        convert([row(Contribution_ID="newcorpus3")], tmp_path, provider_table=table)
    assert not list((tmp_path / "out").glob("*"))


def test_a_new_provider_with_a_url_per_document_is_a_row_in_the_table(tmp_path):
    table = {**providers.providers(), "newcorpus": providers.Provider("https://example.org/texts/{doc_ID}", CC_BY)}
    (path,) = convert([row(Contribution_ID="newcorpus3")], tmp_path, provider_table=table, citations={"newcorpus3": "A. Author. 2027. Texts."})
    assert load(path)[0]["doc_URL"] == "https://example.org/texts/3"


def test_a_bad_contribution_is_skipped_with_a_message(tmp_path, capsys):
    paths = convert([row(Contribution_ID="12inel"), row(Contribution_ID="cldf99"), row(ID="ok")], tmp_path)
    assert [load(p)[0]["ID"] for p in paths] == ["ok"]
    out = capsys.readouterr().out
    assert "'12inel'" in out and "there is no CLLD dataset 99" in out


def test_different_numbers_of_words_skip_the_example(tmp_path, capsys):
    (path,) = convert([row(Gloss="mother"), row(ID="ex2")], tmp_path)
    assert [e["ID"] for e in load(path)] == ["ex2"]
    assert "inelselkup12 ex1: skipped, number of words don't match" in capsys.readouterr().out


def test_every_contribution_is_a_file_and_its_rows_must_be_together(tmp_path):
    paths = convert([row(), row(ID="ex2"), row(Contribution_ID="inelselkup13", ID="ex3")], tmp_path)
    assert [p.rsplit("cldfexamples", 1)[1] for p in paths] == ["inelselkup12.json", "inelselkup13.json"]
    assert len(load(paths[0])) == 2
    with pytest.raises(ValueError, match="not together"):
        convert([row(), row(Contribution_ID="inelselkup13"), row()], tmp_path / "again")


def test_a_file_that_is_there_is_not_made_again_unless_asked(tmp_path, capsys):
    (path,) = convert([row()], tmp_path)
    before = open(path, encoding="utf-8").read()
    assert convert([row(ID="changed")], tmp_path) == []
    assert "skipping inelselkup12, already present" in capsys.readouterr().out
    assert open(path, encoding="utf-8").read() == before
    convert([row(ID="changed")], tmp_path, overwrite=True)
    assert load(path)[0]["ID"] == "changed"


def test_nothing_is_written_for_a_skipped_contribution_not_even_an_empty_file(tmp_path):
    assert convert([], tmp_path) == []
    assert not list((tmp_path / "out").glob("*"))  # the old script wrote cldfexamplesdummy.json first


# --- Open Text Collections ---------------------------------------------------------------------------------

# the URL of the Open Text Collections is not known yet (the cell of `otc` in providers.csv is empty): an invented one for the tests
OTC_TABLE = {**providers.providers(), "otc": providers.Provider("https://otc.example.org/", CC_BY)}


def otc_row(**changes):
    return {k: v for k, v in row(**changes).items() if k not in ("Contribution_ID", "Source", "Meta_Language_ID")}


def test_a_volume_of_open_text_collections(tmp_path):
    (path,) = convert([otc_row(), otc_row(ID="ex2")], tmp_path, otc=4, provider_table=OTC_TABLE)
    assert path.endswith("cldfexamplesotc4.json")
    first, second = load(path)
    assert (first["provider"], first["doc_ID"], first["ID"]) == ("otc", 4, "ex1")
    assert first["rightsholder"] == first["citation"] and first["rightsholder"].startswith("Mohammadirad, Masoud. 2025.")
    assert first["book_metalanguage"] == "stan1293"
    assert (first["licence"], first["doc_URL"]) == (CC_BY, "https://otc.example.org/")
    assert problems(first, ignore=("ID:", "provider:")) == []  # the schema does not know the Open Text Collections' URL yet


def test_a_volume_stops_the_run_as_long_as_the_url_of_the_series_is_not_known(tmp_path):
    with pytest.raises(ValueError, match="no document URL for the provider 'otc'"):
        convert([otc_row()], tmp_path, otc=4)


def test_a_volume_without_citation_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="no citation for otc10"):
        convert([otc_row()], tmp_path, otc=10, provider_table=OTC_TABLE)


def test_the_metalanguage_of_a_volume_may_be_given(tmp_path):
    (path,) = convert([{**otc_row(), "Meta_Language_ID": "stan1295"}], tmp_path, otc=3, provider_table=OTC_TABLE)
    assert load(path)[0]["book_metalanguage"] == "stan1295"


def test_the_built_in_citations_are_those_of_the_volumes_and_corpora():
    citations = fromcldf.read_citations()
    assert sorted(citations) == sorted([f"otc{n}" for n in range(1, 10)] + [f"inel{c}" for c in fromcldf.INEL_CORPORA])
    for number in range(1, 10):
        assert f"(Open Text Collections {number})" in citations[f"otc{number}"]
    assert all(citation.strip() == citation and citation for citation in citations.values())


def test_the_clld_datasets():
    clld = fromcldf.clld_providers()
    assert clld["1"] == "wals" and len(clld) == 19 and [int(n) for n in clld] == list(range(1, 20))


# --- caches and ancestors -------------------------------------------------------------------------------------


def test_the_answers_of_glottolog_are_kept_in_the_cache_files(tmp_path):
    base = Base()
    caches = fromcldf.Caches(tmp_path / "cache")
    lookups = caches.lookups(base.lookups)
    convert([row(), row(ID="ex2")], tmp_path, lookups=lookups)
    assert sorted(base.asked) == [("coords", "selk1253"), ("countries", "selk1253")]  # asked once for two examples
    caches.save()
    assert json.loads((tmp_path / "cache" / "countrycache.json").read_text(encoding="utf-8")) == {"selk1253": [{"ISO3166": "RU", "label": "Russia"}]}
    again, second = Base(), fromcldf.Caches(tmp_path / "cache")
    convert([row()], tmp_path / "second", lookups=second.lookups(again.lookups))
    assert again.asked == []  # answered from the files


def test_ancestors_from_the_tree_and_a_message_for_a_language_that_is_not_in_it(tmp_path, capsys):
    tree = {"selk1253": [("ural1272", "Uralic"), ("sami1234", "Samoyedic")]}
    lookups = fromcldf.Caches(tmp_path / "cache").lookups(Base().lookups, tree)
    (path,) = convert([row()], tmp_path, lookups=lookups)
    assert load(path)[0]["ancestors"] == [{"id": "ural1272", "label": "Uralic"}, {"id": "sami1234", "label": "Samoyedic"}]
    assert lookups.ancestors("isol1234") == lookups.ancestors("isol1234") == []
    assert capsys.readouterr().out.count("isol1234 is a glottocode which does not have proper ancestors") == 1


# --- the command ----------------------------------------------------------------------------------------------


def test_the_command_reads_examples_csv_and_keeps_the_caches(tmp_path, monkeypatch, capsys):
    base = Base()
    monkeypatch.setattr(fromcldf, "web_lookups", lambda: base.lookups)
    monkeypatch.chdir(tmp_path)
    with open("examples.csv", "w", encoding="utf-8", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows([row(), row(ID="ex2")])
    (tmp_path / "tree.txt").write_text("('Selkup [selk1253]':1)'Uralic [ural1272]':1;", encoding="utf-8")
    fromcldf.main(["--no-entities", "--no-parents", "--glottolog-tree", "tree.txt"])
    examples = load(tmp_path / "langscijson" / "cldfexamplesinelselkup12.json")
    assert [e["ID"] for e in examples] == ["ex1", "ex2"]
    assert examples[0]["ancestors"] == [{"id": "ural1272", "label": "Uralic"}]
    assert examples[0]["entities"] == [] and examples[0]["parententities"] == []
    assert json.loads((tmp_path / "coordscache.json").read_text(encoding="utf-8")) == {"selk1253": [82.5, 62.1]}
    assert (tmp_path / "nercache.json").exists()
    fromcldf.main(["--no-entities", "--no-parents"])  # the second run: the file is there
    assert re.search(r"skipping inelselkup12, already present", capsys.readouterr().out)


def test_the_command_for_a_volume(tmp_path, monkeypatch):
    monkeypatch.setattr(fromcldf, "web_lookups", lambda: Base().lookups)
    monkeypatch.setattr(fromcldf, "providers", lambda: OTC_TABLE)
    monkeypatch.chdir(tmp_path)
    with open("examples.csv", "w", encoding="utf-8", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=["ID", "OTC_ID", "Language_ID", "Analyzed_Word", "Gloss", "Translated_Text", "Abbreviations"])
        writer.writeheader()
        writer.writerow({"ID": "ex1", "OTC_ID": "x", "Language_ID": "selk1253", "Analyzed_Word": "ama", "Gloss": "mother", "Translated_Text": "mother", "Abbreviations": "{}"})
    fromcldf.main(["--otc", "7", "--no-entities", "--no-parents"])
    (example,) = load(tmp_path / "langscijson" / "cldfexamplesotc7.json")
    assert example["provider"] == "otc" and example["rightsholder"].startswith("Gerstner-Link, Claudia. 2026.")
