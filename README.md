# langsci

Tools for Language Science Press: converting Word/OpenDocument manuscripts to LaTeX, cleaning BibTeX, checking LaTeX sources against the
LangSci guidelines, and the press's own code (catalog and distributor exports, example extraction for CLDF, download statistics).

```sh
python -m venv .venv
.venv/bin/pip install -e ".[sanity,git]"     # from this directory; extras: see below
.venv/bin/doc2tex manuscript.docx             # pandoc (no Java); soffice only for odt/doc
.venv/bin/doc2tex --converter w2l manuscript.odt   # the former converter: w2l (Writer2LaTeX, Java), odt only
.venv/bin/normalizebib localbibliography.bib
```

Python 3.11 or newer. Without extras only the commands `doc2tex` and `normalizebib` and the BibTeX/LaTeX libraries work.

## What is where

| Part | Contents | Extra |
|---|---|---|
| `langsci.bib`, `langsci.latex`, `langsci.conversion`, `langsci.cli` | the core: BibTeX normalising, plain references to BibTeX, LaTeX helpers, the guideline checker, the docx/odt converter, the commands | `sanity` (Pillow) for the checker |
| `langsci.catalog` | the catalog of the press: books, per-book data (CSV), crawler, distributor exports (ONIX, KU, EBSCO, ...), title mapping | `online`, `exports`, `onix` |
| `langsci.services`, `langsci.imtvault`, `langsci.resources` | Zenodo and Glottolog, the interlinear examples for the Lucene/CLDF store, reference lists | `online`, `wikidata` |
| `langsci.downloads` | download statistics: add up the reports (OMP, OAPEN, Zenodo), plots and tables | `stats` |
| `scripts/` | about 30 small scripts of the press, one binary each (`packaging/build_binaries.py`) | see `scripts/README.md` |

## Documentation

| For | Read |
|---|---|
| using the commands, the library, the scripts | [docs/user-guide.md](docs/user-guide.md) |
| converting a manuscript with `doc2tex` (preparing the document, the markers, what is left to do) | [docs/doc2tex-manual.md](docs/doc2tex-manual.md) |
| how the pandoc converter is built (pipeline, filter, limits, tests) | [docs/doc2tex-pandoc-route.md](docs/doc2tex-pandoc-route.md) |
| how the package is organised, where data live, the rules for changing it | [docs/architecture.md](docs/architecture.md) |
| the download statistics (monthly report) | [docs/downloadstats.md](docs/downloadstats.md) |
| the web services (a separate project, `langsci-web`: what they do, installing them on a server, logs) | [web/README.md](web/README.md) |
| the ELAN/FLEx part under the name `eldpy` | [eldpy/README.md](eldpy/README.md) |
| the scripts and their extras | [scripts/README.md](scripts/README.md) |

The top directory is the package `langsci` (`pyproject.toml`, `src/`, `tests/`, `docs/`, `scripts/`, `packaging/`, `tex/`). `eldpy/` and `web/` are two more projects with their own `pyproject.toml` next to it. `history/` is the record of how the code got here (the old code, the findings and decisions of the refactoring): you do not need it to use or change the package; `history/notes/handover.md` is the start if you want it.

## Tests

```sh
.venv/bin/pip install -e ".[test]"
.venv/bin/python -m pytest tests -q          # offline, about a minute; real documents and the network are not needed
```

`w2l`, `bwrap` and `git` make a few more tests run; without them those tests are skipped. The ONIX validity tests need the EDItEUR schemas
(`LANGSCI_ONIX_SCHEMAS=/path`, or `validate_onix --fetch`).

## License

MIT, see `LICENSE`. Publishing on PyPI (`langsci` and `eldpy`, with hatch): [docs/publishing.md](docs/publishing.md).
