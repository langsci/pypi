"""The JSON for the example store: schema, golden sample (book 98), extraction pipeline, integration. Offline only.

`data/imtvault/cldfexampleslangsci98.json` is the user's sample (196 examples). What cannot be reproduced from it:

- the 10 hex digits of `ID` for the 145 examples with non-ASCII source words (51 are reproduced; the input of the hash
  of the others is not the bare source words, and neither NFC/NFD nor TeX accent spellings give it);
- `abbrkey` and `html` of 3 examples: for two the sample has `{}` although their gloss has abbreviations the book lists;
  for the third the sample lacks `ACC` of the gloss word `(he:ACC)` (an abbreviation directly before `)`; `NF` before
  `]` is listed). Every other example lists the book's abbreviations that occur in its gloss.
"""

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

from langsci.catalog.books import book as bookinfo
from langsci.imtvault import extractgll, interlinear
from langsci.imtvault.extractgll import extract_examples, langsciextract, language_glottocode, main
from langsci.imtvault.interlinear import GlottologLookups, gll, macroareas_of
from langsci.imtvault.schema import validate, validate_integrated
from langsci.services.webglottolog import parse_ancestors

DATA = Path(__file__).parent / "data" / "imtvault"
SAMPLE = json.loads((DATA / "cldfexampleslangsci98.json").read_text(encoding="utf-8"))
BOOK_ABBREVIATIONS = {k: v for ex in SAMPLE for k, v in ex["abbrkey"].items()}
# example ID -> abbreviations the sample has although the rule would give more (see above)
ABBREVIATION_EXCEPTIONS = {
    "langsci98-df9275da5d": {},
    "langsci98-d85113e838": {},
    "langsci98-f7f2ad0cae": {k: v for k, v in BOOK_ABBREVIATIONS.items() if k != "ACC"},
}

IK = SAMPLE[0]


def sha10(example):
    return hashlib.sha256(" ".join(example["srcwordsbare"]).encode("utf-8")).hexdigest()[:10]


def stub_lookups(example=None, names=None):
    """Glottolog from the values of a sample example (or from `names`, a name -> glottocode dict)."""
    example = example or IK
    return GlottologLookups(
        glottocode=lambda name: (names or {}).get(name),
        name=lambda code: example["language_name"],
        iso=lambda code: example["language_iso6393"],
        countries=lambda code: example["countries"],
        coords=lambda code: tuple(example["coords"]),
        ancestors=lambda code: example["ancestors"],
    )


# --- the schema ---------------------------------------------------------------------------------


def test_sample_has_196_examples_and_all_validate():
    assert len(SAMPLE) == 196
    assert {tuple(validate(ex)) for ex in SAMPLE} == {()}


def test_sample_ids_are_unique():
    assert len({ex["ID"] for ex in SAMPLE}) == 196


def mutated(**changes):
    ex = json.loads(json.dumps(IK))
    for key, value in changes.items():
        if value is KeyError:
            del ex[key]
        else:
            ex[key] = value
    return ex


@pytest.mark.parametrize(
    "changes, fragment",
    [
        ({"rightsholder": KeyError}, "rightsholder: missing"),
        ({"doc_ID": "98"}, "doc_ID"),
        ({"doc_ID": True}, "doc_ID"),
        ({"surprise": 1}, "surprise: unknown key"),
        ({"ID": "langsci98-xyz"}, "ID"),
        ({"ID": "langsci99-2cfcee255e"}, "does not match provider"),
        ({"book_metalanguage": "English"}, "not a glottocode"),
        ({"licence": "CC-BY"}, "not a URL"),
        ({"wlength": 5}, "wlength"),
        ({"categories": ["K", "ABL"]}, "categories"),
        ({"language_name": KeyError}, "language group incomplete"),
        ({"language_glottocode": "Ik"}, "language_glottocode"),
        ({"coords": [1.0]}, "coords"),
        ({"countries": [{"ISO3166": "KE"}]}, "countries"),
        ({"entities": [{"wdid": "Kaabong", "label": "x"}]}, "entities"),
        ({"time": "someday"}, "time"),
        ({"citation": 5}, "citation"),
        ({"book_title": KeyError}, "book_title"),
    ],
)
def test_validate_rejects(changes, fragment):
    problems = validate(mutated(**changes))
    assert problems and any(fragment in p for p in problems), problems


