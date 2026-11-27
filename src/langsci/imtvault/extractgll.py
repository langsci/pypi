"""Extract interlinear glossed examples (`\\gll`) from the tex files of the books, as JSON for the example store.

usage: python -m langsci.imtvault.extractgll DIRECTORY [--out DIR] [--rightsholders FILE] [--no-entities] [--parents]

DIRECTORY holds one directory per book ID (`98/`), which holds the tex files (`98/chapter1.tex`) and optionally
`abbreviations.tex` (rows `\\textsc{sg} & singular \\\\`; a `section*{Abbreviations}` in a chapter is used if there is none).
For every book one file `DIR/cldfexamples<provider><ID>.json` (default `DIR` is `langscijson`, created if needed) is
written: a list of examples with the keys of `langsci.imtvault.schema`, e.g. `langscijson/cldfexampleslangsci98.json`.

- Books that are superseded or whose license is not plain CC-BY are skipped (`langsci.catalog.books`).
- The volumes of Open Text Collections (series `Open Text Collections` in the book data) are skipped:
  they reach IMTVault through the OTC route only, so that no example is in the store twice.
- The metalanguage of the book (`book_metalanguage`, a glottocode) comes from the catalog data.
- Language of an example: the name in `\\ili{}`/`\\langinfo{}` is looked up in Glottolog. In a book about exactly one
  language (`object_language` in the catalog data) every example is assumed to be in that language, unless `\\ili{}`
  names another language that Glottolog resolves uniquely.
- `rightsholder` (the citation of the book) is not on the tex files and the press crawler is not usable: it is read from
  `--rightsholders FILE` (default `DIRECTORY/rightsholders.csv`), a CSV file with the columns `id,rightsholder`.
  Books without an entry are skipped with a message.
- NERD (a GROBID service on localhost:8090) finds the entities of the translation unless `--no-entities`;
  `--parents` adds their ancestors from `closure.csv` in the working directory. `integrate_entities` can do the latter
  later from the output of `transitiveclosure`.
- Categories are the capitalized parts of the gloss words (`categories="allcaps"`), as in the sample JSON.
- `citation` is the cite key of the example. The bibliography of the book (`98/localbibliography.bib`; without it the files that `98/main.tex` names with
  `\bibliography{...}` or `\addbibresource{...}`; without that `NNNN.bib` in `--bibs`) turns it into the
  `bibstring`, the normalised BibTeX record of the source (`langsci.imtvault.bibstrings`), kept in `--cache` (default `bibstringcache`; `--no-cache`) so that
  the next run does not make it again. A book without bibliography, or a key that is not in it, leaves the key as it is and the example without `bibstring`.

Programmatic use: `extract_examples` and `langsciextract` take `lookups` (a `GlottologLookups`) and the entity finders as
arguments, so they can run offline.
"""

import argparse
import csv
import glob
import json
import os
import sys
from pathlib import Path

from langsci.catalog.books import book as bookinfo
from langsci.catalog.books import metalanguage
from langsci.imtvault import bibstrings
from langsci.imtvault.imtvaultconstants import GLL
from langsci.imtvault.interlinear import ExampleError, gll, web_lookups


def read_rightsholders(path):
    """book ID -> rightsholder, from a CSV file with the columns `id,rightsholder`"""
    with open(path, encoding="utf-8", newline="") as csvfile:
        return {int(row["id"]): row["rightsholder"] for row in csv.DictReader(csvfile)}


def language_glottocode(language_name, info, lookups):
    """Glottocode of an example from the language name in `\\ili{}` and the data of its book; None if unknown."""
    object_language = info.object_language
    if object_language is not None and language_name in (None, "", object_language.name):
        return object_language.glottocode
    if language_name:
        glottocode = lookups.glottocode(language_name)
        if glottocode:  # None/False: Glottolog has no unique language of that name
            return glottocode
    return object_language.glottocode if object_language is not None else None


