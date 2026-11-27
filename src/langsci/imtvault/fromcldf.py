"""Examples of other collections (a CLDF `examples.csv`) as JSON for the example store: the second route into IMTVault.

usage: cldf2imtvault [FILE] [--out DIR] [--otc N] [--contributions FILE] [--cache DIR] [--glottolog-tree FILE]
                     [--no-entities] [--no-parents] [--overwrite] [--sources FILE_OR_DIRECTORY]

The first route (`extractgll`) reads the tex files of the books of the press. This one reads the examples of the other
sources, as the table `examples.csv` (default `examples.csv`) of a CLDF dataset or of the PDF extractors, and writes
`DIR/cldfexamples<contribution>.json` per contribution (default `DIR` is `langscijson`, created if needed), the same JSON as
`extractgll` (`langsci.imtvault.schema`; `provider` is the source: `inel...`, `glossa`, `wals`, `otc`, ...).

**The Open Text Collections take this route only** (`--otc N` for volume N): `extractgll` skips them (series in
`langsci.catalog.books`). A book that reaches IMTVault by one route never takes the other.

Columns of `FILE`: `ID` (becomes the `ID` of the example), `Contribution_ID` (a provider and a number: `inelselkup12`,
`glossa4567`, `cldf1`; `cldf` and a number is a dataset of CLLD, see `data/clld_datasets.csv`; every contribution is one JSON
file; its rows are together), `Language_ID` (a glottocode; empty: the language is unknown), `Analyzed_Word` and `Gloss`
(words separated by TAB), `Translated_Text`, `Meta_Language_ID` (glottocode of the metalanguage; default English),
`Abbreviations` (JSON object abbreviation -> expansion), `Source` (the citation of the example). With `--otc N` the
column `Contribution_ID` and `Source` are not needed: the file is volume N, its citation is `otcN` in `data/citations.csv`.

`rightsholder` is the citation of the contribution (the attribution that the licence asks for, not a legal person; see
`langsci.imtvault.schema`): `data/citations.csv` (the INEL corpora and the volumes of Open Text Collections: `key,citation`; the key of a
contribution `inelselkup12` is `inelselkup`) or the file `--contributions` (default `contributions.csv`, columns `ID,Citation`; the
built-in citations win). **A contribution without a citation is skipped** (as `extractgll` skips a book without one), none is written with
an unknown rightsholder. `licence` and `doc_URL` are per provider in `data/providers.csv` (`langsci.imtvault.providers`): the INEL
examples are CC BY-NC-SA, the others CC BY; `doc_URL` is one URL for the provider (INEL: the page of the corpus; CLLD datasets: their site) or
a template with `{doc_ID}` (`langsci`, `glossa`).

Glottolog and NERD (GROBID, localhost:8090) answer through the network. The answers are kept in `countrycache.json`,
`coordscache.json` and `nercache.json` in `--cache` (default: the working directory); a file that is not there is
started. The ancestors come from the Newick tree of Glottolog (`--glottolog-tree`, see `langsci.services.glottolog_tree`; or an
`ancestors.json` written from it in the cache directory), else from the Glottolog web pages. Entities: the translation is
sent to NERD unless `--no-entities`; their ancestors in Wikidata come from `closure.csv` in the working directory unless
`--no-parents`, and are added to the entities (as before; `parententities` has them too).

A contribution whose file is already in `DIR` is skipped unless `--overwrite`. A row with different numbers of source and
gloss words is skipped with a message. A contribution of a provider that has no URL in `data/providers.csv` stops the run.

`Source` names the cited source by a key (`michaelis:maurer:etal:22[71-98]`, the pages in brackets). `--sources sources.bib` (or a directory with one
`CONTRIBUTION.bib` per contribution, because a key means something in one bibliography only) gives the example the normalised BibTeX record of
that source as `bibstring` (`langsci.imtvault.bibstrings`, kept in `--cache/bibstringcache`); a key that is not in the bibliography stays as it is.
The licence also gets its SPDX identifier (`licence_spdx`: `CC-BY-4.0`, `CC-BY-NC-SA-4.0`).
"""

