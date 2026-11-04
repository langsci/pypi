# Handover: langsci refactoring

Read this first in a new session. Then `notes/findings.md` (status, findings F1-F24),
`new/docs/user-guide.md` (what the tools do) and `instructions/00..05_*.txt` (the original task).
`notes/strategy_latex_part.txt` is the old running log, kept for history.

State at the end of the last session (see `git log` for HEAD): working tree clean except the untracked
`old/langsci/catalog/`, `old/langsci/imtvault/`, `old/langsci_tests.py`, `old/wrapperscripts/`
(deliberately not committed: `old/wrapperscripts` is still 589 MB of data, 3,474 files, after the user deleted
part of the ProQuest xml files; 579 MB of it is `imports/inel/`, which the user said to **ignore**: INEL corpus data
(csv, exs, exb, xml), not part of the refactoring).

## 1. Task and rules

Turn the user's `langsci` code (`old/`) into one clean installable package in `new/`.

- `old/` is **read-only**. All work happens in `new/`. Behaviour is preserved unless the user said otherwise
  (`instructions/04_behavior_changes.txt`; later decisions are listed in section 4).
- Commit after each step, tests green. Never commit `old/` additions or `test_input/`.
- Ask before deleting anything that is not clearly yours.
- Layout: `new/src/langsci/{bib,latex,conversion,cli,...}`, `new/scripts/` (plain scripts, secondary tasks),
  `new/tests/`, `new/docs/user-guide.md`. Python >= 3.13. The package installs editable into `.venv`.
- No symlinks, no `sys.path` tricks, absolute imports only, no star imports.

## 2. What is done

| Part | State |
|---|---|
| Package `langsci` with `bib`, `latex`, `conversion`, `cli` | migrated, tested; `doc2tex` and `normalizebib` are console commands |
| Scripts `bibscripts/{deduplicate_bib,dezoterorize}`, `textools/{autoindex,fixindex,sanitylocal,sanitygit,LaTexAccents}` | in `new/scripts/`, listed in `new/scripts/README.md` |
| Tests | 126 default tests (a few seconds) + 3 opt-in corpus tests (129 in total; about 6 minutes for the whole corpus) |
| Phase 4.1 (unused imports) | done |
| Findings F1-F24 | see `notes/findings.md`; fixed ones are covered by tests |
| User guide | written, examples checked against the real tools |

Bib parsing (the last work item): `parsefields` in `new/src/langsci/bib/bibtools.py` accepts
`{...}` values, bare integers (`year = 1999,`) and, in `month` only, `jan`..`dec` (written as `{1}`..`{12}`).
A value in quotation marks is **not converted**: a message is printed and the record is copied unchanged.
Every other form (macros, `#`, stray braces, multi-line quotes, record without fields) is refused and the
record is copied unchanged. This was the user's explicit wish: be conservative, report, do not guess.
The real corpus contains many such records (3,673 quoted values in 30 files).

## 3. How to run things

```sh
cd /home/snordhoff/claude/langsci_refactor
.venv/bin/pip install -e "new/[test]"                      # once
.venv/bin/python -m pytest new/tests                        # default suite
LANGSCI_CORPUS_ODT_LIMIT=100000 .venv/bin/python -m pytest -o addopts="" new/tests   # everything, all 310 odt
LANGSCI_TARGET=old .venv-old/bin/python -m pytest -o addopts="" -m "not corpus" new/tests/characterization
.venv/bin/pyflakes new/src new/scripts                      # unused imports etc.
```

- Default `addopts` is `-m "not corpus"`. Corpus tests need `test_input/{bib,tex,odt}` (private, git-ignored)
  and `.venv-old`. The odt subset size is `LANGSCI_CORPUS_ODT_LIMIT` (default 30).
- **Pitfall: an installed `langsci` silently shadows `old/langsci`** (no `__init__.py` there). Always run the
  old code in `.venv-old`, which has no `langsci`; the test setup asserts this.
- **Pitfall: do not edit `new/src` while a corpus run is in progress.** The runner starts subprocesses that
  import the editable package; edits mid-run mix old and new code in one result.
