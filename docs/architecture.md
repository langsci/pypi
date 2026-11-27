# How the package is organised

One distribution, `langsci`, with extras for the heavy dependencies (`pyproject.toml`). Everything is imported with absolute names
(`from langsci.bib.bibtools import normalize`); there are no star imports, no symbolic links and no `sys.path` changes.

## The subpackages and who may import whom

```mermaid
graph TD
    latex[latex]
    bib --> latex
    conversion --> bib
    conversion --> latex
    cli --> conversion
    cli --> bib
    services --> latex
    catalog
    resources
    igt
    elan --> igt
    flex --> igt
    imtvault --> catalog
    imtvault --> services
    imtvault --> resources
    imtvault --> latex
    imtvault --> bib
    downloads --> catalog
```

`tests/test_layering.py` enforces exactly this (the table `ALLOWED` in it); a new dependency between subpackages is a decision, not an accident.
The core (`latex`, `bib`, `conversion`, `cli`) knows nothing of the press (`catalog`, `services`, `imtvault`, `downloads`); the web services (project `web/`) use only the core and the readers of annotation files (`elan`, `flex`, with the shared `igt`), and nothing in this package knows them.

| Subpackage | Job | Needs the network? | Extra |
|---|---|---|---|
| `latex` | LaTeX text helpers, `texpatterns`, accent commands to Unicode (`accents`), the guideline checker (`sanity`), index tools | no | `sanity` (images) |
| `bib` | `normalize`, `Record` (a plain-text reference or BibTeX record), nouns and patterns | no | |
| `conversion` | `convert` (docx/doc/odt -> LaTeX through a backend, `converter.py`: `pandoc.py` (the default: pandoc with the filter `data/langsci.lua` and the style table `data/styles.csv`; see [doc2tex-pandoc-route.md](doc2tex-pandoc-route.md)) and `w2l.py` (Writer2LaTeX, odt only, kept as an alternative)), `Document` (the ordered post-processing `STEPS`: the repairs of the backend and the shared LangSci layer in `markup.py`), `ziptex`, the **LaTeX skeleton** (`conversion/skeleton/`) that `ziptex` puts into the zip (its `langsci-plot.sty` is a link to `tex/`, the TeX directory outside the package) | no (`w2l`, `pandoc`, `soffice` are programs) | |
| `cli` | the commands `doc2tex`, `normalizebib`, `eaf2cldf`, `flex2cldf` (the last two are the conversions of the web service on the command line) | no | |
| `igt` | **interlinear glossed text**: `Example` (one glossed sentence = a row of the CLDF table `examples.csv`), `to_csv`, `to_tex` (LaTeX for `langsci-gb4e`: examples, lines, columns, pages, translation), `lgr_conformance`; standard library only | no | |
| `elan` | glossed sentences from **ELAN files** (`.eaf`): `ElanFile` (tiers recognised by the name of their linguistic type, `data/tier_types.csv`); the part of the author's package `eldpy` that the web service needs | no | `elan` (`lxml`, `langdetect`) |
| `flex` | glossed phrases from **FLEx text exports** (`.flextext`): `read_examples`; conventions of `cldflex` (F. Matter), rewritten without Glottolog, pandas and click | no | `flex` (`lxml`) |
| `catalog` | `books` (per-book data), `titlemapping`, `record`/`recordsources` (a book from the web or from a CSV catalog), `export/` (ONIX, KU, EBSCO, ... from the records), the crawler | the crawler and `export.pdf` | `online`, `exports`, `onix` |
| `services` | Zenodo (`registerzenodo`), Glottolog (web pages; the Newick tree in `glottolog_tree`) | yes | `online` |
| `resources` | reference lists (LGR abbreviations, macroareas) | no | |
| `imtvault` | the interlinear examples as JSON for the Lucene/CLDF store, by two routes: the tex files of the books (`extractgll`) and CLDF tables of other sources, the Open Text Collections among them (`cldf2imtvault`) | partly | `online`, `wikidata` |
| `downloads` | download statistics: `sources` -> `store` (SQLite state) -> `aggregate` -> `report`/`plots` | no | `stats` |

## Where the data are

Editorial data are **CSV files** (UTF-8, a header row, editable in a spreadsheet), next to the code that reads them, never Python dictionaries:

| File | Content | Read by |
|---|---|---|
| `catalog/data/books.csv` | per-book data that differ from the defaults: metalanguage, object language, license, **`superseded_by`** (the editions of a book: the one place) | `catalog.books` (`book(id)`, `edition_chains()`) |
| `catalog/data/metalanguages.csv` | ISO -> glottocode and name | `catalog.books` |
| `catalog/data/titles.csv`, `title_aliases.csv` | titles (several rows for a book: the title history) and the spellings that show up in reports | `catalog.titlemapping` |
| `elan/data/tier_types.csv` | the names of the linguistic types that annotators give to transcription, translation, gloss and comment tiers (`kind,linguistic_type`) | `elan.tiertypes` |
| `downloads/data/zenodo_shared_records.csv` | books that share the Zenodo record (DOI) of another book | `downloads.aggregate` |

Everything else is *input* (the files you give a command) or *output*; the state of a tool is a SQLite file in the working directory (`downloadstats_state.db`), never in the package.

## Four ways to run it

| How | Where it is | For |
|---|---|---|
| **commands** (`[project.scripts]`) | `cli`, `imtvault` | the tools that everybody uses: `doc2tex`, `normalizebib`, `extractgll`, ... |
| **scripts** | `scripts/<group>/<name>.py`, run in a working directory | the press's tasks; older ones are plain scripts, newer ones are a few lines around a `main()` of the package (`downloadstats`, `generate_*`) |
| **binaries** | `packaging/build_binaries.py` builds one binary for every command and script | people without Python; `tests/test_packaging.py` makes sure that every one has a description |
| **web services** | not in this package: the project `web/` (`langsci-web`), whose installer takes this package from a path or from PyPI | authors on the internet |

A new tool is: its logic in the package (so that it can be tested), a script of a few lines, a row in `scripts/README.md`, a description in `build_binaries.py`, and, if it has heavy dependencies, an extra.

## What is deliberately not in the package

- `zenodostats.py` (it fills the Zenodo database on the server once a day and depends on the HTML of langsci-press.org): `history/notes/findings.md` F59.
- The rest of `cldflex` (LIFT dictionaries and wordlists, lexicon links and form slices, the CLDF dataset writer): `langsci.flex` takes only the corpus rows. Much later, perhaps (the maintainer's decision).
- The rest of `eldpy` (querying and downloading the DELAMAN archives, reports on their holdings): a separate project, deprioritised; its corpus analysis and linked-data code are dropped (`history/notes/eldpy_review.md`).
- The old code in `history/old/` (read-only reference).

## Rules for changing it

- Behaviour is preserved unless the maintainer decides otherwise; every difference is a numbered finding in `history/notes/findings.md`.
- Tests are offline and deterministic; the real corpus tests are opt-in (`pytest -m corpus`); network, `w2l`, `bwrap`, `git` and Apache are used where present and skipped otherwise.
- Data before code: when a rule is a fact about a book, it goes into a CSV, with a test, not into an `if`.
- Documentation changes with the code: the docs listed in `README.md` are part of the deliverable.