def test_example_without_language_and_citation_is_valid():
    ex = mutated(citation=None)
    for key in ("language_glottocode", "language_name", "language_iso6393", "ancestors", "coords", "countries", "macroareas"):
        del ex[key]
    assert validate(ex) == []


# --- round trip through gll -----------------------------------------------------------------------


def rebuild(example):
    """A gll made from the sample's own inputs: the bare words as source and gloss, Glottolog and NERD from the sample."""
    return gll(
        f"\\ili{{Ik}} \\citep{{{example['citation']}}} \\\\\n",
        example["language_glottocode"],
        "\t".join(example["srcwordsbare"]),
        "\t".join(example["imtwordsbare"]),
        example["trs"],
        filename="books/98/chapter.tex",
        book_metalanguage=example["book_metalanguage"],
        rightsholder=example["rightsholder"],
        abbrkey=ABBREVIATION_EXCEPTIONS.get(example["ID"], BOOK_ABBREVIATIONS),
        analyze=True,
        categories="allcaps",
        lookups=stub_lookups(example),
        extract_entities=True,
        entity_finder=lambda text: example["entities"],
        extract_parent_entities=True,
        parent_entity_finder=lambda entities: example["parententities"],
    )


def test_round_trip_reproduces_the_sample_apart_from_the_id_hash():
    for example in SAMPLE:
        rebuilt = rebuild(example).__dict__
        different = {k for k in set(example) | set(rebuilt) if example.get(k, "<absent>") != rebuilt.get(k, "<absent>")}
        assert different <= {"ID", "licence_spdx"}, (example["ID"], different)  # licence_spdx is newer than the sample
        assert rebuilt["licence_spdx"] == "CC-BY-4.0"


def test_derived_fields_of_the_sample_are_reproduced_for_every_example():
    for example in SAMPLE:
        rebuilt = rebuild(example)
        for key in ("html", "categories", "srcwordsbare", "imtwordsbare", "trs", "citation", "clength", "wlength", "abbrkey"):
            assert getattr(rebuilt, key) == example[key], (example["ID"], key)


def test_id_is_provider_book_and_hash_of_the_source_words():
    reproduced = 0
    for example in SAMPLE:
        rebuilt = rebuild(example)
        assert rebuilt.ID == f"langsci98-{sha10(example)}"
        if rebuilt.ID == example["ID"]:
            reproduced += 1
        else:  # the sample's hash comes from some other input; only the 10 hex digits differ
            assert re.sub(r"[0-9a-f]{10}$", "", rebuilt.ID) == re.sub(r"[0-9a-f]{10}$", "", example["ID"])
            assert any(ord(c) > 127 for w in example["srcwordsbare"] for c in w)
    assert reproduced == 51


def test_html_marks_up_abbreviations_that_have_an_expansion():
    rebuilt = rebuild(IK)
    assert "<span class='abbr'>ABL<span class='abbrexpansion'>ablative</span></span>" in rebuilt.html
    # SPS is listed without an expansion in the sample: no span
    example = next(ex for ex in SAMPLE if "SPS" in ex["abbrkey"])
    assert "<span class='abbr'>SPS" not in rebuild(example).html


def test_macroareas_follow_the_countries_without_repetitions():
    assert macroareas_of(IK["countries"]) == IK["macroareas"] == ["Eurasia", "Africa"]
    assert macroareas_of([{"ISO3166": "UG"}, {"ISO3166": "TZ"}, {"ISO3166": "XX"}]) == ["Africa"]
    assert macroareas_of([]) == []


def test_example_without_glottocode_has_no_language_fields():
    ex = gll("", "", "a\tb", "x\ty", "t", filename="books/98/c.tex", rightsholder="R")
    assert not {"language_glottocode", "ancestors", "coords", "countries", "macroareas"} & set(ex.__dict__)


def test_missing_rightsholder_is_reported_by_validate():
    ex = gll("", "", "a\tb", "x\ty", "t", filename="books/98/c.tex", rightsholder=None)
    assert "rightsholder: missing" in validate(ex.__dict__)


def test_abbrkey_keeps_only_abbreviations_of_the_gloss_line():
    ex = gll(
        "", "", "a\tb", "x:\\textsc{sg}\t3PL", "t", filename="books/98/c.tex",
        abbrkey={"SG": "singular", "PL": "plural", "3PL": "third person plural", "ACC": None},
    )
    assert ex.abbrkey == {"SG": "singular", "3PL": "third person plural"}