- Golden files in `new/tests/characterization/golden/` come from the old code. A test whose behaviour changed on
  purpose is marked `_changed_in_new`, skipped for `LANGSCI_TARGET=old`, and its golden is regenerated from
  the new code after reviewing the diff. The last old-target run: 14 passed, 10 skipped.
- External programs: `w2l` (needed by `doc2tex` tests), `soffice` (docx/doc). Tests skip when missing.
  `sanitygit` needs the network and cannot be tested here.

## 4. Decisions made by the user (do not relitigate)

- **One distribution `langsci`** with optional extras (decided at the end of the last session).
- **No bibtex record is ever deleted.** Only text without a single `=` may go (`--restrict` is the exception
  because the user asks for it). Whatever cannot be handled is copied unchanged with a message.
- Be conservative with messy input: report, do not guess (also the long-term plan for plain-text references,
  `notes/strategy_latex_part.txt`, F21).
- `ziptex` stays (used on one server for Overleaf); directories are configurable.
- Backward compatibility is not an issue: Python >= 3.13.
- The web application is external (Pyramid) and will be refactored later: the names `convert`, `Document`,
  `ziptex`, `zipfn`, `WD`, `lspskeletond`, `wwwdir` in `convertertools` are treated as public API.
- `LaTexAccents.py` is copied from someone else's repository (Hayk Aleksanyan): keep it unmodified.
- w2l will eventually be replaced by pandoc; "good output" is not yet defined. Keep the converter behind `convert()`.
- Unicode surrogates from w2l: a valid pair becomes the real character, a lone half `UNICODESURROGATE<hex>`.
- Do not change `old/`.

## 5. What is not done

### 5.1 Migrate the PRESS / CLDF part (the main job)

Arrived after the LATEX part was finished; never migrated. Import graph (verified with an AST scan):

| Subpackage | Imports from the package | Third-party |
|---|---|---|
| `latex` | nothing | PIL |
| `bib` | `latex` | none |
| `conversion` | `bib` | none |
| `services` (`zenodo`, `webglottolog`, `analyzepaperhive`) | `latex.texpatterns` (star import in `zenodo`) | requests, bs4 |
| `catalog` (7 files) | nothing | bs4, langdetect, lxml, requests, sqlalchemy, yaml |
| `imtvault` (11 files, 13,163 lines, of which `wikidata_ids.py` 7,071, `misextractions.py` 1,903; `wikidata_exclude.py` and `philosophicalnonsense.py` are byte-identical, 1,520 lines each, so one is redundant: ask the user which name to keep) | `catalog.titlemapping`, `services.webglottolog`, `resources.lgrlist` | wptools, lxml, requests |

The dependency direction is one way (press -> latex). `langsci_tests.py` (old root) tests only `latex` and
`bib` (`from latex import ...`, `from bib import bibtools`).

Known problems in the unmigrated code:

- `imtvault/extractgll.py` and `interlinear.py` do `import LaTexAccents`, a file that lives in
  `scripts/textools/`, not in the package. It must move into the package. It is third-party code, so the place
  (for example `langsci/_vendor/`) and the licence note need the user's decision.
- `old/wrapperscripts/exports/ku_csv.py` imports `from langsci.langscipressorg_webcrawler` (missing `catalog.`): already broken.
- `services/zenodo.py`: `from langsci.latex.texpatterns import *` (finding F1 pattern).
- `old/wrapperscripts/zenodotools/registerzenodo.py` reads a `zenodo.token` from the current directory:
  never commit tokens.
- `old/wrapperscripts/bibscripts/*` are identical to `old/bibscripts/*` (already migrated).

`old/wrapperscripts/` (not yet looked at in detail): 18 Python scripts, 3,164 lines, plus data
(`imports/inel/`: 1,871 csv, 267 exs, 266 xml, 266 exb = 579 MB, **ignore** (user decision); `exports/`: 632 ProQuest
xml left of 1,538, 7 xlsx/xslx; `catalog.csv`). Re-count before relying on these numbers: the user is deleting data
files. Groups and their needs:

| Directory | Scripts | Imports / extra dependencies |
|---|---|---|
| `exports/` | `generate_catalog`, `generate_ebsco`, `generate_ku`, `generate_proquest` (792 lines), `generate_scopus`, `ku_csv` | `catalog.*`; openpyxl, xlrd, xlsxwriter, requests, yaml |
| `imports/` | `extract_degruyter` (519); the sibling directory `inel/` is data and out of scope | pymupdf / fitz |
| `omptools/` | `getforthcoming`, `proofreadingqueue`, `refubium`, `wikicite` | `catalog.langscipressorg_webcrawler`; bs4, requests |
| `proofreadingtools/` | `assignproofreaders`, `proofreadingdensity`, `proofreading_email` | `catalog.*`; matplotlib, numpy, pypdf, requests |
| `zenodotools/` | `registerzenodo` | `services.zenodo` |
| `bodtools/` | `bodxml2` | PyPDF2, yaml, imports `catalogmetadata` and `langscipressorg_webcrawler` without package path |
| `paperhivetools/` | (no `.py`) | |

Proposed steps (same method as for the LATEX part; each step one commit):

1. Write the inventory the workflow asks for (`notes/inventory.txt`, step 2 of `instructions/05_workflow.txt`)
   only as far as it is new: the table above is the result for the package; script-level details are open.
2. Add `.gitignore` entries for the data in `old/wrapperscripts` (at least `imports/inel/`, `exports/proquest/`, `*.xlsx`) before any `git add`.
3. Copy `catalog`, `services` into `new/src/langsci/`, absolute imports, raw-string fixes (AST-proven identical),
   replace the `zenodo` star import, add extras in `new/pyproject.toml` (for example `press` = bs4, requests,
   lxml, langdetect, sqlalchemy, pyyaml) and note them in the user guide.
4. Add a layering test (AST scan): `latex`, `bib`, `conversion`, `resources` must not import
   `catalog`, `services`, `imtvault`.
5. Characterization tests for what runs offline (`titlemapping`, `validation`, `catalogmetadata`, `onixtemplates`);
   the crawler and `zenodo` need the network or credentials: smoke import only, say so.
6. Migrate `imtvault`; decide first whether the data modules (`wikidata_ids`, `wikidata_exclude`,
   `philosophicalnonsense`, `misextractions`) become data files (same question as `bibnouns`, Q8).
7. Move the `wrapperscripts` scripts into `new/scripts/<group>/` and add them to `new/scripts/README.md`.
8. Move `langsci_tests.py` into `new/tests/` and make it pass (workflow step 8).
9. Final checks of `instructions/05_workflow.txt` step 9 (`find new -type l` empty, no `sys.path.insert` in `new/`, ...).

### 5.2 Phase 4 remainder (behaviour-preserving, one commit each)

- 4.2 `bibnouns` as data files (test: lists equal to the old ones, import time not worse).
- 4.3 dead code (for example the `WD` overwrite; check `ziptex` first).
- 4.4 type hints and docstrings on the public API (`normalize`, `Record`, `convert`, `Document`, `SanityDir`, ...).
- 4.5 split `Record.__init__` (235 lines, two modes) into named steps. Last, and only with the whole corpus
  green after every small step.

### 5.3 Open findings that need a user decision (they change output)

- F19: `getModtext` rule "remove marked up white space and punctuation" never matches (regex bug); fixing it changes `doc2tex` output.
- F20: `deduplicate_bib` keeps only the fields in `keepfields`; isbn, keywords, ... are dropped.
- F21: plain-text reference parsing is regex based and can garble data (long-term plan in `strategy_latex_part.txt`).
- F24: `asciify.py` dictionary key `'_'` appears twice with different values (lines 51, 79); not looked at.
- Cosmetic: pyflakes also reports `indextools.py:41` (unused local `m`), `bibpatterns.py:34` (f-string without
  placeholders), `bibpatterns.py:86` (unused `format` argument `pages`). Not touched.

### 5.4 Other

- Pandoc replacing w2l: first define "good output" with the user.
- `doc2tex --help` raises `ValueError` as the old script did (the first argument must be a file name).
- The user guide says "Known limitations" and "Tests"; update both when the press code lands.

## 6. Working style that the user expects

- Terse, evidence first. Run the thing you changed; do not claim what was not run.
- Report differences between old and new; do not silently change behaviour.
- When the user interrupts with a new instruction, it supersedes the plan; finish or park the current edit cleanly.
