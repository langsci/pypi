"""langsci.flex: glossed phrases from FLEx text exports, as the rows that langsci.elan also gives."""

import pytest
from lxml import etree

from langsci.flex import FlexError, analyze_word, read_examples, surface_text
from langsci.igt import Example, to_csv, to_tex


def item(kind, lang, text):
    return f'<item type="{kind}" lang="{lang}">{text}</item>'


def morph(kind, txt, gls=None, lang="nv", gloss_lang="en"):
    kind_attribute = f' type="{kind}"' if kind else ""
    gloss = item("gls", gloss_lang, gls) if gls is not None else ""
    return f"<morph{kind_attribute}>{item('txt', lang, txt)}{item('cf', lang, txt)}{gloss}</morph>"


def word(*morphs, txt=None, gls=None):
    text = item("txt", "nv", txt) if txt else ""
    gloss = item("gls", "en", gls) if gls else ""
    inner = f"<morphemes>{''.join(morphs)}</morphemes>" if morphs else ""
    return f"<word>{text}{gloss}{inner}</word>"


def punct(mark):
    return f'<word>{item("punct", "nv", mark)}</word>'


def phrase(words, translation=None, segnum=None, notes=(), segnum_lang="en"):
    items = ""
    if segnum is not None:
        items += item("segnum", segnum_lang, segnum)
    if translation is not None:
        items += item("gls", "en", translation)
    items += "".join(item("note", "en", note) for note in notes)
    return f"<phrase>{items}<words>{''.join(words)}</words></phrase>"


def text(*phrases, title="Jaguar", abbreviation=None):
    abbr = item("title-abbreviation", "en", abbreviation) if abbreviation else ""
    body = "".join(phrases)
    return f'<interlinear-text>{item("title", "en", title)}{abbr}<paragraphs><paragraph><phrases>{body}</phrases></paragraph></paragraphs></interlinear-text>'


def flextext(*texts):
    return f'<?xml version="1.0" encoding="utf-8"?><document version="2">{"".join(texts)}</document>'


@pytest.fixture
def write(tmp_path):
    def write_file(content, name="texts.flextext"):
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        return path

    return write_file


def parsed_word(*morphs, **options):
    return etree.fromstring(word(*morphs, **options))


def test_morphs_are_joined_with_the_marks_of_their_type():
    assert analyze_word(parsed_word(morph("prefix", "sha-", "1SG.POSS"), morph("stem", "yiłkaah", "walk"), morph("suffix", "-ii", "NMLZ"))) == (
        "sha-yiłkaah-ii",
        "1SG.POSS-walk-NMLZ",
    )
    # FLEx writes the citation form of an affix with its hyphen, the gloss without: the gloss gets it
    assert analyze_word(parsed_word(morph("stem", "wo", "shoot"), morph("suffix", "se", "SUP"))) == ("wo-se", "shoot-SUP")
    assert analyze_word(parsed_word(morph("stem", "mety", "loincloth"), morph("enclitic", "=me", "ESS"))) == ("mety=me", "loincloth=ESS")
    assert analyze_word(parsed_word(morph("proclitic", "ro", "EMP"), morph("stem", "hxo", "INTS"))) == ("ro=hxo", "EMP=INTS")
    assert analyze_word(parsed_word(morph("stem", "a", "x"), morph("infix", "ka", "INF"), morph("stem", "b", "y"))) == ("a-ka-b", "x-INF-y")


def test_a_morph_without_type_takes_its_marks_from_its_text_and_an_unglossed_morph_is_starred():
    result = analyze_word(parsed_word(morph("prefix", "u-", "1"), morph(None, "muku", "son"), morph(None, "-ru")))
    assert result == ("u-muku-ru", "1-son-***")  # the hyphens of form and gloss stay balanced


def test_a_word_without_morphemes_has_its_own_text_and_gloss():
    assert analyze_word(parsed_word(txt="kaikuxi", gls="jaguar")) == ("kaikuxi", "jaguar")
    assert analyze_word(parsed_word(txt="kaikuxi")) == ("kaikuxi", "***")


def test_running_text_attaches_punctuation_to_the_word_before_and_opening_marks_to_the_word_after():
    assert surface_text(["He", "said", ",", "“", "go", "!", "”", "and", "left", "."]) == "He said, “go!” and left."
    assert surface_text(["(", "yes", ")"]) == "(yes)"
    assert surface_text([]) == ""


def test_phrases_become_rows_with_ids_from_the_title_and_the_phrase_number(write):
    path = write(flextext(
        text(
            phrase([word(morph("stem", "kaikuxi", "jaguar"), txt="kaikuxi"), word(morph("stem", "a", "ERG"), morph("suffix", "-se", "SUP"), txt="a-se"), punct(".")],
                   translation="The jaguar.", segnum="1.1", notes=["elicited"]),
            phrase([word(morph("stem", "mame", "then"), txt="mame")], segnum="1.2"),
            title="The jaguar", abbreviation="po2",
        )
    ))
    assert read_examples(path) == [
        Example("po2-1.1", "kaikuxi a-se.", "kaikuxi\ta-se", "jaguar\tERG-SUP", "The jaguar.", "elicited", "MORPHEME_ALIGNED"),
        Example("po2-1.2", "mame", "mame", "then", "", "", "MORPHEME_ALIGNED"),
    ]