import argparse
import csv
import json
import os
import re
import sys
from importlib.resources import files

from langsci.imtvault import bibstrings
from langsci.imtvault.interlinear import ExampleError, GlottologLookups, gll, web_lookups
from langsci.imtvault.providers import doc_url, licence, providers
from langsci.services import glottolog_tree

CONTRIBUTION = re.compile(r"([a-z]+)([0-9]+)")
INEL_CORPORA = ("dolgan", "enets", "nenets", "evenki", "kamas", "selkup")


def _data(name):
    with files("langsci.imtvault").joinpath("data", name).open(encoding="utf-8", newline="") as datafile:
        return list(csv.DictReader(datafile))


def clld_providers():
    """CLLD dataset number (text) -> provider name, from `data/clld_datasets.csv`."""
    return {row["number"]: row["provider"] for row in _data("clld_datasets.csv")}


def read_citations(path=None):
    """key -> citation: the contributions of `path` (columns `ID,Citation`), then `data/citations.csv`, which wins."""
    citations = {}
    if path:
        with open(path, encoding="utf-8", newline="") as csvfile:
            citations = {row["ID"]: row["Citation"] for row in csv.DictReader(csvfile)}
    citations.update({row["key"]: row["citation"] for row in _data("citations.csv")})
    return citations


def contribution_of(contribution_id, clld=None):
    """`(provider, number)` of a `Contribution_ID`: `("inelselkup", "12")` for `inelselkup12`, `("wals", "0")` for `cldf1`."""
    match = CONTRIBUTION.match(contribution_id)
    if match is None:
        raise ValueError(f"Contribution_ID {contribution_id!r}: a provider (lower case letters) and a number are expected")
    provider, number = match.groups()
    if provider == "cldf":
        try:
            return (clld or clld_providers())[number], "0"
        except KeyError:
            raise ValueError(f"Contribution_ID {contribution_id!r}: there is no CLLD dataset {number}") from None
    return provider, number


def citation_key(contribution_id):
    """The key in `citations.csv` of a contribution: the INEL corpora have one citation for all their texts."""
    for corpus in INEL_CORPORA:
        if contribution_id.startswith(f"inel{corpus}"):
            return f"inel{corpus}"
    return contribution_id


class Caches:
    """The answers of Glottolog and NERD, in JSON files in `directory`, as the old script kept them."""

    FILES = {"countries": "countrycache.json", "coords": "coordscache.json", "ner": "nercache.json"}

    def __init__(self, directory="."):
        self.directory = directory
        self.data = {}
        for kind, name in self.FILES.items():
            try:
                with open(os.path.join(directory, name), encoding="utf-8") as cachefile:
                    self.data[kind] = json.load(cachefile)
            except FileNotFoundError:
                self.data[kind] = {}

    @property
    def nercache(self):
        return self.data["ner"]

    def save(self):
        os.makedirs(self.directory, exist_ok=True)
        for kind, name in self.FILES.items():
            with open(os.path.join(self.directory, name), "w", encoding="utf-8") as cachefile:
                json.dump(self.data[kind], cachefile, indent=4, sort_keys=True, ensure_ascii=False)

    def lookups(self, base, ancestors=None):
        """`base` (a `GlottologLookups`) with the countries and coordinates remembered here; `ancestors`: glottocode -> [(glottocode, name)]."""
        missing = set()

        def remembered(kind, ask):
            def lookup(glottocode):
                if glottocode not in self.data[kind]:
                    self.data[kind][glottocode] = list(ask(glottocode))
                return self.data[kind][glottocode]

            return lookup

        def from_tree(glottocode):
            try:
                return [{"id": code, "label": name} for code, name in ancestors[glottocode]]
            except KeyError:
                if glottocode not in missing:
                    missing.add(glottocode)
                    print(f"{glottocode} is a glottocode which does not have proper ancestors")
                return []

        return GlottologLookups(
            glottocode=base.glottocode,
            name=base.name,
            iso=base.iso,
            countries=remembered("countries", base.countries),
            coords=remembered("coords", base.coords),
            ancestors=from_tree if ancestors is not None else base.ancestors,
        )


