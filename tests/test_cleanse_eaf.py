"""scripts/elantools/cleanse_eaf.py: no text of the originals survives, nothing else changes."""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "elantools" / "cleanse_eaf.py"

EAF = """<?xml version="1.0" encoding="UTF-8"?>
<ANNOTATION_DOCUMENT AUTHOR="Jane Doe" DATE="2020-01-01" FORMAT="3.0" VERSION="3.0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://www.mpi.nl/tools/elan/EAFv3.0.xsd">
    <HEADER MEDIA_FILE="" TIME_UNITS="milliseconds">
        <MEDIA_DESCRIPTOR MEDIA_URL="file:///data/Jane%20Doe/session1.wav" MIME_TYPE="audio/x-wav"/>
        <PROPERTY NAME="URN">urn:nl-mpi-tools-elan-eaf:1234</PROPERTY>
        <PROPERTY NAME="lastUsedAnnotationId">42</PROPERTY>
    </HEADER>
    <TIME_ORDER>
        <TIME_SLOT TIME_SLOT_ID="ts1" TIME_VALUE="0"/>
        <TIME_SLOT TIME_SLOT_ID="ts2" TIME_VALUE="1000"/>
    </TIME_ORDER>
    <TIER ANNOTATOR="Jane Doe" LINGUISTIC_TYPE_REF="tx" PARTICIPANT="Speaker A" TIER_ID="tx@Speaker A">
        <ANNOTATION>
            <ALIGNABLE_ANNOTATION ANNOTATION_ID="a1" TIME_SLOT_REF1="ts1" TIME_SLOT_REF2="ts2">
                <ANNOTATION_VALUE>Shadahastóí ńt’éé’ &amp; 1.SG-OBJ 2024</ANNOTATION_VALUE>
            </ALIGNABLE_ANNOTATION>
        </ANNOTATION>
    </TIER>
    <TIER LINGUISTIC_TYPE_REF="ge" PARENT_REF="tx@Speaker A" PARTICIPANT="Speaker A" TIER_ID="ge@Speaker A">
        <ANNOTATION>
            <REF_ANNOTATION ANNOTATION_ID="a2" ANNOTATION_REF="a1">
                <ANNOTATION_VALUE>the old man&#9;a=b</ANNOTATION_VALUE>
            </REF_ANNOTATION>
        </ANNOTATION>
        <ANNOTATION>
            <REF_ANNOTATION ANNOTATION_ID="a3" ANNOTATION_REF="a1">
                <ANNOTATION_VALUE/>
            </REF_ANNOTATION>
        </ANNOTATION>
    </TIER>
    <TIER LINGUISTIC_TYPE_REF="tx" PARTICIPANT="Speaker B" TIER_ID="tx@Speaker B"/>
    <TIER LINGUISTIC_TYPE_REF="tx" PARTICIPANT="Speaker B" TIER_ID="Speaker B phrase"/>
    <TIER LINGUISTIC_TYPE_REF="tx" TIER_ID="notes"/>
    <LINGUISTIC_TYPE LINGUISTIC_TYPE_ID="tx" TIME_ALIGNABLE="true"/>
    <CONTROLLED_VOCABULARY CV_ID="cv"><CV_ENTRY_ML CVE_ID="cve1"><CVE_VALUE LANG_REF="en">noun</CVE_VALUE></CV_ENTRY_ML></CONTROLLED_VOCABULARY>
</ANNOTATION_DOCUMENT>
"""


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("cleanse_eaf", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def project(tmp_path):
    source = tmp_path / "in"
    source.mkdir()
    (source / "a.eaf").write_text(EAF, encoding="utf-8")
    return source, tmp_path / "out"


def values(path):
    return [e.text or "" for e in ET.parse(path).getroot().iter("ANNOTATION_VALUE")]


def test_masking_keeps_the_shape_of_the_words_and_nothing_else(script):
    assert script.mask("sha-da-yiłkaah 1.SG=OBJ\t(2024)") == "xxx-xx-xxxxxxx 0.XX=XXX\t(0000)"
    # combining marks go: a letter plus accent is one letter
    assert script.mask("e\u0301a\u0328") == "xx"
    assert script.mask(script.mask("Ńt’éé’ 12")) == script.mask("Ńt’éé’ 12")


def test_hashing_keeps_the_identity_of_words_but_not_the_words(script):
    transform = script.hasher("secret")
    first, second = transform("Shadahastóí-ntee yiłkaah"), transform("yiłkaah shadahastóí")
    assert first.isascii()
    assert len(first.split()[0]) == len("Shadahastóí-ntee") and first.split()[0][11] == "-"
    assert first.split()[1] == second.split()[0]  # the same word gives the same letters ...
    assert first.split("-")[0].lower() == second.split()[1].lower()  # ... whatever its capitalisation
    assert first[0].isupper() and first[1:11].islower()
    assert transform("SG") == transform("sg").upper()
    assert transform("sg") != "sg" and transform("yiłkaah") != "yiłkaah"
    assert {c for c in transform("a123 9") if c.isdigit()} == {"0"}
    assert script.hasher("other")("yiłkaah") != transform("yiłkaah")


def test_a_cleansed_file_has_the_structure_of_the_original(script, project):
    source, target = project
    assert script.main([str(source), str(target), "--keep-metadata"]) == 0
    before, after = ET.parse(source / "a.eaf").getroot(), ET.parse(target / "a.eaf").getroot()
    assert [(e.tag, e.attrib) for e in before.iter()] == [(e.tag, e.attrib) for e in after.iter()]
    assert values(target / "a.eaf") == ["Xxxxxxxxxxx xx’xx’ & 0.XX-XXX 0000", "xxx xxx xxx\tx=x", ""]
    text = (target / "a.eaf").read_text(encoding="utf-8")
    assert "xsi:noNamespaceSchemaLocation" in text and "ns0:" not in text
    assert "Jane Doe" in text and "noun" in text  # names are kept with --keep-metadata


def test_empty_removes_the_text_completely(script, project):
    source, target = project
    assert script.main([str(source), str(target), "--empty"]) == 0
    assert values(target / "a.eaf") == ["", "", ""]


def test_salt_hashes_the_words(script, project):
    source, target = project
    assert script.main([str(source), str(target), "--salt", "secret"]) == 0
    first, second, _ = values(target / "a.eaf")
    assert first.split()[0] != "Shadahastóí" and len(first.split()[0]) == len("Shadahastóí")
    assert second.split("\t")[1] == script.hasher("secret")("a=b")


def test_names_and_paths_are_removed_by_default_but_not_counters_or_structure(script, project):
    source, target = project
    assert script.main([str(source), str(target)]) == 0
    root = ET.parse(target / "a.eaf").getroot()
    assert root.get("AUTHOR") == ""
    assert root.find(".//MEDIA_DESCRIPTOR").get("MEDIA_URL") == ""
    assert [p.text or "" for p in root.iter("PROPERTY")] == ["", "42"]  # a counter stays, the URN goes
    assert [t.get("PARTICIPANT") for t in root.iter("TIER")] == ["P1", "P1", "P2", "P2", None]
    # a participant's name as a separate word in a tier name follows; the other tier names and the parent links stay
    assert [t.get("TIER_ID") for t in root.iter("TIER")] == ["tx@P1", "ge@P1", "tx@P2", "P2 phrase", "notes"]
    assert root.findall(".//TIER")[1].get("PARENT_REF") == "tx@P1"
    assert "Speaker" not in (target / "a.eaf").read_text(encoding="utf-8")
    assert root.find(".//CVE_VALUE").text == "noun"


def test_the_output_must_not_overlap_the_input(script, project, capsys):
    source, target = project
    for bad in (source, source / "cleansed", source.parent):
        with pytest.raises(SystemExit):
            script.main([str(source), str(bad)])
    assert (source / "a.eaf").read_text(encoding="utf-8") == EAF


def test_a_file_that_is_not_xml_is_reported_and_the_others_are_written(script, project, capsys):
    source, target = project
    (source / "broken.eaf").write_text("<ANNOTATION_DOCUMENT><TIER>", encoding="utf-8")
    assert script.main([str(source), str(target)]) == 1
    assert "NOT WRITTEN" in capsys.readouterr().err
    assert (target / "a.eaf").exists() and not (target / "broken.eaf").exists()


def test_subdirectories_only_with_recursive(script, project):
    source, target = project
    (source / "deeper").mkdir()
    (source / "deeper" / "b.EAF").write_text(EAF, encoding="utf-8")
    script.main([str(source), str(target)])
    assert not (target / "deeper").exists()
    script.main([str(source), str(target), "--recursive"])
    assert (target / "deeper" / "b.EAF").exists()


def test_a_cleansing_that_leaves_text_behind_is_not_written(script, project):
    source, target = project
    with pytest.raises(ValueError, match="left in an annotation"):
        script.cleanse_file(source / "a.eaf", target / "a.eaf", lambda text: text, "xX0")
    assert not target.exists()