def extract_examples(
    s,
    filename,
    rightsholder,
    abbrkey=None,
    lookups=None,
    extract_entities=True,
    entity_finder=None,
    extract_parent_entities=False,
    parent_entity_finder=None,
    provider="langsci",
    categories="allcaps",
    bibliography=None,
    missing_keys=None,
):
    """The `gll` examples of the tex source `s` of `filename` (`<...>/<book ID>/<name>.tex`).

    `abbrkey`: abbreviations of the book; if empty, the `section*{Abbreviations}` of `s` is used.
    `bibliography`: key -> BibTeX record (`load_bibliography`): an example whose `citation` is a key of it gets the record as `bibstring`; the keys
    that it does not have are added to the set `missing_keys`. Without a bibliography the `citation` stays the key, as written in the tex file.
    Returns [] for a superseded book, for a book whose license is not CC-BY and for a volume of Open Text Collections.
    """
    book_ID = int(filename.split("/")[-2])
    info = bookinfo(book_ID)
    if info.superseded or not info.cc_by or info.otc:
        return []
    lookups = lookups or web_lookups()
    book_metalanguage = metalanguage(info.metalanguage).glottocode
    s = s.replace(r"{\bfseries ", r"\textbf{")
    s = s.replace(r"{\itshape ", r"\textit{")
    s = s.replace(r"{\scshape ", r"\textsc{")
    if not abbrkey:
        try:
            abbr1 = s.split("section*{Abbreviations}")[1]
            abbr2 = abbr1.split(r"\section")[0]
            abbrkey = get_abbreviations(abbr2.split("\n"))
        except IndexError:
            abbrkey = {}
    examples = []
    for g in [m.groupdict() for m in GLL.finditer(s)]:
        presource = g["presourceline"] or ""
        glottocode = language_glottocode(g["language_name"], info, lookups)
        if g["imtline2"] in (None, ""):  # standard \gll example
            src = g["sourceline"]
            imt = g["imtline1"]
        else:
            # we ignore the first line of \glll examples as the second line typically contains the morpheme breaks
            src = g["imtline1"]
            imt = g["imtline2"]
        try:
            thisgll = gll(
                presource,
                glottocode,
                src,
                imt,
                g["translationline"],
                filename=filename,
                book_metalanguage=book_metalanguage,
                provider=provider,
                rightsholder=rightsholder,
                abbrkey=abbrkey,
                analyze=True,
                categories=categories,
                extract_entities=extract_entities,
                extract_parent_entities=extract_parent_entities,
                lookups=lookups,
                entity_finder=entity_finder,
                parent_entity_finder=parent_entity_finder,
            )
        except ExampleError as error:
            print(f"{filename}: skipped, {error}")
            continue
        bibstrings.attach(thisgll, bibliography, missing_keys)
        examples.append(thisgll)
    return examples


def get_abbreviations(lines):
    """abbreviation -> expansion (None if the table gives none) from the rows `\\textsc{sg} & singular \\\\`"""
    result = {}
    for line in lines:
        if line.strip().startswith("%"):
            continue
        cells = line.split("&")
        if len(cells) == 2:
            abbreviation = gll.resolve_lgr(None, gll.striptex(None, cells[0]).strip()).upper()
            if abbreviation == "...":
                continue
            expansion = (
                gll.striptex(None, cells[1])
                .replace(r"\\", "")
                .strip()
                .replace(r"\citep", "")
            )
            result[abbreviation] = expansion or None
    return result


def find_bibliography(book_dir, book_ID, bibs=None):
    """The bibliography files of a book: `localbibliography.bib` in its directory, else the files that its `main.tex` names (`\\bibliography{...}`,
    `\\addbibresource{...}`: not every book calls its bibliography `localbibliography.bib`), else `NNNN.bib` (or `ID.bib`) in `bibs`; `[]` if there are none."""
    files = bibstrings.bibliography_files(book_dir)
    if not files and bibs:
        files = [Path(bibs) / name for name in (f"{book_ID:04d}.bib", f"{book_ID}.bib") if (Path(bibs) / name).exists()][:1]
    return files


def load_bibliography(book_dir, book_ID, bibs=None, cache_dir=None):
    """key -> BibTeX record (`langsci.imtvault.bibstrings`) of the bibliography of a book; `{}` if the book has none (not every ID has one:
    the `citation` of its examples is then the key as it stands in the tex file, without `bibstring`)."""
    files = find_bibliography(book_dir, book_ID, bibs)
    if not files:
        return {}
    return bibstrings.read_bibliography(files, cache_dir, name=str(book_ID))