def test_without_an_abbreviation_the_title_makes_the_id_and_without_a_phrase_number_the_phrases_are_counted(write):
    # cldflex failed here: a phrase number in another language, or none at all (its issues 2 and 4)
    path = write(flextext(
        text(phrase([word(morph("stem", "a", "x"), txt="a")], segnum="3.1", segnum_lang="fr"), phrase([word(morph("stem", "b", "y"), txt="b")]), title="Un conte, très long")
    ))
    assert [row.id for row in read_examples(path)] == ["Un-conte-très-long-3.1", "Un-conte-très-long-2"]


def test_equal_ids_are_made_unique_and_every_text_has_its_own_prefix(write):
    first = phrase([word(morph("stem", "a", "x"), txt="a")], segnum="1")
    path = write(flextext(text(first, first, title="A"), text(first, title="B")))
    assert [row.id for row in read_examples(path)] == ["A-1", "A-1-2", "B-1"]


def test_the_languages_are_found_in_the_file_and_can_be_given(write):
    # `nv` is the language of the words, `en` that of the glosses; an item in the other language is not taken for the text
    mixed = word(
        '<morph type="stem"><item type="txt" lang="en">wrong</item><item type="txt" lang="nv">kaikuxi</item>'
        '<item type="gls" lang="fr">chat</item><item type="gls" lang="en">jaguar</item></morph>',
        txt="kaikuxi",
    )
    path = write(flextext(text(phrase([mixed, word(morph("stem", "xa", "NEG"), txt="xa")], translation="Jaguar."))))
    assert read_examples(path)[0].analyzed_word == "kaikuxi\txa"
    assert read_examples(path, object_language="nv", gloss_language="en")[0].gloss == "jaguar\tNEG"


def test_the_translation_may_be_in_another_language_than_the_glosses(write):
    path = write(flextext(text(phrase([word(morph("stem", "a", "x"), txt="a")], translation=None).replace("</phrase>", item("gls", "de", "Hallo") + "</phrase>"))))
    assert read_examples(path)[0].translation == "Hallo"


def test_old_exports_without_phrase_elements_are_read_by_paragraph(write):
    paragraph = f'<interlinear-text>{item("title", "en", "T")}<paragraphs><paragraph><words>{word(morph("stem", "a", "x"))}</words></paragraph></paragraphs></interlinear-text>'
    assert [row.gloss for row in read_examples(write(flextext(paragraph)))] == ["x"]


def test_punctuation_and_empty_phrases_make_no_words_of_the_analysis(write):
    path = write(flextext(text(phrase([word(morph("stem", "a", "x"), txt="a"), punct("?")]), phrase([]), phrase([punct(".")]))))
    rows = read_examples(path)
    assert [(row.primary_text, row.analyzed_word) for row in rows] == [("a?", "a"), (".", "")]
    assert len(rows) == 2  # an empty phrase makes no row; one that has only punctuation keeps its text


def test_clitics_are_attached_with_an_equal_sign_not_doubled(write):
    # cldflex issue 1: `ause=da=da` / `old woman=NOM=NOM`
    path = write(flextext(text(phrase([word(morph("stem", "ause", "old woman"), morph("enclitic", "=da", "=NOM"), txt="ause=da")]))))
    row = read_examples(path)[0]
    assert (row.analyzed_word, row.gloss, row.lgr_conformance) == ("ause=da", "old woman=NOM", "MORPHEME_ALIGNED")


def test_alignment_is_reported(write):
    path = write(flextext(text(phrase([word(txt="kaikuxi", gls="the jaguar"), word(morph("stem", "a-b", "x"))]))))
    assert read_examples(path)[0].lgr_conformance == "WORD_ALIGNED"


def test_the_rows_go_to_csv_and_latex(write):
    path = write(flextext(text(phrase([word(morph("stem", "kaikuxi", "jaguar"), txt="kaikuxi"), word(morph("suffix", "-se", "SUP"), txt="-se")], translation="Jaguar."), abbreviation="po2")))
    rows = read_examples(path)
    assert to_csv(rows).splitlines()[1] == '"po2-1","kaikuxi -se","kaikuxi\t-se","jaguar\t-SUP","Jaguar.","","MORPHEME_ALIGNED"'
    assert "\\gll kaikuxi\t-se\\\\" in to_tex(rows, standalone=False)


@pytest.mark.parametrize("content", ["", "<document><interlinear-text>", "<html><body/></html>"])
def test_a_file_that_is_not_a_flex_export_is_refused(write, content):
    with pytest.raises(FlexError):
        read_examples(write(content))


def test_entities_of_the_document_are_not_expanded(write):
    content = (
        '<?xml version="1.0"?><!DOCTYPE document [<!ENTITY x "SECRETTEXT">]>'
        + flextext(text(phrase([word(morph("stem", "&x;", "gloss"))]))).split("?>", 1)[1]
    )
    rows = read_examples(write(content))
    assert "SECRETTEXT" not in repr(rows)