# --- glottolog ancestors --------------------------------------------------------------------------

TREE_PAGE = (
    "<script> $(document).ready(function () { GLOTTOLOG3.Tree.init('tree', "
    '[{"id": "indo1319", "level": "family", "label": "Indo-European (586)", "children": ['
    '{"id": "germ1287", "label": "Germanic (106)", "children": ['
    '{"id": "stan1293", "label": "English", "children": []}, {"id": "dutc1256", "label": "Dutch", "children": []}]}]}], '
    "'extra'); }); </script>"
)


def test_ancestors_come_from_the_tree_in_the_page():
    assert parse_ancestors(TREE_PAGE, "stan1293") == [
        {"id": "indo1319", "label": "Indo-European"},
        {"id": "germ1287", "label": "Germanic"},
    ]
    assert parse_ancestors(TREE_PAGE, "indo1319") == []
    assert parse_ancestors(TREE_PAGE, "nope1234") == []
    assert parse_ancestors("<html></html>", "stan1293") == []


# --- language of an example: one-language books --------------------------------------------------


class CountingLookups:
    def __init__(self, names):
        self.names, self.calls = names, []

    def glottocode(self, name):
        self.calls.append(name)
        return self.names.get(name)


def test_all_examples_of_a_one_language_book_are_in_that_language():
    info = bookinfo(98)
    assert info.object_language.glottocode == "ikkk1242"
    lookups = CountingLookups({})
    assert language_glottocode(None, info, lookups) == "ikkk1242"
    assert language_glottocode("", info, lookups) == "ikkk1242"
    assert language_glottocode("Ik", info, lookups) == "ikkk1242"  # same name: no lookup
    assert lookups.calls == []
    # a name Glottolog cannot resolve (None or False) does not override the book's language
    assert language_glottocode("Unknownese", info, lookups) == "ikkk1242"
    lookups.names["Many"] = False
    assert language_glottocode("Many", info, lookups) == "ikkk1242"


def test_ili_naming_another_language_overrides_the_book_language():
    lookups = CountingLookups({"English": "stan1293"})
    assert language_glottocode("English", bookinfo(98), lookups) == "stan1293"


def test_books_about_several_languages_use_the_ili_name_only():
    info = bookinfo(1)
    assert info.object_language is None
    lookups = CountingLookups({"German": "stan1295"})
    assert language_glottocode("German", info, lookups) == "stan1295"
    assert language_glottocode("Klingon", info, lookups) is None
    assert language_glottocode(None, info, lookups) is None
    assert lookups.calls == ["German", "Klingon"]


# --- the extraction pipeline ----------------------------------------------------------------------

ABBREVIATIONS_TEX = "\\textsc{abl} & ablative \\\\\n\\textsc{3sg} & third person singular \\\\\n\\textsc{sps} & \\\\\n"
CHAPTER_TEX = (
    "\\section{Intro}\n"
    "\\ea\n"
    "\\ili{Ik} \\citep[12]{schrock:ed:17} \\\\\n"
    "\\gll napei\tKaabong\tpáka\\\\\n"
    "from\tKaabong:\\textsc{abl}\tup.to%comment\\\\\n"
    "\\glt `From Kaabong, up to the hill, and back.'\n"
    "\\z\n"
    "\\ea\n"
    "\\ili{English} \\\\\n"
    "\\gll Ik\tsee\\\\\n"
    "1\\textsc{sg}\tsee.\\textsc{3sg}\\\\\n"
    "\\glt `I see.'\n"
    "\\z\n"
    "\\ea\n"
    "\\gll broken\tline\\\\\n"
    "one\\\\\n"
    "\\glt `Three words, two glosses.'\n"
    "\\z\n"
    "\\ea\n"
    "\\ili{Ik} \\\\\n"
    "\\gll napei\tKaabong\tpáka\\\\\n"
    "from\tKaabong:\\textsc{abl}\tup.to\\\\\n"
    "\\glt `Same source words again.'\n"
    "\\z\n"
)
RIGHTSHOLDER = "Schrock, Terrill (ed.) 2017. The Ik language. Berlin: Language Science Press."