def write_examples(examples, path):
    with open(path, "w", encoding="utf8") as jsonout:
        json.dump([ex.__dict__ for ex in examples], jsonout, sort_keys=True, indent=4, ensure_ascii=False)


def convert(
    rows,
    out="langscijson",
    otc=None,
    citations=None,
    lookups=None,
    nercache=None,
    extract_entities=True,
    entity_finder=None,
    extract_parent_entities=True,
    parent_entity_finder=None,
    overwrite=False,
    provider_table=None,
    bibliography=None,
    on_written=None,
):
    """Write `<out>/cldfexamples<contribution>.json` for the contributions in `rows` (dicts with the columns above).

    `otc`: the number of the volume of Open Text Collections that all `rows` are. `citations`: key -> citation
    (default: `read_citations()`). `provider_table`: provider -> `Provider` (document URL and licence; default: `data/providers.csv`; a contribution of a
    provider that has no URL or no licence there is an error). `lookups`: a `GlottologLookups` (default: the live Glottolog). `bibliography`: key ->
    BibTeX record (`langsci.imtvault.bibstrings`), or a function contribution -> such a mapping (the keys of one bibliography mean something in that
    one only: `Smith2000` is another work in another dataset): a `Source` that names a key gives the example its `bibstring`; without a bibliography,
    or for a key that it does not have, the `citation` stays the text of `Source`. `on_written(path)` is called after each file. Returns the names of the files written.
    """
    citations = read_citations() if citations is None else citations
    provider_table = providers() if provider_table is None else provider_table
    lookups = lookups or web_lookups()
    clld = clld_providers()
    os.makedirs(out, exist_ok=True)
    written = []
    current, examples, skipping = None, [], False
    seen, warned, missing = set(), set(), {}

    def flush():
        if current is not None and examples and not skipping:
            path = os.path.join(out, f"cldfexamples{current}.json")
            print(f"writing {path}")
            write_examples(examples, path)
            written.append(path)
            if on_written:
                on_written(path)

    for row in rows:
        if otc is not None:
            contribution = f"otc{otc}"
            provider, number = "otc", str(otc)
        else:
            contribution = row["Contribution_ID"]
            try:
                provider, number = contribution_of(contribution, clld)
            except ValueError as error:
                if contribution not in warned:
                    warned.add(contribution)
                    print(f"{error}: rows skipped")
                continue
        if contribution != current:
            flush()
            if contribution in seen:
                raise ValueError(f"the rows of {contribution} are not together in the file")
            seen.add(contribution)
            current, examples = contribution, []
            skipping = not overwrite and os.path.exists(os.path.join(out, f"cldfexamples{contribution}.json"))
            if skipping:
                print(f"skipping {contribution}, already present")
            else:
                for what, found in (("document URL", doc_url(provider, number, provider_table)), ("licence", licence(provider, provider_table))):
                    if found is None:
                        raise ValueError(f"no {what} for the provider {provider!r} ({contribution}): add it to langsci/imtvault/data/providers.csv")
                key = citation_key(contribution)
                rightsholder = citations.get(key)
                if rightsholder is None and otc is not None:
                    raise ValueError(f"no citation for {key}: add it to the file of --contributions (ID,Citation)")
                if rightsholder is None:
                    print(f"{contribution}: no rightsholder (the citation of the contribution), contribution skipped")
                    skipping = True
                else:
                    print(f"reading examples for {contribution}")
        if skipping:
            continue
        options = {}
        if row.get("Meta_Language_ID"):
            options["book_metalanguage"] = row["Meta_Language_ID"]
        try:
            thisgll = gll(
                "",
                row["Language_ID"],
                row["Analyzed_Word"],
                row["Gloss"],
                row["Translated_Text"],
                filename=f"{number}/",
                provider=provider,
                rightsholder=rightsholder,
                abbrkey=json.loads(row.get("Abbreviations") or "{}"),
                analyze=True,
                categories="allcaps",
                extract_entities=extract_entities,
                extract_parent_entities=extract_parent_entities,
                provided_citation=rightsholder if otc is not None else row.get("Source"),
                external_ID=row["ID"],
                nercache=nercache,
                lookups=lookups,
                entity_finder=entity_finder,
                parent_entity_finder=parent_entity_finder,
                **options,
            )
        except ExampleError as error:
            print(f"{contribution} {row['ID']}: skipped, {error}")
            continue
        thisgll.entities += thisgll.parententities
        thisgll.doc_URL = doc_url(provider, thisgll.doc_ID, provider_table)
        thisgll.set_licence(licence(provider, provider_table))
        if otc is None:  # in a volume the citation is the volume itself, not a key
            this_bibliography = bibliography(contribution) if callable(bibliography) else bibliography
            bibstrings.attach(thisgll, this_bibliography, missing.setdefault(contribution, set()))
        examples.append(thisgll)
    flush()
    for contribution, keys in sorted(missing.items()):
        if keys:
            print(f"{contribution}: {len(keys)} cited keys are not in the bibliography, their examples keep the text of Source only: {sorted(keys)[:8]}")
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description="Examples of a CLDF examples.csv (not a book of the press) into JSON for the example store.")
    parser.add_argument("file", nargs="?", default="examples.csv", help="the CLDF table of examples (default: examples.csv)")
    parser.add_argument("--out", default="langscijson", help="output directory (default: langscijson)")
    parser.add_argument("--otc", type=int, metavar="N", help="the file holds volume N of Open Text Collections")
    parser.add_argument("--contributions", help="CSV file ID,Citation (default: contributions.csv, if there is one)")
    parser.add_argument("--cache", default=".", help="directory of countrycache.json, coordscache.json, nercache.json (default: .)")
    parser.add_argument("--glottolog-tree", help="tree_glottolog_newick.txt, for the ancestors of the languages")
    parser.add_argument("--no-entities", action="store_true", help="do not call the NERD service")
    parser.add_argument("--no-parents", action="store_true", help="do not add the Wikidata ancestors of the entities (closure.csv)")
    parser.add_argument("--overwrite", action="store_true", help="write the files that are already there again")
    parser.add_argument(
        "--sources",
        help="the bibliography of the dataset (sources.bib; the keys in Source become the bibstring of the examples), or a directory with one "
        "CONTRIBUTION.bib per contribution (a key means something in one bibliography only)",
    )
    args = parser.parse_args(argv)

    contributions = args.contributions or ("contributions.csv" if os.path.exists("contributions.csv") else None)
    citations = read_citations(contributions)
    ancestors = None
    cached_ancestors = os.path.join(args.cache, "ancestors.json")
    if args.glottolog_tree:
        ancestors = glottolog_tree.read(args.glottolog_tree)
    elif os.path.exists(cached_ancestors):
        ancestors = glottolog_tree.read_json(cached_ancestors)
    caches = Caches(args.cache)
    bibliography = {}
    if args.sources and os.path.isdir(args.sources):  # one bibliography per contribution: its keys mean something in that one only
        bibliographies = {}

        def bibliography(contribution):
            if contribution not in bibliographies:
                path = os.path.join(args.sources, f"{contribution}.bib")
                bibliographies[contribution] = (
                    bibstrings.read_bibliography(path, os.path.join(args.cache, "bibstringcache"), name=contribution) if os.path.exists(path) else {}
                )
            return bibliographies[contribution]

    elif args.sources:  # the answers are kept next to the other caches, so that the next run does not make them again
        bibliography = bibstrings.read_bibliography(args.sources, os.path.join(args.cache, "bibstringcache"))
    try:
        with open(args.file, encoding="utf-8", newline="") as csvfile:
            convert(
                csv.DictReader(csvfile),
                out=args.out,
                otc=args.otc,
                citations=citations,
                lookups=caches.lookups(web_lookups(), ancestors),
                nercache=caches.nercache,
                extract_entities=not args.no_entities,
                extract_parent_entities=not args.no_parents,
                overwrite=args.overwrite,
                bibliography=bibliography,
                on_written=lambda path: caches.save(),
            )
    finally:
        caches.save()


if __name__ == "__main__":
    sys.exit(main())
