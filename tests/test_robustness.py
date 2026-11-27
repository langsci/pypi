"""Wild files: whatever the content, the readers raise only their own errors, finish quickly, and what they return can be written.

The inputs are real-looking files, mutated the way wild files differ from clean ones: truncated, damaged bytes, attributes missing, references
pointing nowhere or into loops, duplicated and misplaced elements, odd texts. The mutations are random but seeded: a failure can be repeated.
"""

import copy
import random

import pytest
from lxml import etree
from test_elan import eaf, standard_tiers
from test_flex import flextext, morph, phrase, text, word

from langsci.elan import ElanError, ElanFile
from langsci.flex import FlexError, read_examples
from langsci.igt import OUTPUT_TYPES, to_csv, to_tex

ODD_TEXTS = [None, "", " ", "\t\t", "a" * 5000, "-", "=", "***", "ba-ka=tu", "\u0301\u0301", "&", '"', "{}%_#"]


def flex_document() -> str:
    words = [word(morph("prefix", "sha-", "1.SG.POSS"), morph("stem", "yiłkaah", "walk"), morph("enclitic", "=da", "NOM"), txt="sha-yiłkaah=da"), word(txt="x", gls="y")]
    return flextext(text(phrase(words, translation="He walks.", segnum="1.1", notes=["n"]), phrase(words), abbreviation="t1"))


def mutate(root, rng: random.Random) -> None:
    elements = [e for e in root.iter() if isinstance(e.tag, str)]
    element = rng.choice(elements)
    kind = rng.choice(["drop_attribute", "rewire", "delete", "duplicate", "text", "retag", "move", "loop"])
    parent = element.getparent()
    if kind == "drop_attribute" and element.attrib:
        del element.attrib[rng.choice(list(element.attrib))]
    elif kind == "rewire":
        names = [a for a in element.attrib if "REF" in a or a in ("ANNOTATION_ID", "TIER_ID", "guid")]
        if names:
            donor = rng.choice(elements)
            element.set(rng.choice(names), rng.choice(list(donor.attrib.values()) or ["x"]))
    elif kind == "delete" and parent is not None:
        parent.remove(element)
    elif kind == "duplicate" and parent is not None:
        parent.append(copy.deepcopy(element))
    elif kind == "text":
        element.text = rng.choice(ODD_TEXTS)
    elif kind == "retag":
        element.tag = rng.choice(["ANNOTATION", "TIER", "REF_ANNOTATION", "item", "word", "x"])
    elif kind == "move" and parent is not None:
        target = rng.choice(elements)
        if target is not element and element not in list(target.iterancestors()):
            target.append(element)
    elif kind == "loop":
        references = [e for e in elements if e.get("ANNOTATION_REF")]
        if len(references) >= 2:
            first, second = rng.sample(references, 2)
            first.set("ANNOTATION_REF", second.get("ANNOTATION_ID"))
            second.set("ANNOTATION_REF", first.get("ANNOTATION_ID"))


def mutated(document: str, rng: random.Random) -> bytes:
    raw = document.encode("utf-8")
    choice = rng.random()
    if choice < 0.1:
        return raw[: rng.randrange(1, len(raw))]
    if choice < 0.2:
        data = bytearray(raw)
        for _ in range(rng.randint(1, 10)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        return bytes(data)
    root = etree.fromstring(raw)
    for _ in range(rng.randint(1, 8)):
        mutate(root, rng)
    return etree.tostring(root, xml_declaration=True, encoding="utf-8")


def read_and_write(rows, rng: random.Random) -> None:
    to_csv(rows)
    to_tex(rows, output_type=rng.choice(OUTPUT_TYPES), standalone=rng.random() < 0.5)


@pytest.mark.parametrize("seed", range(4))
def test_mutated_elan_files_give_rows_or_an_elan_error(tmp_path, seed):
    rng = random.Random(seed)
    document = eaf(*standard_tiers())
    path = tmp_path / "wild.eaf"
    outcomes = {"read": 0, "refused": 0}
    for _ in range(150):
        path.write_bytes(mutated(document, rng))
        try:
            reader = ElanFile(path)
            reader.populate(major_languages=None)
            read_and_write(reader.examples(), rng)
            reader.tier_overview()
            outcomes["read"] += 1
        except ElanError:
            outcomes["refused"] += 1
    assert outcomes["read"] > 20 and outcomes["refused"] > 5  # the mutations are neither all harmless nor all fatal


@pytest.mark.parametrize("seed", range(4))
def test_mutated_flex_files_give_rows_or_a_flex_error(tmp_path, seed):
    rng = random.Random(100 + seed)
    document = flex_document()
    path = tmp_path / "wild.flextext"
    outcomes = {"read": 0, "refused": 0}
    for _ in range(150):
        path.write_bytes(mutated(document, rng))
        try:
            read_and_write(read_examples(path), rng)
            outcomes["read"] += 1
        except FlexError:
            outcomes["refused"] += 1
    assert outcomes["read"] > 20 and outcomes["refused"] > 5


def test_a_deeply_nested_document_is_refused_not_a_crash(tmp_path):
    path = tmp_path / "deep.eaf"
    path.write_text("<ANNOTATION_DOCUMENT>" + "<TIER>" * 100_000 + "</TIER>" * 100_000 + "</ANNOTATION_DOCUMENT>", encoding="utf-8")
    with pytest.raises(ElanError):
        ElanFile(path)


def test_a_very_long_chain_of_references_is_followed_without_recursion(tmp_path):
    n = 20_000
    annotations = [f'<ANNOTATION><REF_ANNOTATION ANNOTATION_ID="r{i}" ANNOTATION_REF="{"a1" if i == 0 else f"r{i - 1}"}"><ANNOTATION_VALUE>x</ANNOTATION_VALUE></REF_ANNOTATION></ANNOTATION>' for i in range(n)]
    document = eaf(
        '<TIER LINGUISTIC_TYPE_REF="tx" TIER_ID="tx"><ANNOTATION><ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="ts1" TIME_SLOT_REF2="ts2"><ANNOTATION_VALUE>x y</ANNOTATION_VALUE></ALIGNABLE_ANNOTATION></ANNOTATION></TIER>',
        f'<TIER LINGUISTIC_TYPE_REF="gloss" PARENT_REF="tx" TIER_ID="gl">{"".join(annotations)}</TIER>',
    )
    path = tmp_path / "chain.eaf"
    path.write_text(document, encoding="utf-8")
    reader = ElanFile(path)
    reader.populate(major_languages=None)
    assert reader.examples()[0].id == "a1"  # every annotation of the chain belongs to the one sentence at its top
