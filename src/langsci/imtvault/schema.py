"""The shape of one example in the JSON that is imported into the external Lucene/CLDF store.

Derived from the 196 examples of book 98 in `tests/data/imtvault/cldfexampleslangsci98.json` (a JSON list of
objects; that file is the golden sample and the only specification there is). `validate(example)` returns a list of
problems (empty: the example has the shape of the sample); there are no third-party dependencies.

Always present (in all 196 sample examples):

- `ID` (str): `<provider><doc_ID>-<10 hex digits>`, e.g. `langsci98-2cfcee255e`; the digits are the start of the SHA-256
  of the bare source words joined by a blank. Unique within a book.
- `doc_ID` (int): the number of the book in the catalog (of the article, the corpus text, ... for other providers). `doc_URL` (str):
  the page of the document, e.g. `https://langsci-press.org/catalog/book/<doc_ID>`. `provider` (str): `langsci`, `glossa`, an INEL
  corpus, `wals`, ...: the providers of `data/providers.csv`, see `langsci.imtvault.providers`. Some providers have a `doc_URL` per
  document (`langsci`, `glossa`: the number is in the URL), the others one generic URL for all their records.
- `book_title` (str): title of the book (`langsci.catalog.titlemapping`); present for provider `langsci`.
- `book_metalanguage` (str): **glottocode** of the language of glosses and translation, e.g. `stan1293` for English.
- `licence` (str): URL of the licence of the examples (`langsci.imtvault.providers`: per provider), `https://creativecommons.org/licenses/by/4.0`
  for the books of the press (the others are not harvested), `https://creativecommons.org/licenses/by-nc-sa/4.0/` for INEL. The two strings are
  written exactly so (no slash for CC BY, a slash for CC BY-NC-SA) because the front end of imtvault.org picks the licence icon by string equality.
- `rightsholder` (str): **the citation string of the document** (book, article, corpus, volume), e.g. `Schrock, Terrill (ed.) 2017. The Ik
  language: ... Berlin: Language Science Press.`, which is the attribution that the licence asks for. Despite its name it is not a
  legal person, and there is no separate copyright field: the copyright is with the authors (and the licence says what others may do).
  It is not derived from the tex files but delivered as metadata; an example without one is not written.
- `srcwordsbare`, `imtwordsbare` (lists of str, same length): source and gloss words without TeX markup; small caps in
  the gloss are upper case. `wlength` (int) is that length, `clength` (int) the number of characters of the raw source line.
- `html` (str): `<div class="imtblocks">` with one `imtblock` (`srcblock` + `glossblock`) per word; abbreviations that
  have an expansion are marked `<span class='abbr'>XYZ<span class='abbrexpansion'>...</span></span>`.
- `trs` (str): the free translation without quotes and TeX. `citation` (str or null): where the example was taken from, as a citation
  of its own: the cite key of the example (`\\cite...{key}`) in a book of the press, the `Source` of the example in a table from another
  provider (in a volume of Open Text Collections the volume itself, so the same string as `rightsholder`); `null` if the example has none
  [INFERENCE: all sample examples have one].
- `categories` (list of str, sorted, unique): the glossing abbreviations of the gloss line, split at `-=.:/()[]` and
  digits (a capitalized word like `Kaabong` contributes `K`).
- `abbrkey` (dict str -> str or null): the abbreviations of the book that occur in the gloss line of this example
  (tokens made of capital letters and digits, e.g. `3PL`), with their expansion; `null` if the book lists the abbreviation
  without an expansion. `{}` if none is defined.
- `entities` (list of `{"wdid": "Q...", "label": str}`): Wikidata items that the NERD service found in `trs`.
  `parententities` (same shape): their ancestors in the Wikidata ontology; neither contains blacklisted IDs
  (`langsci.imtvault.misextractions`).

The language group, either all of these or none of them (an example whose language is unknown has none):

- `language_glottocode` (str, e.g. `ikkk1242`), `language_name` (str), `language_iso6393` (str, three letters; `und`
  if the language has no ISO code);
- `ancestors` (list of `{"id": glottocode, "label": str}`): the Glottolog classification from the family down to the
  parent of the language (`[]` for an isolate); `coords` (`[longitude, latitude]` or `[]`);
  `countries` (list of `{"ISO3166": "KE", "label": "Kenya"}`); `macroareas` (list of str): the macro areas of the
  countries (`langsci.resources.macroareas`), in the order of the countries, without repetitions.

Optional, set only when the translation has the property (heuristic text analysis, `gll.analyze`):
`coordination` (`and`/`or`), `time` (`past`/`future`/`present`), `modality` (`volitive`), `polarity` (`negative`).

Optional, set when known: `licence_spdx` (str), the SPDX identifier of `licence` (`CC-BY-4.0`, `CC-BY-NC-SA-4.0`; `langsci.imtvault.providers.spdx`),
and `bibstring` (str), the normalised BibTeX record of the source that `citation` names, from the bibliography of the book or dataset
(`langsci.imtvault.bibstrings`; several records, separated by a blank line, for a citation of several keys). `citation` itself stays the key as it was
written; an example whose book has no bibliography, or whose key is not in it, has no `bibstring`.

`integrate_entities` adds `book_URL`, `language`, `label` and replaces `entities`/`parententities`; see `validate_integrated`.
"""

