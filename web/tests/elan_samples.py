"""Small synthetic ELAN files for the tests of /eaf2cldf (the same builder as tests/test_elan.py of the package)."""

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
