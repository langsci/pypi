"""langsci.elan.survey and the script eafsurvey: what is found in a directory of ELAN files."""

import csv
import importlib.util
from pathlib import Path

import pytest
from test_elan import aligned, eaf, ref, standard_tiers, tier

from langsci.elan import survey as survey_module
from langsci.elan.survey import CATEGORIES, EMPTY_GLOSS, EXAMPLES, FLAT, NESTED, UNREADABLE, summary, survey, survey_file, write_csv

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "elantools" / "eafsurvey.py"


def flat_tiers():
    return [t for t in standard_tiers() if 'TIER_ID="tx"' in t or 'TIER_ID="ft"' in t]


@pytest.fixture
def corpus(tmp_path):
    (tmp_path / "glossed.eaf").write_text(eaf(*standard_tiers()), encoding="utf-8")
    (tmp_path / "glossed_copy.EAF").write_text(eaf(*standard_tiers()), encoding="utf-8")  # same content, other name and case
    (tmp_path / "flat.eaf").write_text(eaf(*flat_tiers()), encoding="utf-8")
    # words and a tier of parts of speech below them, but no gloss tier of a known type
    pos = tier("pos", "pos-tags", [ref("p1", "a2", "N"), ref("p2", "a3", "V")], parent="words")
    nested = [*[t for t in standard_tiers() if 'TIER_ID="gl"' not in t], pos]
    (tmp_path / "nested.eaf").write_text(eaf(*nested), encoding="utf-8")
    empty = [*[t for t in standard_tiers() if 'TIER_ID="gl"' not in t], tier("gl", "gloss", [], parent="words")]
    (tmp_path / "empty_gloss.eaf").write_text(eaf(*empty), encoding="utf-8")
    (tmp_path / "notes.eaf").write_text("this is not XML", encoding="utf-8")
    (tmp_path / "readme.txt").write_text("not an eaf file", encoding="utf-8")
    (tmp_path / "deeper").mkdir()
    (tmp_path / "deeper" / "more.eaf").write_text(eaf(*flat_tiers()), encoding="utf-8")
    return tmp_path


def by_name(reports):
    return {r.name: r for r in reports}


def test_every_file_lands_in_one_category(corpus):
    reports = by_name(survey(corpus))
    assert set(reports) == {"glossed.eaf", "glossed_copy.EAF", "flat.eaf", "nested.eaf", "empty_gloss.eaf", "notes.eaf"}  # not readme.txt, not deeper/
    assert {name: r.category for name, r in reports.items()} == {
        "glossed.eaf": EXAMPLES,
        "glossed_copy.EAF": EXAMPLES,
        "flat.eaf": FLAT,
        "nested.eaf": NESTED,
        "empty_gloss.eaf": EMPTY_GLOSS,
        "notes.eaf": UNREADABLE,
    }
    assert reports["notes.eaf"].error and not reports["notes.eaf"].crash
    assert set(r.category for r in reports.values()) <= set(CATEGORIES)


def test_what_was_found_is_counted(corpus):
    glossed = by_name(survey(corpus))["glossed.eaf"]
    assert (glossed.examples, glossed.with_translation, glossed.with_primary_text, glossed.morpheme_aligned) == (2, 2, 2, 1)
    assert (glossed.transcription, glossed.translation, glossed.gloss, glossed.comment) == (1, 1, 1, 1)
    assert glossed.tiers == 5 and glossed.depth == 2
    assert by_name(survey(corpus))["flat.eaf"].depth == 1


def test_subdirectories_only_when_asked(corpus):
    assert "more.eaf" in by_name(survey(corpus, recursive=True))


def test_the_summary_counts_distinct_contents_once(corpus):
    text = summary(survey(corpus))
    assert "6 files, 5 distinct contents" in text
    line = next(line for line in text.splitlines() if line.startswith(EXAMPLES))
    assert line.split()[-4:] == ["2", "33.3", "1", "20.0"]  # two files with examples (33.3 %), one distinct content (20 %)
    assert "files with examples: 2, examples: 4" in text


def test_a_failure_of_the_reader_is_reported_as_a_crash_not_raised(corpus, monkeypatch):
    def broken(*_args, **_kwargs):
        raise RuntimeError("bug in the reader")

    monkeypatch.setattr(survey_module.ElanFile, "populate", broken)
    report = survey_file(corpus / "glossed.eaf")
    assert report.category == survey_module.CRASH and "RuntimeError" in report.crash


def test_the_csv_has_a_row_per_file_and_every_field(corpus, tmp_path):
    reports = survey(corpus)
    out = tmp_path / "survey.csv"
    write_csv(reports, out)
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert len(rows) == len(reports)
    assert {"name", "sha1", "category", "examples", "seconds", "error"} <= set(rows[0])


def test_the_script_prints_the_summary_and_writes_the_csv(corpus, tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("eafsurvey", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = tmp_path / "out.csv"
    assert module.main([str(corpus), "--csv", str(out)]) == 0
    assert "distinct contents" in capsys.readouterr().out and out.exists()
    with pytest.raises(SystemExit):
        module.main([str(tmp_path / "nothing-here")])