import re

from langsci.imtvault.providers import doc_url, doc_urls, spdx

GLOTTOCODE = re.compile(r"^[a-z]{4}[0-9]{4}$")
ISO6393 = re.compile(r"^[a-z]{3}$")
EXAMPLE_ID = re.compile(r"^([A-Za-z]+)([0-9]+)-[0-9a-f]{10}$")
WIKIDATA_ID = re.compile(r"^Q[0-9]+$")
URL = re.compile(r"^https?://\S+$")

# key -> type of the value; every key listed here must be present
REQUIRED = {
    "ID": str,
    "doc_ID": int,
    "doc_URL": str,
    "provider": str,
    "book_metalanguage": str,
    "licence": str,
    "rightsholder": str,
    "srcwordsbare": list,
    "imtwordsbare": list,
    "wlength": int,
    "clength": int,
    "html": str,
    "trs": str,
    "citation": (str, type(None)),
    "categories": list,
    "abbrkey": dict,
    "entities": list,
    "parententities": list,
}

# present for provider "langsci"
BOOK_TITLE = "book_title"

# all or none
LANGUAGE_GROUP = {
    "language_glottocode": str,
    "language_name": str,
    "language_iso6393": str,
    "ancestors": list,
    "coords": list,
    "countries": list,
    "macroareas": list,
}

OPTIONAL = {
    "coordination": {"and", "or"},
    "time": {"past", "future", "present"},
    "modality": {"volitive"},
    "polarity": {"negative"},
}

# strings that are there when they are known
OPTIONAL_TEXT = {"licence_spdx": str, "bibstring": str}

# keys that `integrate_entities` adds
INTEGRATED = {"book_URL": str, "language": (str, type(None)), "label": str}


def _is(value, expected) -> bool:
    if isinstance(value, bool):
        return expected is bool
    return isinstance(value, expected)


def _strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _labelled(value, idkey, idpattern=None) -> bool:
    """list of {idkey: str, "label": str}"""
    if not isinstance(value, list):
        return False
    for item in value:
        if not isinstance(item, dict) or set(item) != {idkey, "label"}:
            return False
        if not isinstance(item[idkey], str) or not isinstance(item["label"], (str, type(None))):
            return False
        if idpattern is not None and not idpattern.match(item[idkey]):
            return False
    return True


