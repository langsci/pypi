"""The commands eaf2cldf and flex2cldf: the conversions of the web service on the command line."""

import csv
import io

import pytest
from test_elan import FIRST, SECOND, eaf, standard_tiers
from test_flex import flextext, morph, phrase, text, word

from langsci.cli import eaf2cldf, flex2cldf


@pytest.fixture
def files(tmp_path):
    (tmp_path / "text.eaf").write_text(eaf(*standard_tiers()), encoding="utf-8")
    (tmp_path / "my.text.eaf").write_text(eaf(*standard_tiers()), encoding="utf-8")  # a dot in the name must not eat the rest
    (tmp_path / "broken.eaf").write_text("not xml", encoding="utf-8")
    (tmp_path / "bare.eaf").write_text(eaf(*[t for t in standard_tiers() if 'TIER_ID="gl"' not in t]), encoding="utf-8")
    body = phrase([word(morph("stem", "kaikuxi", "jaguar"), txt="kaikuxi")], translation="The jaguar.", segnum="1")
    (tmp_path / "texts.flextext").write_text(flextext(text(body, abbreviation="po2")), encoding="utf-8")
    return tmp_path


def test_eaf2cldf_writes_the_csv_and_the_latex_of_every_file(files, capsys):
    out = files / "out"
    assert eaf2cldf.main([str(files / "text.eaf"), str(files / "my.text.eaf"), "--out", str(out), "--languages", "any"]) == 0
    rows = list(csv.reader(io.StringIO((out / "text.csv").read_text(encoding="utf-8"))))
    assert rows[1:] == [list(FIRST), list(SECOND)]
    assert "\\ea\\label{ex:a1}" in (out / "text.tex").read_text(encoding="utf-8")
    assert (out / "my.text.csv").exists() and (out / "my.text.tex").exists()
    assert "2 examples" in capsys.readouterr().out


def test_eaf2cldf_options_reach_the_converter(files):
    out = files / "out"
    assert eaf2cldf.main([str(files / "text.eaf"), "--out", str(out), "--languages", "es", "--latex", "lines", "--standalone", "--title", "Fish & chips"]) == 0
    assert "TRANSLATION NOT RETRIEVED" in (out / "text.csv").read_text(encoding="utf-8")  # the translations are English
    tex = (out / "text.tex").read_text(encoding="utf-8")
    assert "\\verntrans{" in tex and "\\title{Fish \\& chips}" in tex and "\\documentclass" in tex


def test_a_file_that_cannot_be_read_is_reported_and_the_others_are_converted(files, capsys):
    out = files / "out"
    assert eaf2cldf.main([str(files / "broken.eaf"), str(files / "text.eaf"), "--out", str(out), "--languages", "any"]) == 1
    assert (out / "text.csv").exists() and not (out / "broken.csv").exists()
    assert "broken.eaf:" in capsys.readouterr().err


def test_a_file_without_a_glossed_sentence_writes_nothing_and_is_not_an_error(files, capsys):
    out = files / "out"
    assert eaf2cldf.main([str(files / "bare.eaf"), "--out", str(out), "--languages", "any"]) == 0
    assert not (out / "bare.csv").exists() and "no glossed sentences found" in capsys.readouterr().err


def test_the_option_additional_takes_a_portuguese_translation_that_the_default_en_does_not(tmp_path):
    from test_elan import TRANSLATIONS, translated

    path = tmp_path / "pt.eaf"
    path.write_text(eaf(*translated("pt")), encoding="utf-8")
    assert eaf2cldf.main([str(path), "--out", str(tmp_path / "en")]) == 0
    assert "TRANSLATION NOT RETRIEVED" in (tmp_path / "en" / "pt.csv").read_text(encoding="utf-8")
    assert eaf2cldf.main([str(path), "--out", str(tmp_path / "additional"), "--languages", "additional"]) == 0
    assert TRANSLATIONS["pt"][0] in (tmp_path / "additional" / "pt.csv").read_text(encoding="utf-8")


def test_unglossed_sentences_are_written_with_the_switch(files):
    out = files / "out"
    assert eaf2cldf.main([str(files / "bare.eaf"), "--out", str(out), "--languages", "any", "--unglossed"]) == 0
    rows = list(csv.reader(io.StringIO((out / "bare.csv").read_text(encoding="utf-8"))))
    assert [row[:5] for row in rows[1:]] == [
        ["a1", "ba-ka tu lo", "", "", "The children go to the river"],
        ["a10", "mi sa", "", "", "I ate the fish yesterday evening"],
    ]


def test_flex2cldf_writes_the_csv_and_the_latex(files, capsys):
    out = files / "out"
    assert flex2cldf.main([str(files / "texts.flextext"), "--out", str(out), "--object-language", "nv", "--gloss-language", "en"]) == 0
    assert (out / "texts.csv").read_text(encoding="utf-8").splitlines()[1].startswith('"po2-1","kaikuxi","kaikuxi","jaguar","The jaguar."')
    assert "\\ea\\label{ex:po2-1}" in (out / "texts.tex").read_text(encoding="utf-8")
    assert flex2cldf.main([str(files / "broken.eaf"), "--out", str(out)]) == 1


def test_an_unknown_latex_type_is_refused(files):
    with pytest.raises(SystemExit):
        eaf2cldf.main([str(files / "text.eaf"), "--latex", "slides"])
