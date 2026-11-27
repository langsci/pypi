# langsci

Tools of Language Science Press for authoring and publishing open access books.

| Directory | What | PyPI |
|---|---|---|
| [`new/`](new/) | the package `langsci`: Word/OpenDocument to LaTeX (`doc2tex`), BibTeX normalising (`normalizebib`), the guideline checker, ELAN and FLEx readers, the catalog and distributor exports, download statistics, about 30 small scripts | `langsci` |
| [`eldpy/`](eldpy/) | `eldpy`, a thin distribution on top of `langsci[elan,flex]` under the old name | `eldpy` |
| [`web/`](web/) | the web services (`langsci-web`: doc2tex, sanity check, normalizebib, ELAN/FLEx to CLDF) with the installer for a server | not published |
| [`notes/`](notes/), [`instructions/`](instructions/) | working notes of the refactoring (start with `notes/handover.md`) and the original task | |
| [`old/`](old/) | the code as it was before the refactoring; the characterization tests in `new/tests` run against it (`new/tests/characterization/conftest.py`), plus the scripts of `old/wrapperscripts/imtvault` that are not ported yet | |

Start with [`new/README.md`](new/README.md). Publishing on PyPI: [`new/docs/publishing.md`](new/docs/publishing.md).

The layout of this repository before the refactoring (`langsci/langsci` for the library, `langsci/wrapperscripts` for the command line scripts) is in the git history up to commit `6e9adc8`.