def validate(example) -> list[str]:
    """Problems of one example (a dict) as measured against the sample; `[]` if there are none."""
    if not isinstance(example, dict):
        return [f"example is a {type(example).__name__}, not a dict"]
    problems = []
    known = set(REQUIRED) | {BOOK_TITLE} | set(LANGUAGE_GROUP) | set(OPTIONAL) | set(OPTIONAL_TEXT)
    for key, expected in REQUIRED.items():
        if key not in example:
            problems.append(f"{key}: missing")
        elif not _is(example[key], expected):
            problems.append(f"{key}: {type(example[key]).__name__}, expected {expected}")
    for key in sorted(set(example) - known):
        problems.append(f"{key}: unknown key")
    for key in OPTIONAL_TEXT:
        if key in example and not isinstance(example[key], str):
            problems.append(f"{key}: {type(example[key]).__name__}, expected str")
    if not problems and "licence_spdx" in example and example["licence_spdx"] != spdx(example.get("licence")):
        problems.append(f"licence_spdx: {example['licence_spdx']!r} is not the SPDX identifier of {example.get('licence')!r}")
    for key, allowed in OPTIONAL.items():
        if key in example and example[key] not in allowed:
            problems.append(f"{key}: {example[key]!r} is not one of {sorted(allowed)}")
    if problems:  # the checks below rely on the types
        return problems

    match = EXAMPLE_ID.match(example["ID"])
    if not match:
        problems.append(f"ID: {example['ID']!r} is not <provider><doc_ID>-<10 hex digits>")
    elif (match.group(1), int(match.group(2))) != (example["provider"], example["doc_ID"]):
        problems.append(f"ID: {example['ID']!r} does not match provider and doc_ID")
    urls = doc_urls()
    if example["provider"] not in urls:
        problems.append(f"provider: {example['provider']!r} is not one of {sorted(urls)}")
    elif example["doc_URL"] != doc_url(example["provider"], example["doc_ID"]):
        problems.append(f"doc_URL: {example['doc_URL']!r} does not belong to {example['provider']} {example['doc_ID']}")
    if example["provider"] == "langsci":
        if not isinstance(example.get(BOOK_TITLE), str) or not example[BOOK_TITLE]:
            problems.append(f"{BOOK_TITLE}: missing or empty")
    if not GLOTTOCODE.match(example["book_metalanguage"]):
        problems.append(f"book_metalanguage: {example['book_metalanguage']!r} is not a glottocode")
    if not URL.match(example["licence"]):
        problems.append(f"licence: {example['licence']!r} is not a URL")
    if not example["rightsholder"].strip():
        problems.append("rightsholder: empty")
    src, imt = example["srcwordsbare"], example["imtwordsbare"]
    if not _strings(src) or not _strings(imt):
        problems.append("srcwordsbare/imtwordsbare: not lists of strings")
    elif not len(src) == len(imt) == example["wlength"]:
        problems.append(f"wlength: {example['wlength']} but {len(src)} source words and {len(imt)} gloss words")
    if example["clength"] < 0:
        problems.append("clength: negative")
    if not _strings(example["categories"]) or example["categories"] != sorted(set(example["categories"])):
        problems.append("categories: not a sorted list of unique strings")
    abbrkey = example["abbrkey"]
    if not all(isinstance(k, str) and isinstance(v, (str, type(None))) for k, v in abbrkey.items()):
        problems.append("abbrkey: not a dict from str to str or null")
    for key in ("entities", "parententities"):
        if not _labelled(example[key], "wdid", WIKIDATA_ID):
            problems.append(f"{key}: not a list of {{wdid, label}}")

    present = set(LANGUAGE_GROUP) & set(example)
    if present and present != set(LANGUAGE_GROUP):
        problems.append(f"language group incomplete, missing {sorted(set(LANGUAGE_GROUP) - present)}")
    elif present:
        for key, expected in LANGUAGE_GROUP.items():
            if not _is(example[key], expected):
                problems.append(f"{key}: {type(example[key]).__name__}, expected {expected}")
        if not problems:
            if not GLOTTOCODE.match(example["language_glottocode"]):
                problems.append(f"language_glottocode: {example['language_glottocode']!r}")
            if example["language_iso6393"] != "und" and not ISO6393.match(example["language_iso6393"]):
                problems.append(f"language_iso6393: {example['language_iso6393']!r}")
            if not _labelled(example["ancestors"], "id", GLOTTOCODE):
                problems.append("ancestors: not a list of {id, label}")
            coords = example["coords"]
            if len(coords) not in (0, 2) or not all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in coords):
                problems.append("coords: neither [] nor [longitude, latitude]")
            countries = example["countries"]
            if not _labelled(countries, "ISO3166") or any(len(c["ISO3166"]) != 2 for c in countries):
                problems.append("countries: not a list of {ISO3166, label}")
            if not _strings(example["macroareas"]) or len(set(example["macroareas"])) != len(example["macroareas"]):
                problems.append("macroareas: not a list of unique strings")
    return problems


def validate_integrated(example) -> list[str]:
    """Problems of an example after `integrate_entities`: the shape of `validate` plus `book_URL`, `language`, `label`."""
    if not isinstance(example, dict):
        return validate(example)
    base = {k: v for k, v in example.items() if k not in INTEGRATED}
    problems = validate(base)
    for key, expected in INTEGRATED.items():
        if key not in example:
            problems.append(f"{key}: missing")
        elif not _is(example[key], expected):
            problems.append(f"{key}: {type(example[key]).__name__}, expected {expected}")
    if example.get("book_URL") not in (None, f"https://langsci-press.org/catalog/book/{example.get('doc_ID')}"):
        problems.append(f"book_URL: {example.get('book_URL')!r}")
    return problems
