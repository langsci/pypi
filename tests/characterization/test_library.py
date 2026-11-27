"""Library functions on fixed inputs; outputs are golden (JSON-encoded to keep quirks visible)."""

import json

import pytest

from conftest import TARGET

from langsci.bib import bibpatterns
from langsci.bib.bibtools import Record, normalize
from langsci.latex import asciify as asciify_mod
from langsci.latex import texpatterns
from langsci.latex.delatex import dediacriticize
from langsci.latex.indextools import processline

STRINGS = [
    "",
    "plain",
    "Čepló, Slavomír",
    "Müller Straße",
    "Þórr and Ðorðe",
    "œuvre Œ ç é",
    "{\\'e}t{\\'{e}} \\\"o \\v{C}a \\=a \\d{s} \\k{a} \\u{g} \\H{o}",
    "M{\\\"u}ller \\'E",
    "\\textbf{x} {\\~n}",
]


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def test_asciify(golden):
    golden("lib_asciify.json", dump({s: asciify_mod.asciify(s) for s in STRINGS}))


def test_is_ascii(golden):
    golden("lib_is_ascii.json", dump({s: asciify_mod.is_ascii(s) for s in STRINGS}))


@pytest.mark.parametrize("stripbraces", [True, False])
def test_dediacriticize(golden, stripbraces):
    golden(
        f"lib_dediacriticize_{stripbraces}.json",
        dump({s: dediacriticize(s, stripbraces=stripbraces) for s in STRINGS}),
    )


@pytest.mark.skipif(TARGET == "old", reason="behavior changed on purpose in the refactored code (unparsable index lines are kept)")
def test_processline(golden):
    lines = [
        r"\indexentry {Swahili|hyperpage}{1}",
        r"\indexentry {{\'E}mile@{\'E}mile|hyperpage}{2}",
        r"\indexentry {Čepló, Slavomír|hyperpage}{3}",
        r"\indexentry {M{\"u}ller|(hyperpage}{4}",
        "   ",
        "garbage",
    ]
    golden("lib_processline.json", dump([processline(line) for line in lines]))


def test_texpatterns(golden):
    text = (
        "\n\\includepaper{chapters/a}\n  \\includepaper{chapters/b}\n"
        "\\author{A B \\and C D}\\title{T}\\keywords{x, y; z-w}\\abstract{Abs}\n"
        "\\renewcommand{\\lsISBNdigital}{978-3-1}\n\\ISBNdigital{978-3-2}\n% \\ISBNdigital{978-3-3} (a comment is found, too: it is removed by the caller)\n"
        "\\BookDOI{10.1/x}\\glottocodes{abcd1234}\n"
        "\\author{Ann \\orcid{0000-0001}\\affiliation{Uni}}\n"
        "author={Smith, J} title={{Big Title}} {10--20} {iv--vi}"
    )
    names = [
        "INCLUDEPAPERP", "BOOKAUTHORP", "LASTAND", "CHAPTERAUTHORP", "ORCIDSP", "TITLEP",
        "ISBNP", "DOIP", "GLOTTOCODESP", "CHAPTERKEYWORDSP", "ABSTRACTP", "BACKBODYP",
        "KEYWORDSEPARATOR", "BIBAUTHORP", "BIBTITLEP", "PAGERANGEP",
    ]
    result = {n: [m if isinstance(m, str) else list(m) for m in getattr(texpatterns, n).findall(text)] for n in names}
    golden("lib_texpatterns.json", dump(result))


BIBTEX_ENTRIES = [
    "@book{Smith2001,\n  author = {Smith, John and Doe, Jane},\n  title = {the grammar of english},\n  year = {2001},\n  publisher = {CUP},\n  address = {Cambridge}\n}",
    "@article{x1,\n  author = {M{\\\"u}ller, Hans},\n  title = {Swahili in Africa},\n  journal = {JAL},\n  pages = {45-67},\n  year = {2005}\n}",
    "@incollection{y2,\n  author = {A, B and C, D and E, F},\n  title = {Tagalog},\n  booktitle = {Handbook of Pacific Ocean Studies},\n  editor = {Brown, Peter},\n  pages = {1-2},\n  year = {2010}\n}",
]

PLAIN_REFERENCES = [
    "Smith, John. 2001. The grammar of English. Cambridge: Cambridge University Press.",
    "Smith, John. 2005. A study of Swahili. Journal of African Languages 12(3). 45-67.",
    "Jones, Mary. 2010. Verb agreement in Tagalog. In Brown, Peter (eds.), Handbook of Linguistics, 100-120. Oxford: OUP.",
    "this is not a reference",
    "",
]


def test_record_bibtexformat(golden):
    out = []
    for entry in BIBTEX_ENTRIES:
        rec = Record(entry, bibtexformat=True, inkeysd={}, restrict=False, reporting=[])
        out.append({"key": rec.key, "bibtex": rec.bibtex(), "fields": rec.fields})
    golden("lib_record_bibtex.json", dump(out))


def test_record_plain(golden):
    out = []
    for ref in PLAIN_REFERENCES:
        rec = Record(ref)
        out.append({"in": ref, "bibstring": rec.bibstring})
    golden("lib_record_plain.json", dump(out))


@pytest.mark.skipif(TARGET == "old", reason="behavior changed on purpose in the refactored code (first record is normalized)")
def test_normalize(golden):
    golden("lib_normalize.bib", normalize("\n\n".join(BIBTEX_ENTRIES), inkeysd={}, restrict=False))
    golden(
        "lib_normalize_restrict.bib",
        normalize("\n\n".join(BIBTEX_ENTRIES), inkeysd={"x1": True}, restrict=True),
    )


def test_bibpatterns_typkeyfields(golden):
    import re

    out = []
    for entry in BIBTEX_ENTRIES:
        m = re.match(bibpatterns.TYPKEYFIELDS, entry)
        out.append(list(m.groups()) if m else None)
    golden("lib_typkeyfields.json", dump(out))


@pytest.mark.skipif(TARGET == "old", reason="keys of two-author references changed on purpose (F40)")
def test_record_plain_real_references(golden):
    """Every line of a real reference list; failures are part of the recorded behavior."""
    from conftest import DATA

    out = []
    for line in (DATA / "real/testtxt.bib").read_text(encoding="utf-8").split("\n"):
        try:
            out.append({"in": line, "bibstring": Record(line).bibstring})
        except Exception as e:  # noqa: BLE001 - recording what the old code does
            out.append({"in": line, "error": type(e).__name__})
    golden("lib_record_plain_real.json", dump(out))
