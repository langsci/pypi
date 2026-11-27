"""Add the Wikidata entities and their ancestors to the example JSON, and the fields the Lucene store links on.

usage: python integrate_entities.py

Reads `langscijson/*.json` (output of `python -m langsci.imtvault.extractgll`) and, for each, the file with the same name
in `closurejson/`: a JSON object `{example ID: {"entities": {wikidata ID: label}, "parententities": {wikidata ID: label}}}`.
Writes `fulljson/<name>.json`. Per example it replaces `entities` and `parententities` by lists of `{"wdid", "label"}`
and adds `book_URL`, `language` (Glottolog URL or null) and `label` (the source words); the result passes
`langsci.imtvault.schema.validate_integrated`. Examples without an entry in the closure file are left out (with a message).
With `ld = True` the JSON-LD (LIGT) keys are added as well.
"""

import glob
import json
import os

from langsci.catalog.books import metalanguage

ld = False

context = {}
if ld:
    context = {
        "nextWord": "https://purl.org/liodi/ligt#nextWord",
        "hasWords": "https://purl.org/liodi/ligt#hasWords",
        "WordTier": "https://purl.org/liodi/ligt#WordTier",
        "item": "https://purl.org/liodi/ligt#item",
        "Word": "https://purl.org/liodi/ligt#Word",
        "topic": {"@id": "http://purl.org/dc/elements/1.1/subject", "@type": "@id"},
        "language": {"@id": "http://purl.org/dc/elements/1.1/language", "@type": "@id"},
        "label": "http://www.w3.org/2000/01/rdf-schema#label",
        "book_URL": "http://purl.org/dc/terms/isPartOf",
        "ID": "http://purl.org/dc/terms/identifier",
        "category": "http://purl.org/dc/terms/hasPart",
    }

# glottocode of the metalanguage of a book (`book_metalanguage`) -> language tag of the glosses
IMT_LANGUAGE_TAGS = {
    metalanguage(iso).glottocode: tag
    for iso, tag in {
        "eng": "en-x-lgr",
        "fra": "fr-x-lgr",
        "spa": "es-x-lgr",
        "por": "pt-x-lgr",
        "deu": "de-x-lgr",
        "cmn": "zh-x-lgr",
    }.items()
}


def process_entities(d):
    l = [{"wdid": key, "label": d[key]} for key in d]
    return l


def ld_words(srcwords, imtwords, ID, lg, imtlg):
    result = []
    assert len(srcwords) == len(imtwords)
    length = len(srcwords)
    for i, w in enumerate(srcwords):
        d = {
            "@type": "Word",
            "@label": [
                {"@value": srcwords[i], "@language": lg},
                {"@value": imtwords[i], "@language": imtlg},
            ],
            "@id": "_:%s_%i" % (ID, i),
            "nextWord": None if i == length - 1 else "_:%s_%i" % (ID, i + 1),
        }
        result.append(d)
    return result


def integrate(examples, closured, name=""):
    """The examples (list of dicts) with entities from `closured`; the dicts are changed in place."""
    outd = {}
    for ex in examples:
        imtlg = IMT_LANGUAGE_TAGS.get(ex["book_metalanguage"], "en-x-lgr")
        ID = ex["ID"]
        try:
            ex["entities"] = process_entities(closured[ID]["entities"])
            ex["parententities"] = process_entities(
                closured[ID].get("parententities", {})
            )
        except KeyError:
            print(f"Example {ID} not found in {name}")
            continue
        ex["book_URL"] = f"https://langsci-press.org/catalog/book/{ex['doc_ID']}"
        ex["language"] = None
        if ex.get("language_glottocode", "und") != "und":
            ex[
                "language"
            ] = f"https://glottolog.org/resource/languoid/id/{ex['language_glottocode']}"
        srcstring = " ".join(ex["srcwordsbare"])
        imtstring = " ".join(ex["imtwordsbare"])
        ex["label"] = srcstring
        if ld:
            ex["@id"] = ID + "_u"
            ex["topic"] = [
                f"https://www.wikidata.org/wiki/{e['wdid']}"
                for e in ex["entities"] + ex["parententities"]
            ]
            ex["@type"] = "https://purl.org/liodi/ligt#utterance"
            ex["@context"] = context
            ex["hasWords"] = {
                "@type": "WordTier",
                "@id": ID + "_wt",
                "@label": [
                    {"@value": srcstring, "@language": ex["language"]},
                    {"@value": imtstring, "@language": imtlg},
                ],
                "item": ld_words(
                    ex["srcwordsbare"],
                    ex["imtwordsbare"],
                    ex["ID"],
                    ex.get("language_glottocode"),
                    imtlg,
                ),
            }
        outd[ID] = ex
    return list(outd.values())


def main():
    os.makedirs("fulljson", exist_ok=True)
    for filename in glob.glob("langscijson/*json"):
        closurefilename = filename.replace("langscijson", "closurejson")
        outfilename = filename.replace("langscijson", "fulljson")
        with open(filename, encoding="utf-8") as base:
            based = json.load(base)
        try:
            with open(closurefilename, encoding="utf-8") as closure:
                closured = json.load(closure)
        except FileNotFoundError:
            print(f"{closurefilename} not found")
            continue
        result = integrate(based, closured, closurefilename)
        with open(outfilename, "w", encoding="utf-8") as out:
            out.write(json.dumps(result, indent=4, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
