"""langsci.elan: the glossed sentences of an ELAN file, as CSV and as gb4e LaTeX."""

import csv
import io

import pytest

from langsci.elan import ADDITIONAL_LANGUAGES, ElanError, ElanFile, languages_from_text
from langsci.elan.tiertypes import KINDS, tier_types
from langsci.igt import Example, to_csv, to_tex

HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<ANNOTATION_DOCUMENT AUTHOR="" DATE="2020-01-01T00:00:00+00:00" FORMAT="3.0" VERSION="3.0">
    <HEADER MEDIA_FILE="" TIME_UNITS="milliseconds"/>
    <TIME_ORDER>
        <TIME_SLOT TIME_SLOT_ID="ts1" TIME_VALUE="0"/>
        <TIME_SLOT TIME_SLOT_ID="ts2" TIME_VALUE="1000"/>
        <TIME_SLOT TIME_SLOT_ID="ts3" TIME_VALUE="1000"/>
        <TIME_SLOT TIME_SLOT_ID="ts4" TIME_VALUE="2500"/>
    </TIME_ORDER>
"""


def aligned(id_, start, end, text):
    return f"""<ANNOTATION><ALIGNABLE_ANNOTATION ANNOTATION_ID="{id_}" TIME_SLOT_REF1="{start}" TIME_SLOT_REF2="{end}">
<ANNOTATION_VALUE>{text}</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION>"""


def ref(id_, parent, text, previous=None):
    before = f' PREVIOUS_ANNOTATION="{previous}"' if previous else ""
    return f"""<ANNOTATION><REF_ANNOTATION ANNOTATION_ID="{id_}" ANNOTATION_REF="{parent}"{before}>
<ANNOTATION_VALUE>{text}</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION>"""


def tier(id_, linguistic_type, annotations, parent=None):
    parent_ref = f' PARENT_REF="{parent}"' if parent else ""
    return f'<TIER LINGUISTIC_TYPE_REF="{linguistic_type}"{parent_ref} TIER_ID="{id_}">{"".join(annotations)}</TIER>'


TYPES = """
    <LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="tx" TIME_ALIGNABLE="true" GRAPHIC_REFERENCES="false"/>
    <LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="wd" CONSTRAINTS="Symbolic_Subdivision" TIME_ALIGNABLE="false" GRAPHIC_REFERENCES="false"/>
    <LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="gloss" CONSTRAINTS="Symbolic_Association" TIME_ALIGNABLE="false" GRAPHIC_REFERENCES="false"/>
    <LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="free translation" CONSTRAINTS="Symbolic_Association" TIME_ALIGNABLE="false" GRAPHIC_REFERENCES="false"/>
    <LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="cm" CONSTRAINTS="Symbolic_Association" TIME_ALIGNABLE="false" GRAPHIC_REFERENCES="false"/>
