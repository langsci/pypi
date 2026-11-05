"""imtvault: example parsing, entity blacklist, Wikidata graph and its loops. Offline only."""

import json

import pytest

from langsci.imtvault import named_entities, transitiveclosure, wikidatagraph
from langsci.imtvault.extractgll import get_abbreviations
from langsci.imtvault.imtvaultconstants import GLL
from langsci.imtvault.interlinear import ExampleError, gll
from langsci.imtvault.misextractions import misextractions
from langsci.imtvault.transitiveclosure import OntologyLoopError, closure

# --- interlinear examples ---------------------------------------------------------------------


@pytest.fixture
def example():
    return gll(
        "",
        "",  # no glottocode: no Glottolog lookup
        "Ich\tsehe\t\\textit{den}\tHund%comment",
        "1\\textsc{sg}\tsee.\\textsc{prs}\t\\textsc{def.acc.m}\tdog\\footnote{a note}",
        "`I see the dog.' \\citep[12]{Doe2020}",
        filename="books/16/ch1.tex",
    )


def test_words_are_stripped_of_tex(example):
    assert example.srcwordsbare == ["Ich", "sehe", "den", "Hund"]
    assert example.imtwordsbare == ["1SG", "see.PRS", "DEF.ACC.M", "dog"]  # footnote gone, small caps upper-cased


def test_categories_come_from_small_caps(example):
    assert example.categories == ["acc", "def", "m", "prs", "sg"]


def test_translation_and_citation(example):
    assert example.citation == "Doe2020"
    assert example.trs == "I see the dog.' (Doe2020: 12)"


def test_ids_are_derived_from_provider_book_and_content(example):
    assert example.doc_ID == 16
    assert example.ID.startswith("langsci16-") and len(example.ID) == len("langsci16-") + 10


def test_html_marks_up_small_caps_and_italics(example):
    assert '<div class="glossblock">1<span class="sc">sg</span></div>' in example.html
    assert '<div class="srcblock"><span class="it">den</span></div>' in example.html


def test_footnotes_are_removed_with_their_braces(example):
    assert example.striptex("a \\footnote{note} b") == "a  b"


def test_word_count_mismatch_is_an_error():
    with pytest.raises(ExampleError, match="number of words don't match"):
        gll("", "", "a\tb", "x", "t", filename="books/1/c.tex")


def test_gll_pattern_finds_language_source_gloss_and_translation():
    found = GLL.search("\\ili{German}\\\\\n\\gll Ich sehe \\\\\n 1SG see \\\\\n\\glt `I see'\n").groupdict()
    assert found["language_name"] == "German"
    assert (found["sourceline"], found["imtline1"], found["imtline2"]) == ("Ich sehe", "1SG see", None)
    assert found["translationline"] == "`I see'"


def test_abbreviation_table():
    lines = ["\\textsc{sg} & singular \\\\", "% commented & out", "\\textsc{def} & definite \\\\", "... & ... \\\\"]
    assert get_abbreviations(lines) == {"SG": "singular", "DEF": "definite"}  # keys are upper case like the glosses


# --- NERD entities and the blacklist ----------------------------------------------------------

BLACKLISTED = "Q7946755"  # 'wasn', a radio station: a real entry of misextractions


def test_blacklisted_id_is_in_the_blacklist():
    assert BLACKLISTED in misextractions


class _Reply:
    def __init__(self, entities):
        self.text = json.dumps({"entities": entities})


def _entity(wdid, name, score):
    return {"wikidataId": wdid, "rawName": name, "confidence_score": score}


def test_nerd_result_never_contains_blacklisted_ids(monkeypatch):
    reply = _Reply(
        [
            _entity("Q183", "Germany", 0.9),
            _entity(BLACKLISTED, "wasn", 0.99),
            _entity("Q5", "human", 0.2),  # below the confidence threshold 0.4
            _entity("Q6", "M2-34", 0.9),  # stuff like M2-34 is not any good
        ]
    )
    monkeypatch.setattr(named_entities.requests, "post", lambda url, json, timeout: reply)
    cache = {}
    text = "this sentence has more than five words"
    assert named_entities.get_entities(text, nercache=cache) == [{"wdid": "Q183", "label": "Germany"}]
    assert cache[text] == [{"wdid": "Q183", "label": "Germany"}]  # the result is remembered


def test_blacklist_also_applies_to_cached_results():
    cache = {"cached text": [{"wdid": BLACKLISTED, "label": "wasn"}, {"wdid": "Q183", "label": "Germany"}]}
    assert named_entities.get_entities("cached text", nercache=cache) == [{"wdid": "Q183", "label": "Germany"}]