@pytest.fixture
def stubbed(monkeypatch):
    """Glottolog and NERD stubbed: no network."""
    lookups = GlottologLookups(
        glottocode=lambda name: {"English": "stan1293"}.get(name),
        name=lambda code: {"ikkk1242": "Ik", "stan1293": "English"}[code],
        iso=lambda code: {"ikkk1242": "ikx", "stan1293": "eng"}[code],
        countries=lambda code: IK["countries"] if code == "ikkk1242" else [],
        coords=lambda code: (34.2507, 3.61407) if code == "ikkk1242" else (),
        ancestors=lambda code: IK["ancestors"] if code == "ikkk1242" else [{"id": "indo1319", "label": "Indo-European"}],
    )
    monkeypatch.setattr(interlinear, "web_lookups", lambda: lookups)
    monkeypatch.setattr(extractgll, "web_lookups", lambda: lookups)
    return lookups


@pytest.fixture
def entities():
    asked = []

    def finder(text):
        asked.append(text)
        return [{"wdid": "Q6272909", "label": "Kaabong"}] if "Kaabong" in text else []

    finder.asked = asked
    return finder


def test_extract_examples_from_an_invented_tex_file(tmp_path, stubbed, entities, capsys):
    book = tmp_path / "98"
    book.mkdir()
    chapter = book / "chapter.tex"
    chapter.write_text(CHAPTER_TEX, encoding="utf-8")
    abbrkey = extractgll.get_abbreviations(ABBREVIATIONS_TEX.split("\n"))
    assert abbrkey == {"ABL": "ablative", "3SG": "third person singular", "SPS": None}
    examples = extract_examples(CHAPTER_TEX, str(chapter), RIGHTSHOLDER, abbrkey=abbrkey, entity_finder=entities)
    assert "skipped, number of words don't match" in capsys.readouterr().out
    assert len(examples) == 3  # the broken one is skipped
    dicts = [ex.__dict__ for ex in examples]
    assert [validate(d) for d in dicts] == [[], [], []]
    first, english, _ = dicts
    assert first["ID"].startswith("langsci98-")
    assert first["srcwordsbare"] == ["napei", "Kaabong", "páka"]
    assert first["imtwordsbare"] == ["from", "Kaabong:ABL", "up.to"]
    assert first["categories"] == ["ABL", "K"]
    assert first["abbrkey"] == {"ABL": "ablative"}
    assert first["citation"] == "schrock:ed:17"
    assert first["book_metalanguage"] == "stan1293"
    assert first["book_title"] == "The Ik language"
    assert first["rightsholder"] == RIGHTSHOLDER
    assert first["language_glottocode"] == "ikkk1242" and first["macroareas"] == ["Eurasia", "Africa"]
    assert first["coords"] == [34.2507, 3.61407]
    assert first["coordination"] == "and"
    assert first["entities"] == [{"wdid": "Q6272909", "label": "Kaabong"}]
    assert english["language_glottocode"] == "stan1293"  # \ili{English} overrides the book language
    assert english["abbrkey"] == {"3SG": "third person singular"}
    assert "polarity" not in first


def test_abbreviations_section_of_the_chapter_is_used_without_a_table(stubbed):
    tex = "\\section*{Abbreviations}\n" + ABBREVIATIONS_TEX + "\\section{Intro}\n" + CHAPTER_TEX
    examples = extract_examples(tex, "x/98/chapter.tex", RIGHTSHOLDER, extract_entities=False)
    assert examples[0].abbrkey == {"ABL": "ablative"}


def test_superseded_and_non_cc_by_books_are_skipped(stubbed):
    for book_ID in (22, 148):  # superseded; CC-BY-SA
        assert extract_examples(CHAPTER_TEX, f"x/{book_ID}/chapter.tex", "R", extract_entities=False) == []
    assert extract_examples(CHAPTER_TEX, "x/544/chapter.tex", "R", extract_entities=False) == []  # Open Text Collections


def make_books(tmp_path):
    for book_ID in (98, 22, 148):
        (tmp_path / str(book_ID)).mkdir()
        (tmp_path / str(book_ID) / "chapter.tex").write_text(CHAPTER_TEX, encoding="utf-8")
    (tmp_path / "98" / "abbreviations.tex").write_text(ABBREVIATIONS_TEX, encoding="utf-8")
    (tmp_path / "98" / "bad.tex").write_bytes(b"\\gll \xff\xfe\\\\\n")
    (tmp_path / "notabook").mkdir()
    (tmp_path / "rightsholders.csv").write_text(f'id,rightsholder\n98,"{RIGHTSHOLDER}"\n22,x\n148,y\n', encoding="utf-8")