"""


def eaf(*tiers, types=TYPES):
    return HEAD + "\n".join(tiers) + types + "</ANNOTATION_DOCUMENT>"


def standard_tiers():
    """Two sentences of an invented language: transcription, words, glosses (one split gloss), translation, comment."""
    return [
        tier("tx", "tx", [aligned("a1", "ts1", "ts2", "ba-ka tu lo"), aligned("a10", "ts3", "ts4", "mi sa")]),
        tier("words", "wd", [ref("a2", "a1", "ba-ka"), ref("a3", "a1", "tu"), ref("a4", "a1", "lo"),
                             ref("a11", "a10", "mi"), ref("a12", "a10", "sa")], parent="tx"),
        tier("gl", "gloss", [ref("a5", "a2", "child-PL"), ref("a6", "a3", "go"), ref("a7", "a4", "river"),
                             ref("a13", "a11", "1SG"), ref("a14", "a12", "eat"), ref("a15", "a12", "-PST", previous="a14")],
             parent="words"),
        tier("ft", "free translation", [ref("a8", "a1", "The children go to the river"),
                                        ref("a16", "a10", "I ate the fish yesterday evening")], parent="tx"),
        tier("note", "cm", [ref("a9", "a1", "elicited")], parent="tx"),
    ]


@pytest.fixture
def write(tmp_path):
    def write_file(text, name="text.eaf"):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return path

    return write_file


def read_examples(path, **options):
    eaf_file = ElanFile(path)
    eaf_file.populate(**options)
    return eaf_file.examples()


FIRST = Example("a1", "ba-ka tu lo", "ba-ka\ttu\tlo", "child-PL\tgo\triver", "The children go to the river", "elicited", "MORPHEME_ALIGNED")
SECOND = Example("a10", "mi sa", "mi\tsa", "1SG\teat-PST", "I ate the fish yesterday evening", "", "WORD_ALIGNED")


def test_a_glossed_text_gives_one_row_per_sentence(write):
    # translations are found by language, so the test depends on langdetect's seeded answer for these English sentences
    assert read_examples(write(eaf(*standard_tiers()))) == [FIRST, SECOND]



def test_the_language_of_the_translation_is_a_parameter(write):
    rows = read_examples(write(eaf(*standard_tiers())), major_languages=("es",))
    assert [row.translation for row in rows] == ["TRANSLATION NOT RETRIEVED"] * 2
    assert [row.primary_text for row in rows] == ["ba-ka tu lo", "mi sa"]


TRANSLATIONS = {
    "pt": ["As crianças vão até o rio todas as manhãs antes de ir para a escola.", "Eu comi o peixe grande ontem à noite no lago com minha família."],
    "ru": ["Дети ходят к реке каждое утро перед школой.", "Я съел большую рыбу вчера вечером на озере с моей семьёй."],
    "zh": ["孩子们每天早上上学前都去河边。", "我昨天晚上在湖边和家人一起吃了一条大鱼。"],
    "ar": ["يذهب الأطفال إلى النهر كل صباح قبل المدرسة.", "أكلت السمكة الكبيرة أمس في المساء عند البحيرة مع عائلتي."],
    "id": ["Anak-anak pergi ke sungai setiap pagi sebelum sekolah.", "Saya makan ikan besar kemarin malam di danau bersama keluarga saya."],
    "es": ["Los niños van al río cada mañana antes de la escuela.", "Comí el pescado grande ayer por la noche en el lago con mi familia."],
}


def translated(language):
    tiers = [t for t in standard_tiers() if 'TIER_ID="ft"' not in t]
    first, second = TRANSLATIONS[language]
    return [*tiers, tier("ft", "free translation", [ref("a8", "a1", first), ref("a16", "a10", second)], parent="tx")]


@pytest.mark.parametrize("language", ["pt", "ru", "zh", "ar", "id"])
def test_the_option_additional_accepts_these_languages_as_translations_and_en_does_not(write, language):
    path = write(eaf(*translated(language)))
    assert [r.translation for r in read_examples(path)] == ["TRANSLATION NOT RETRIEVED"] * 2  # the default is English
    additional = read_examples(path, major_languages=ADDITIONAL_LANGUAGES)
    assert [r.translation for r in additional] == TRANSLATIONS[language]


def test_spanish_is_not_one_of_the_additional_languages(write):
    path = write(eaf(*translated("es")))
    assert [r.translation for r in read_examples(path, major_languages=ADDITIONAL_LANGUAGES)] == ["TRANSLATION NOT RETRIEVED"] * 2
    assert [r.translation for r in read_examples(path, major_languages=("es",))] == TRANSLATIONS["es"]


def test_words_are_counted_between_spaces_and_by_character_pairs_in_scripts_without_spaces():
    from langsci.elan.tiers import word_count

    assert word_count("the children go") == 3 and word_count("NOUN") == 1 and word_count("") == 0
    assert word_count("孩子们每天早上上学前都去河边。") == 7  # 14 ideographs, the full stop is no ideograph
    assert word_count("子") == 1 and word_count("ผมไปตลาด") == 4 and word_count("ผมไปตลาด market") == 5


def test_languages_from_text():
    assert languages_from_text("") == ("en",) and languages_from_text("en") == ("en",)
    assert languages_from_text("en, es;pt") == ("en", "es", "pt")
    assert languages_from_text("any") is None
    assert languages_from_text("Additional") == ADDITIONAL_LANGUAGES == ("en", "pt", "ru", "id", "zh-cn", "zh-tw", "ar")


def test_mgl_is_a_gloss_type(write):
    # in the files that came from a Toolbox-like project the morpheme gloss tier is called mgl
    renamed = eaf(*standard_tiers()).replace('"gloss"', '"mgl"')
    assert read_examples(write(renamed), major_languages=None) == [FIRST, SECOND]


def test_the_sentence_tier_is_the_tier_the_translation_tier_hangs_under(write):
    # the tier of the sentences has a type that is no transcription type; a transcription tier of the words is below it
    sentences = tier("utt", "utterance-mystery", [aligned("a1", "ts1", "ts2", "ba-ka tu lo"), aligned("a10", "ts3", "ts4", "mi sa")])
    words = tier("tx", "tx", [ref("t1", "a1", "ba-ka"), ref("t2", "a1", "tu"), ref("t3", "a1", "lo"), ref("t4", "a10", "mi"), ref("t5", "a10", "sa")], parent="utt")
    translation = tier("ft", "free translation", [ref("a8", "a1", "The children go to the river"), ref("a16", "a10", "I ate the fish yesterday evening")], parent="utt")
    reader = ElanFile(write(eaf(sentences, words, translation)))
    reader.populate(major_languages=None)
    rows = reader.examples(include_unglossed=True)
    assert reader.tiers_used["sentence"] == ["utt"]
    assert [(r.id, r.primary_text, r.translation) for r in rows] == [
        ("a1", "ba-ka tu lo", "The children go to the river"),
        ("a10", "mi sa", "I ate the fish yesterday evening"),
    ]


def test_if_the_parent_of_the_translation_tier_holds_only_numbers_a_transcription_tier_is_the_sentence_tier(write):
    numbers = tier("ref", "ref", [aligned("n1", "ts1", "ts2", "001"), aligned("n2", "ts3", "ts4", "002")])
    text = tier("tx", "tx", [ref("a1", "n1", "ba-ka tu lo"), ref("a10", "n2", "mi sa")], parent="ref")
    translation = tier("ft", "free translation", [ref("a8", "n1", "The children go to the river"), ref("a16", "n2", "I ate the fish yesterday evening")], parent="ref")
    reader = ElanFile(write(eaf(numbers, text, translation)))
    reader.populate(major_languages=None)
    reader.examples(include_unglossed=True)
    assert reader.tiers_used["sentence"] == ["tx"]


def test_without_language_detection_the_linguistic_type_alone_decides(write, monkeypatch):
    # for text in which no language can be detected (the files that are shared without their words)
    def refuse(*_):
        raise AssertionError("the language was detected")

    monkeypatch.setattr("langsci.elan.tiers.is_major_language", refuse)
    assert read_examples(write(eaf(*standard_tiers())), major_languages=None) == [FIRST, SECOND]


def flat_tiers():
    return [t for t in standard_tiers() if 'TIER_ID="tx"' in t or 'TIER_ID="ft"' in t or 'TIER_ID="note"' in t]


def test_sentences_without_glosses_are_left_out_unless_asked_for(write):
    path = write(eaf(*flat_tiers()))
    assert read_examples(path, major_languages=None) == []
    reader = ElanFile(path)
    reader.populate(major_languages=None)
    rows = reader.examples(include_unglossed=True)
    assert rows == [
        Example("a1", "ba-ka tu lo", "", "", "The children go to the river", "elicited", ""),
        Example("a10", "mi sa", "", "", "I ate the fish yesterday evening", "", ""),
    ]
    assert reader.tiers_used["sentence"] == ["tx"] and reader.tiers_used["gloss"] == []


def test_glossed_and_unglossed_sentences_keep_the_order_of_the_text(write):
    # a second and a third sentence; only the first and the third have words and glosses
    tiers = [
        tier("tx", "tx", [aligned("a1", "ts1", "ts2", "ba-ka tu"), aligned("a10", "ts2", "ts3", "no words here"), aligned("a20", "ts3", "ts4", "mi sa")]),
        tier("words", "wd", [ref("w1", "a1", "ba-ka"), ref("w2", "a1", "tu"), ref("w3", "a20", "mi"), ref("w4", "a20", "sa")], parent="tx"),
        tier("gl", "gloss", [ref("g1", "w1", "child-PL"), ref("g2", "w2", "go"), ref("g3", "w3", "1SG"), ref("g4", "w4", "eat")], parent="words"),
    ]
    path = write(eaf(*tiers))
    assert [row.id for row in read_examples(path, major_languages=None)] == ["a1", "a20"]
    reader = ElanFile(path)
    reader.populate(major_languages=None)
    rows = reader.examples(include_unglossed=True)
    assert [(row.id, row.gloss) for row in rows] == [("a1", "child-PL\tgo"), ("a10", ""), ("a20", "1SG\teat")]
    assert rows[1].primary_text == "no words here" and rows[1].lgr_conformance == ""


def test_a_tier_that_looks_like_sentences_is_preferred_to_one_that_looks_like_words(write):
    # the word tier is at the root (a time subdivision of an ID tier is the usual case), the sentences one level down
    words = tier("tx", "tx", [aligned("w1", "ts1", "ts2", "ba-ka"), aligned("w2", "ts2", "ts3", "tu"), aligned("w3", "ts3", "ts4", "lo")])
    sentences = tier("text", "text", [ref("s1", "w1", "ba-ka tu lo")], parent="tx")
    reader = ElanFile(write(eaf(words, sentences)))
    reader.populate(major_languages=None)
    rows = reader.examples(include_unglossed=True)
    assert reader.tiers_used["sentence"] == ["text"] and [row.primary_text for row in rows] == ["ba-ka tu lo"]


def test_the_sentence_tier_is_the_transcription_tier_closest_to_the_root_and_empty_sentences_are_skipped(write):
    words = tier("tx2", "tx", [ref("t1", "a1", "ba-ka"), ref("t2", "a1", "tu")], parent="tx")  # a transcription of the words, one level down
    sentences = tier("tx", "tx", [aligned("a1", "ts1", "ts2", "ba-ka tu"), aligned("a10", "ts2", "ts3", "  ")])
    reader = ElanFile(write(eaf(sentences, words)))
    reader.populate(major_languages=None)
    rows = reader.examples(include_unglossed=True)
    assert reader.tiers_used["sentence"] == ["tx"]
    assert [row.id for row in rows] == ["a1"]  # the blank sentence a10 gives no row


def test_a_gap_in_the_annotation_is_not_a_word_but_an_empty_word_with_a_gloss_is(write):
    # eldpy issue 22: "mi EMPTY casa" / "my EMPTY house" must give (mi, my) (casa, house), not an empty pair in between
    def sentence(gap_gloss):
        return [
            tier("tx", "tx", [aligned("a1", "ts1", "ts2", "mi casa")]),
            tier("words", "wd", [ref("w1", "a1", "mi"), ref("w2", "a1", ""), ref("w3", "a1", "casa")], parent="tx"),
            tier("gl", "gloss", [ref("g1", "w1", "my"), ref("g2", "w2", gap_gloss), ref("g3", "w3", "house")], parent="words"),
        ]

    gap = read_examples(write(eaf(*sentence("")), name="gap.eaf"), major_languages=None)[0]
    assert (gap.analyzed_word, gap.gloss) == ("mi\tcasa", "my\thouse")
    kept = read_examples(write(eaf(*sentence("PL")), name="kept.eaf"), major_languages=None)[0]
    assert (kept.analyzed_word, kept.gloss) == ("mi\t\tcasa", "my\tPL\thouse")  # a gloss without a word is information


def test_with_several_translation_tiers_the_one_with_most_text_is_used(write):
    longer = tier(
        "ft2",
        "free translation",
        [ref("b1", "a1", "The children go down to the river every single morning before school"),
         ref("b2", "a10", "I ate the big fish yesterday evening at the lake with my family")],
        parent="tx",
    )
    reader = ElanFile(write(eaf(*standard_tiers(), longer)))
    reader.populate(major_languages=None)
    rows = reader.examples()
    assert reader.tiers_used["translation"] == ["ft2"]
    assert rows[0].translation.startswith("The children go down to the river")


def test_the_tiers_the_rows_come_from_are_reported(write):
    path = write(eaf(*standard_tiers()))
    reader = ElanFile(path)
    reader.populate(major_languages=None)
    reader.examples()
    assert reader.tiers_used == {"transcription": ["tx"], "translation": ["ft"], "gloss": ["gl"], "comment": ["note"]}
    assert reader.tier_overview()[0] == ("tx", "tx")
    without = ElanFile(write(eaf(*[t for t in standard_tiers() if 'TIER_ID="gl"' not in t]), name="no_gloss.eaf"))
    without.populate(major_languages=None)
    without.examples()
    assert without.tiers_used["gloss"] == [] and without.tiers_used["translation"] == ["ft"]


def test_csv_has_the_columns_of_the_cldf_examples_table(write):
    rows = list(csv.reader(io.StringIO(to_csv(read_examples(write(eaf(*standard_tiers())))))))
    assert rows[0] == ["ID", "Primary_Text", "Analyzed_Word", "Gloss", "Translated_Text", "Comment", "LGRConformance"]
    assert rows[1] == list(FIRST)
    assert len(rows) == 3


def test_no_gloss_tier_no_examples(write):
    tiers = [t for t in standard_tiers() if 'TIER_ID="gl"' not in t]
    assert read_examples(write(eaf(*tiers))) == []


def test_without_a_name_the_gloss_tier_with_most_variety_is_taken_and_a_name_chooses(write):
    repeated = tier("pos", "gloss", [ref(f"p{i}", w, "N") for i, w in enumerate(["a2", "a3", "a4", "a11", "a12"])], parent="words")
    path = write(eaf(*standard_tiers(), repeated))
    assert read_examples(path)[0].gloss == "child-PL\tgo\triver"
    chosen = ElanFile(path)
    chosen.populate()
    assert chosen.examples(gloss_tier="pos")[0].gloss == "N\tN\tN"


def test_translation_tiers_of_one_word_per_annotation_are_not_translations(write):
    # the original code failed with a NameError here
    tags = tier("ft", "free translation", [ref("a8", "a1", "NOUN"), ref("a16", "a10", "VERB")], parent="tx")
    tiers = [t for t in standard_tiers() if 'TIER_ID="ft"' not in t] + [tags]
    assert [row.translation for row in read_examples(write(eaf(*tiers)))] == ["TRANSLATION NOT RETRIEVED"] * 2


def test_a_tier_of_running_numbers_is_not_a_transcription(write):
    numbers = tier("tx", "tx", [aligned("a1", "ts1", "ts2", "file001"), aligned("a10", "ts3", "ts4", "file002")])
    tiers = [numbers] + [t for t in standard_tiers() if 'TIER_ID="tx"' not in t]
    assert [row.primary_text for row in read_examples(write(eaf(*tiers)))] == ["PRIMARY TEXT NOT RETRIEVED"] * 2


def test_the_types_of_the_tiers_can_be_given(write):
    path = write(eaf(*standard_tiers()).replace('"gloss"', '"mystery"'))
    assert read_examples(path) == []  # "mystery" is not a known type of gloss tier
    assert read_examples(path, gloss_types=("mystery",)) == [FIRST, SECOND]


def test_the_same_file_always_gives_the_same_rows(write):
    path = write(eaf(*standard_tiers()))
    assert read_examples(path) == read_examples(path)


@pytest.mark.parametrize("text", ["", "<ANNOTATION_DOCUMENT><TIER>", "<html><body/></html>"])
def test_a_file_that_is_not_an_elan_document_is_refused(write, text):
    with pytest.raises(ElanError):
        ElanFile(write(text))


def test_a_missing_file_is_an_elan_error(tmp_path):
    with pytest.raises(ElanError):
        ElanFile(tmp_path / "missing.eaf")


def test_an_annotation_without_its_id_is_refused(write):
    broken = eaf(*standard_tiers()).replace(' ANNOTATION_ID="a2"', "")
    with pytest.raises(ElanError, match="ANNOTATION_ID"):
        ElanFile(write(broken))


def test_a_tier_without_an_id_is_refused(write):
    broken = eaf(*standard_tiers()).replace(' TIER_ID="note"', "")
    eaf_file = ElanFile(write(broken))
    with pytest.raises(ElanError, match="TIER_ID"):
        eaf_file.populate()


def test_entities_of_the_document_are_not_expanded(write):
    # lxml's default parser expands `&x;` (and, for external entities, reads files and fetches URLs): uploads must not
    document = (
        '<?xml version="1.0"?><!DOCTYPE ANNOTATION_DOCUMENT [<!ENTITY x "SECRETTEXT">]>'
        + eaf(*standard_tiers()).split("?>", 1)[1].replace("ba-ka tu lo", "&x;")
    )
    rows = read_examples(write(document))
    assert "SECRETTEXT" not in repr(rows)
    assert rows[0].primary_text == ""


def test_a_loop_of_references_does_not_hang_and_leaves_the_annotations_out(write):
    looping = [
        tier("tx", "tx", [aligned("a1", "ts1", "ts2", "ba-ka tu lo")]),
        tier("gl", "gloss", [ref("g1", "g2", "x"), ref("g2", "g1", "y")]),
    ]
    assert read_examples(write(eaf(*looping))) == []


def test_every_kind_of_tier_has_known_types_without_repetition():
    for kind in KINDS:
        names = tier_types(kind)
        assert names and len(names) == len(set(names))
    assert "gloss" in tier_types("gloss") and "free translation" in tier_types("translation")


# --- LaTeX -------------------------------------------------------------------------------------------------------

def test_gb4e_example_with_small_capitals_and_a_footnote():
    tex = to_tex([FIRST], standalone=False)
    assert tex == (
        "\\ea\\label{ex:a1}\n"
        "ba-ka tu lo\\\\\n"
        "\\gll ba-ka\ttu\tlo\\\\\n"
        "     child-\\textsc{pl}\tgo\triver\\\\\n"
        "\\glt `The children go to the river'\\footnote{elicited}\n"
        "\\z\n\n"
    )


def test_a_sentence_without_a_gloss_has_no_gll_line_and_is_its_own_vernacular_when_side_by_side():
    row = Example("a10", 'mi "sa"', "", "", "I ate", "", "")
    # \gll with empty lines would not compile: the sentence stands as plain text with its translation, whatever orthographic_line says
    assert to_tex([row], standalone=False, orthographic_line=False) == "\\ea\\label{ex:a10}\nmi ``sa''\\\\\n\\glt `I ate'\n\\z\n\n"
    assert to_tex([row], output_type="lines", standalone=False) == "\\verntrans{mi ``sa''}{I ate}\n"


def test_a_standalone_document_has_preamble_and_end():
    tex = to_tex([SECOND], title="Fish", standalone=True)
    assert tex.startswith("\\documentclass") and "\\title{Fish}" in tex and tex.endswith("\\end{document}")
    assert "\\usepackage{langsci-gb4e}" in tex


def test_special_characters_are_escaped_once_and_quotes_become_latex_quotes():
    example = Example("a1", 'say "hi" & go_home 50% {x}', "a_b\tc d", "x y\tz", '"yes" $5 ^ ~ \\', "", "WORD_ALIGNED")
    assert to_tex([example], standalone=False) == (
        "\\ea\\label{ex:a1}\n"
        "say ``hi'' \\& go\\_home 50\\% \\{x\\}\\\\\n"
        "\\gll a\\_b\t{c d}\\\\\n"  # a word with a space is braced after it was escaped
        "     x\\_y\tz\\\\\n"
        "\\glt ```yes'' \\$5 \\^{} {\\textasciitilde} {\\textbackslash}'\n"
        "\\z\n\n"
    )


def test_the_line_with_the_primary_text_can_be_left_out():
    assert to_tex([FIRST], standalone=False, orthographic_line=False).startswith("\\ea\\label{ex:a1}\n%\\\\\n")


def test_lines_and_translations_only():
    assert to_tex([FIRST, SECOND], output_type="lines", standalone=False) == (
        "\\verntrans{ba-ka\ttu\tlo}{The children go to the river}\n"
        "\\verntrans{mi\tsa}{I ate the fish yesterday evening}\n"
    )
    assert to_tex([FIRST, SECOND], output_type="translation", standalone=False) == (
        "The children go to the river\nI ate the fish yesterday evening"
    )


@pytest.mark.parametrize("output_type", ["columns", "pages"])
def test_long_texts_are_split_without_repeating_a_sentence(output_type):
    rows = [Example(f"a{i}", "", f"word{i:03d} " * 40, "", f"translation {i:03d} " * 20, "", "WORD_ALIGNED") for i in range(30)]
    tex = to_tex(rows, output_type=output_type, standalone=False)
    for i in range(30):
        assert tex.count(f"word{i:03d}") == 40, i  # once per sentence (the old code repeated the sentence that overflowed)
        assert tex.count(f"translation {i:03d}") == 20
    assert tex.count("\\newpage" if output_type == "pages" else "\\begin{tabular}") > 1


def test_an_unknown_output_type_is_refused():
    with pytest.raises(ValueError, match="output_type"):
        to_tex([FIRST], output_type="slides")