def test_short_texts_are_not_sent_to_the_service(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("the service must not be called")

    monkeypatch.setattr(named_entities.requests, "post", fail)
    assert named_entities.get_entities("too short here", nercache={}) == []


def test_parent_entities_use_closure_file_and_skip_blacklist(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(named_entities, "_entitiescache", None)
    monkeypatch.setattr(named_entities, "_parentcache", None)
    (tmp_path / "entitiestitles.json").write_text(json.dumps({"Q2": "state", "Q3": "thing"}))
    # ancestor, distance, descendant
    (tmp_path / "closure.csv").write_text(f"Q2\t1\tQ183\nQ3\t2\tQ183\n{BLACKLISTED}\t3\tQ183\n")
    result = named_entities.get_parent_entities([{"wdid": "Q183", "label": "Germany"}])
    assert result == [{"wdid": "Q2", "label": "state"}, {"wdid": "Q3", "label": "thing"}]
    # a blacklisted entity contributes no ancestors
    assert named_entities.get_parent_entities([{"wdid": BLACKLISTED, "label": "wasn"}]) == []


# --- Wikidata graph ---------------------------------------------------------------------------


def test_closure_lists_every_ancestor_with_its_distance():
    tree = {"A": {"p279s": ["B"]}, "B": {"p279s": ["C"]}, "C": {"p279s": None}}
    assert closure(tree) == [("B", 1, "A"), ("C", 1, "B"), ("C", 2, "A")]


def test_closure_cuts_known_loops():
    tree = {"A": {"p279s": ["B"]}, "B": {"p279s": ["C"]}, "C": {"p279s": ["B"]}}
    # C is a loop node: it is not entered as an ancestor (it still is a leaf of its own)
    assert closure(tree, knownloops=["C"]) == [("B", 1, "A"), ("B", 1, "C")]


def test_closure_stops_on_unknown_loop():
    tree = {"A": {"p279s": ["B"]}, "B": {"p279s": ["C"]}, "C": {"p279s": ["B"]}}
    with pytest.raises(OntologyLoopError, match="loop detected at B"):
        closure(tree, knownloops=[])


def test_closure_loop_through_the_leaf_itself():
    with pytest.raises(OntologyLoopError):
        closure({"A": {"p279s": ["A"]}}, knownloops=[])


def test_real_known_loops_are_a_list_of_wikidata_ids():
    assert "Q11348" in transitiveclosure.KNOWN_LOOPS  # function


def test_transitiveclosure_main_roundtrip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "superclasses.json").write_text(json.dumps({"A": {"p279s": ["B"]}, "B": {"p279s": []}}))
    transitiveclosure.main()
    assert (tmp_path / "closure.csv").read_text() == "B\t1\tA\n"


class _FakeWikidata:
    """claims by ID; counts the retrievals"""

    def __init__(self, claims):
        self.claims = claims
        self.fetched = []

    def __call__(self, ID):
        self.fetched.append(ID)
        return self.claims.get(ID)


def test_crawler_follows_superclasses_but_not_excluded_ones():
    fetch = _FakeWikidata(
        {
            "Q1": {"P31": ["Q10"], "P279": ["Q2", "Q99"]},
            "Q2": {"P279": ["Q3"], "P31": ["Q11"]},
            "Q3": {},
        }
    )
    cache = {}
    crawler = wikidatagraph.SuperclassCrawler(cache, ["Q1"], fetch=fetch, excluded=["Q99"], delay=0)
    crawler.process("Q1", first=True)
    # Q99 is excluded; the instance_of (Q10) of the initial ID is followed, that of Q2 (Q11) is not
    assert fetch.fetched == ["Q1", "Q2", "Q3", "Q10"]
    assert cache["Q1"] == {"p31s": ["Q10"], "p279s": ["Q2", "Q99"]}
    assert cache["Q2"] == {"p31s": [], "p279s": ["Q3"]}  # instance_of is only stored for the initial IDs
    assert cache["Q3"] == {"p31s": [], "p279s": None}


def test_crawler_survives_a_loop_in_the_ontology():
    fetch = _FakeWikidata({"Q1": {"P279": ["Q2"]}, "Q2": {"P279": ["Q1"]}})
    cache = {}
    wikidatagraph.SuperclassCrawler(cache, ["Q1"], fetch=fetch, delay=0).process("Q1", first=True)
    assert fetch.fetched == ["Q1", "Q2"]


def test_crawler_skips_unretrievable_items_and_novalue():
    fetch = _FakeWikidata({"Q1": {"P279": ["Q404", "novalue"]}})
    cache = {}
    wikidatagraph.SuperclassCrawler(cache, ["Q1"], fetch=fetch, delay=0).process("Q1", first=True)
    assert "Q404" not in cache and "novalue" not in cache
    assert "novalue" not in fetch.fetched
