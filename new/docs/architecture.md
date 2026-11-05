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
    web --> conversion
    web --> bib
    web --> latex
    services --> latex
    catalog
    resources
    _vendor
    imtvault --> catalog
    imtvault --> services
    imtvault --> resources
    imtvault --> _vendor
    downloads --> catalog
```

`tests/test_layering.py` enforces exactly this (the table `ALLOWED` in it); a new dependency between subpackages is a decision, not an accident.
The core (`latex`, `bib`, `conversion`, `cli`) knows nothing of the press (`catalog`, `services`, `imtvault`, `downloads`); `web` uses only the core.

| Subpackage | Job | Needs the network? | Extra |
|---|---|---|---|
| `latex` | LaTeX text helpers, `texpatterns`, the guideline checker (`sanity`), index tools | no | `sanity` (images) |
| `bib` | `normalize`, `Record` (a plain-text reference or BibTeX record), nouns and patterns | no | |
| `conversion` | `convert` (docx/odt -> LaTeX with `w2l`), `Document`, `ziptex`, the **LaTeX skeleton** (`conversion/skeleton/`) that `ziptex` puts into the zip | no (`w2l`, `soffice` are programs) | |
| `cli` | the commands `doc2tex`, `normalizebib` | no | |
| `catalog` | `books` (per-book data), `titlemapping`, `record`/`recordsources` (a book from the web or from a CSV catalog), `export/` (ONIX, KU, EBSCO, ... from the records), the crawler | the crawler and `export.pdf` | `online`, `exports`, `onix` |
| `services` | Zenodo (`registerzenodo`), Glottolog | yes | `online` |
| `resources` | reference lists (LGR abbreviations, macroareas) | no | |
| `imtvault` | the interlinear examples of the books as JSON for the Lucene/CLDF store | partly | `online`, `wikidata` |
| `downloads` | download statistics: `sources` -> `store` (SQLite state) -> `aggregate` -> `report`/`plots` | no | `stats` |
| `web` | the Flask application, the worker, the deployment templates | `repos` (git) | `webapp` |
| `_vendor` | third-party code kept as it is | | |

## Where the data are

Editorial data are **CSV files** (UTF-8, a header row, editable in a spreadsheet), next to the code that reads them, never Python dictionaries:

| File | Content | Read by |
|---|---|---|
| `catalog/data/books.csv` | per-book data that differ from the defaults: metalanguage, object language, license, **`superseded_by`** (the editions of a book: the one place) | `catalog.books` (`book(id)`, `edition_chains()`) |
| `catalog/data/metalanguages.csv` | ISO -> glottocode and name | `catalog.books` |
| `catalog/data/titles.csv`, `title_aliases.csv` | titles (several rows for a book: the title history) and the spellings that show up in reports | `catalog.titlemapping` |
| `downloads/data/zenodo_shared_records.csv` | books that share the Zenodo record (DOI) of another book | `downloads.aggregate` |
| `web/deploy/*.in` | the templates of the server files | `web.deploy` |

Everything else is *input* (the files you give a command) or *output*; the state of a tool is a SQLite file in the working directory (`downloadstats_state.db`), never in the package.

## Four ways to run it

| How | Where it is | For |
|---|---|---|
| **commands** (`[project.scripts]`) | `cli`, `imtvault` | the tools that everybody uses: `doc2tex`, `normalizebib`, `extractgll`, ... |
| **scripts** | `scripts/<group>/<name>.py`, run in a working directory | the press's tasks; older ones are plain scripts, newer ones are a few lines around a `main()` of the package (`downloadstats`, `generate_*`) |
| **binaries** | `packaging/build_binaries.py` builds one binary for every command and script | people without Python; `tests/test_packaging.py` makes sure that every one has a description |
| **web services** | `langsci.web`, installed by `deploy/install.sh` | authors on the internet |

A new tool is: its logic in the package (so that it can be tested), a script of a few lines, a row in `scripts/README.md`, a description in `build_binaries.py`, and, if it has heavy dependencies, an extra.

## What is deliberately not in the package

- `zenodostats.py` (it fills the Zenodo database on the server once a day and depends on the HTML of langsci-press.org): `notes/findings.md` F59.
- The CLDF conversions of the old web application (`eaf2cldf`, `flex2cldf`): placeholders in `web` until the package `eldpy` is converted; `eldpy` will then be a dependency of the `webapp` extra.
- The old code in `old/` (read-only reference).

## Rules for changing it

- Behaviour is preserved unless the maintainer decides otherwise; every difference is a numbered finding in `notes/findings.md`.
- Tests are offline and deterministic; the real corpus tests are opt-in (`pytest -m corpus`); network, `w2l`, `bwrap`, `git` and Apache are used where present and skipped otherwise.
- Data before code: when a rule is a fact about a book, it goes into a CSV, with a test, not into an `if`.
- Documentation changes with the code: the docs listed in `README.md` are part of the deliverable.
