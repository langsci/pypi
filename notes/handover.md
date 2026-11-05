# Handover: langsci refactoring

Read this first in a new session. Then `notes/findings.md` (status, findings F1-F40),
`new/docs/user-guide.md` (what the tools do) and `instructions/00..05_*.txt` (the original task).
`notes/strategy_latex_part.txt` is the old running log, kept for history. `notes/binaries_strategy.md` is the plan for Linux binaries.

State at the end of the last session (see `git log` for HEAD): working tree clean except the untracked
`old/langsci/catalog/`, `old/langsci/imtvault/`, `old/langsci_tests.py`, `old/wrapperscripts/`
(deliberately not committed: `old/wrapperscripts` holds 589 MB of data, 579 MB of it `imports/inel/`, which the user said
to **ignore**: INEL corpus data, not part of the refactoring).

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
| Package `langsci` with `catalog`, `services`, `resources`, `imtvault`, `_vendor` | migrated 2026-11-05, see 5.1 |
| Scripts `bibscripts`, `textools`, and the press scripts (`omptools`, `proofreadingtools`, `zenodotools`, `exports`, `bodtools`, `paperhivetools`, `imtvault`) | in `new/scripts/`, listed in `new/scripts/README.md` |
| Tests | 186 default tests (about 14 s) + 3 opt-in corpus tests (about 6 minutes for the whole corpus) |
| Phase 4.1 (unused imports) | done |
| Findings F1-F40 | see `notes/findings.md`; fixed ones are covered by tests |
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
- `imtvault/philosophicalnonsense.py` is **not migrated** (byte-identical duplicate of `wikidata_exclude.py`; user: "can go"). `wikidata_exclude.py` is the kept name.
- `catalog` parses langsci-press.org. The site currently has a rendering problem and its HTML is not as expected:
  crawler tests must run on saved/fixture HTML, never against the live site, and a failing live crawl is not a regression.
- Binaries (Linux only is sufficient) are wanted for the `wrapperscripts` tools: strategy in `notes/binaries_strategy.md`.
- The Lucene store is **not** part of this project; imtvault only has to produce JSON in the specified shape (section 4a).
  **The specification itself is not in the repository**; ask the user for it before touching the JSON fields (F30).
- Priorities (2026-11-05): ONIX is **deprioritized** (`onixtemplates` not migrated, `generate_proquest` and other ONIX
  generators later); `omp2yaml.py` **stays in `old/` as is** (reference, not needed); the `degruyter`/`oup`/`cup`/`inel`
  import scripts (`wrapperscripts/imports/`) are **low priority**.

## 4a. Domain background (user, 2026-11-05): what the press code is for

Use this for every manual, docstring and guide section about `catalog`, `services` and `imtvault`.

- **catalog**: parses langsci-press.org (OMP-based site) into book metadata (`catalogmetadata`, `omp2yaml`, `titlemapping`,
  `validation`, ONIX templates). Exports for distributors (ProQuest, EBSCO, KU, Scopus, VLB) are built from it.
  The site currently renders incorrectly, so the HTML is not as the crawler expects.
- **imtvault** extracts all linguistic interlinear glossed examples from the books. The pipeline:
  1. extract examples (`extractgll`, `interlinear`);
  2. enrich them with entities from **GROBID/NERD** (returns Wikidata IDs) and with **Glottolog** (`services.webglottolog`);
  3. link the Wikidata IDs into a tailored representation of the Wikidata ontology (`wikidatagraph`, `transitiveclosure`):
     all nodes above a given ID are stored too (*instance of* and *subclass of*). The ontology contains **loops**; the code
     must catch them (a regression test with a cyclic graph is required);
  4. write JSON for import into a **Lucene store** (external, not in this repository; only the specified format counts).
- **Blacklist** = `imtvault/misextractions.py`: Wikidata IDs that must **never** be assigned to a linguistic example
  (NERD over-extracts items from American pop culture, sitcoms, radio stations, ...). `named_entities.get_entities` and
  `get_parent_entities` apply it. Any refactoring must keep it applied and testable.
  `wikidata_exclude.excludelist` is a different list (ontology classes the graph crawl in `wikidatagraph` does not follow upwards;
  inferred from the code, not confirmed by the user). `wikidata_ids` is the list of start IDs for the crawl.
- Data modules (`wikidata_ids`, `wikidata_exclude`, `misextractions`) are data, not code: candidates for data files (same
  question as `bibnouns`).

## 5. What is not done

### 5.1 PRESS / CLDF part: state after the 2026-11-05 session

Done (tests: 186 passed, 1 expected failure, 3 corpus tests opt-in):

- `langsci.catalog` (`catalogmetadata`, `langscipressorg_webcrawler`, `titlemapping`, `validation`), `langsci.services`
  (`webglottolog`, `zenodo`), `langsci.resources` (`lgrlist`, `macroareas`), `langsci.imtvault` (`imtvaultconstants`,
  `interlinear`, `named_entities`, `extractgll`, `wikidatagraph`, `transitiveclosure`, data: `misextractions`,
  `wikidata_exclude`, `wikidata_ids`), `langsci._vendor.LaTexAccents` (third-party, unmodified, moved from `scripts/textools`).
- Layering test (`tests/test_layering.py`), offline tests (`test_catalog.py`, `test_imtvault.py`: blacklist,
  NERD filtering, Wikidata crawl with a fake fetcher, closure and loops), `langsci_tests.py` ported to
  `tests/test_legacy_langsci_tests.py` (6 cases are an expected failure, F40).
- Scripts in `new/scripts/`: `omptools/*`, `proofreadingtools/*`, `zenodotools/registerzenodo`, `exports/{generate_catalog,generate_ebsco,ku_csv}`,
  `bodtools/bodxml2`, `paperhivetools/analyzepaperhive`, `imtvault/integrate_entities`. Only imports were fixed (verified by
  `pyflakes`, `py_compile`, `generate_catalog --help`, live runs of the Glottolog and Wikidata code; the crawler cannot
  be checked against the broken site).
- Extras in `pyproject.toml`: `web`, `wikidata`, `exports`, `proofreading`, `bod`. Findings F25-F40.
- Strategy for Linux binaries: `notes/binaries_strategy.md` (PyInstaller spike done for 3 binaries).

Not done, and why:

- **JSON for the Lucene store**: the specification is not in the repository; `extractgll` cannot run (F30). Ask the user
  for the specification, then fix `extractgll`/`interlinear`/`integrate_entities` against it and add a schema test.
- `exports/generate_ku.py` (needs `get_download_url`, F39), ONIX generators (`generate_proquest`, `generate_scopus`,
  `onixtemplates`; deprioritized), `omp2yaml` (stays in `old/`), `wrapperscripts/imports/` (low priority).
- Data modules as data files (Q8, with `bibnouns`); `imtvault` still has stale copies of `ONE_LANGUAGE_BOOKS` and
  `SUPERSEDED` (F29).
- `old/wrapperscripts/` data (579 MB INEL, ProQuest xml, xlsx) was never copied and is not in git (old additions stay untracked).
- Step 9 of `instructions/05_workflow.txt` (final checks) was not run as a whole.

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
- The user guide has a press section, limitations and tests updated for the press code (2026-11-05).

## 6. Working style that the user expects

- Terse, evidence first. Run the thing you changed; do not claim what was not run.
- Report differences between old and new; do not silently change behaviour.
- When the user interrupts with a new instruction, it supersedes the plan; finish or park the current edit cleanly.