def test_langsciextract_writes_one_valid_json_file_per_book(tmp_path, stubbed, entities, capsys):
    make_books(tmp_path)
    out = tmp_path / "out"
    written = langsciextract(str(tmp_path), out=str(out), entity_finder=entities)
    assert [Path(w).name for w in written] == ["cldfexampleslangsci98.json"]
    assert "Unicode problem" in capsys.readouterr().out  # bad.tex is skipped, the other chapter is not
    examples = json.loads((out / "cldfexampleslangsci98.json").read_text(encoding="utf-8"))
    assert len(examples) == 2  # the broken example is skipped, the repeated one is stored once
    assert all(validate(ex) == [] for ex in examples)
    assert examples[0]["abbrkey"] == {"ABL": "ablative"}  # from abbreviations.tex, not from the chapter


def test_book_without_rightsholder_is_skipped(tmp_path, stubbed, entities, capsys):
    make_books(tmp_path)
    (tmp_path / "rightsholders.csv").write_text("id,rightsholder\n", encoding="utf-8")
    assert langsciextract(str(tmp_path), out=str(tmp_path / "out"), entity_finder=entities) == []
    assert "98: no rightsholder, book skipped" in capsys.readouterr().out


def test_open_text_collections_take_the_otc_route_only(tmp_path, stubbed, entities, capsys):
    make_books(tmp_path)
    (tmp_path / "544").mkdir()  # Kilmeri texts: series Open Text Collections in the book data
    (tmp_path / "544" / "chapter.tex").write_text(CHAPTER_TEX, encoding="utf-8")
    (tmp_path / "rightsholders.csv").write_text(f'id,rightsholder\n98,"{RIGHTSHOLDER}"\n544,x\n', encoding="utf-8")
    written = langsciextract(str(tmp_path), out=str(tmp_path / "out"), entity_finder=entities)
    assert [Path(w).name for w in written] == ["cldfexampleslangsci98.json"]
    assert "544: Open Text Collections, book skipped" in capsys.readouterr().out


def test_command_line_runs_with_stubs(tmp_path, stubbed, monkeypatch):
    make_books(tmp_path)
    monkeypatch.chdir(tmp_path)
    main([str(tmp_path), "--no-entities"])
    examples = json.loads((tmp_path / "langscijson" / "cldfexampleslangsci98.json").read_text(encoding="utf-8"))
    assert len(examples) == 2
    assert all(validate(ex) == [] and ex["entities"] == [] for ex in examples)


# --- integrate_entities ---------------------------------------------------------------------------


def load_integrate_script():
    path = Path(__file__).parents[1] / "scripts" / "imtvault" / "integrate_entities.py"
    spec = importlib.util.spec_from_file_location("integrate_entities", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_integrate_entities_keeps_the_schema(capsys):
    integrate = load_integrate_script()
    examples = json.loads(json.dumps(SAMPLE[:5]))
    closure = {
        ex["ID"]: {"entities": {"Q6272909": "Kaabong"}, "parententities": {"Q2095": "Food"}} for ex in examples[:4]
    }
    result = integrate.integrate(examples, closure, "closure.json")
    assert [ex["ID"] for ex in result] == [ex["ID"] for ex in SAMPLE[:4]]
    assert f"Example {SAMPLE[4]['ID']} not found in closure.json" in capsys.readouterr().out
    for ex in result:
        assert validate_integrated(ex) == []
        assert ex["entities"] == [{"wdid": "Q6272909", "label": "Kaabong"}]
        assert ex["parententities"] == [{"wdid": "Q2095", "label": "Food"}]
        assert ex["book_URL"] == "https://langsci-press.org/catalog/book/98"
        assert ex["language"] == "https://glottolog.org/resource/languoid/id/ikkk1242"
        assert ex["label"] == " ".join(ex["srcwordsbare"])
        assert validate(ex) != []  # the extra keys are only valid after integration


def test_integrate_entities_knows_the_metalanguage_by_glottocode():
    integrate = load_integrate_script()
    assert integrate.IMT_LANGUAGE_TAGS["stan1293"] == "en-x-lgr"
    assert integrate.IMT_LANGUAGE_TAGS["stan1290"] == "fr-x-lgr"