def langsciextract(
    directory,
    out="langscijson",
    rightsholders=None,
    provider="langsci",
    bibs=None,
    cache_dir=None,
    **extract_options,
):
    """Write `<out>/cldfexamples<provider><ID>.json` for every book directory in `directory`; returns the file names.

    `rightsholders`: book ID -> rightsholder (default: `directory/rightsholders.csv`). `bibs`, `cache_dir`: where else to look for the bibliographies,
    and where to keep the bibstrings (`load_bibliography`; no cache if None).
    `extract_options`: the other keyword arguments of `extract_examples`.
    """
    if rightsholders is None:
        rightsholders = read_rightsholders(os.path.join(directory, "rightsholders.csv"))
    os.makedirs(out, exist_ok=True)
    written = []
    for book in sorted(glob.glob(f"{directory}/*")):
        if not os.path.basename(book).isdigit():
            continue
        book_ID = int(os.path.basename(book))
        info = bookinfo(book_ID)
        if info.superseded or not info.cc_by:
            continue
        if info.otc:
            print(f"{book_ID}: Open Text Collections, book skipped (its examples come through the OTC route)")
            continue
        if book_ID not in rightsholders:
            print(f"{book_ID}: no rightsholder, book skipped")
            continue
        abbrkey = {}
        try:
            with open(f"{book}/abbreviations.tex", encoding="utf-8") as abbrin:
                abbrkey = get_abbreviations(abbrin.readlines())
        except FileNotFoundError:
            pass
        bibliography = load_bibliography(book, book_ID, bibs, cache_dir)
        missing = set()
        examples = {}  # by ID: the same source words in two places are one example
        for filename in sorted(glob.glob(f"{book}/*tex")):
            try:
                with open(filename, encoding="utf-8") as texfile:
                    s = texfile.read()
            except UnicodeDecodeError:
                print("Unicode problem in %s" % filename)
                continue
            for ex in extract_examples(
                s,
                filename,
                rightsholders[book_ID],
                abbrkey=abbrkey,
                provider=provider,
                bibliography=bibliography,
                missing_keys=missing,
                **extract_options,
            ):
                examples.setdefault(ex.ID, ex)
        if missing:
            print(f"{book_ID}: {len(missing)} cited keys are not in the bibliography, their examples keep the key only: {sorted(missing)[:8]}")
        if examples:
            jsonname = os.path.join(out, f"cldfexamples{provider}{book_ID}.json")
            print("   ", jsonname)
            with open(jsonname, "w", encoding="utf8") as jsonout:
                json.dump(
                    [ex.__dict__ for ex in examples.values()],
                    jsonout,
                    sort_keys=True,
                    indent=4,
                    ensure_ascii=False,
                )
            written.append(jsonname)
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Extract interlinear glossed examples from the tex files of the books into JSON."
    )
    parser.add_argument("directory", help="directory with one subdirectory per book ID")
    parser.add_argument("--out", default="langscijson", help="output directory (default: langscijson)")
    parser.add_argument("--rightsholders", help="CSV file id,rightsholder (default: DIRECTORY/rightsholders.csv)")
    parser.add_argument("--bibs", help="directory with the bibliographies NNNN.bib of books that have no localbibliography.bib in their directory")
    parser.add_argument("--cache", default="bibstringcache", help="directory of the cache of bibstrings (default: bibstringcache)")
    parser.add_argument("--no-cache", action="store_true", help="make the bibstrings again, keep no cache")
    parser.add_argument("--no-entities", action="store_true", help="do not call the NERD service")
    parser.add_argument("--parents", action="store_true", help="add the Wikidata ancestors from closure.csv")
    args = parser.parse_args(argv)
    rightsholders = read_rightsholders(args.rightsholders) if args.rightsholders else None
    langsciextract(
        args.directory,
        out=args.out,
        rightsholders=rightsholders,
        bibs=args.bibs,
        cache_dir=None if args.no_cache else args.cache,
        extract_entities=not args.no_entities,
        extract_parent_entities=args.parents,
    )


if __name__ == "__main__":
    sys.exit(main())
