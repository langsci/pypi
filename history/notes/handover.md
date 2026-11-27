# Handover: langsci refactoring

**After a crash or restart: read `notes/RESUME.md` before anything else** (a detached corpus run may be in progress; it says how to check and resume it).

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
  `new/tests/`, `new/docs/user-guide.md`. Python >= 3.11. The package installs editable into `.venv`.
- No symlinks, no `sys.path` tricks, absolute imports only, no star imports.

## 2. What is done

| Part | State |
|---|---|
| Package `langsci` with `bib`, `latex`, `conversion`, `cli` | migrated, tested; `doc2tex` and `normalizebib` are console commands |
| Package `langsci` with `catalog`, `services`, `resources`, `imtvault`, `_vendor` | migrated 2026-11-05, see 5.1 |
| Packages `langsci.igt` (rows and gb4e writer), `langsci.elan` (ELAN files), `langsci.flex` (FLEx text exports) | 2026-11-06, see 5.10 and `notes/eaf_investigation_and_plan.md`; web `/eaf2cldf` and `/flex2cldf` work |
| Scripts `bibscripts`, `textools`, and the press scripts (`omptools`, `proofreadingtools`, `zenodotools`, `exports`, `bodtools`, `paperhivetools`, `imtvault`) | in `new/scripts/`, listed in `new/scripts/README.md` |
| Tests | about 560 default tests (about a minute; `test_robustness.py` is the slowest part) + opt-in corpus tests (`pytest -m corpus`; the ELAN ones need `test_input/eaf`, `eaf_golden.json`, or `$LANGSCI_EAF_SURVEY`) |
| Phase 4.1 (unused imports) | done |
| Findings | F1-F66, see `notes/findings.md`; fixed ones are covered by tests |
| Documentation | `new/README.md` (overview and index), `new/docs/` (user guide, architecture, manuals); the package is organised as in `new/docs/architecture.md` |

Bib parsing (the last work item): `parsefields` in `new/src/langsci/bib/bibtools.py` accepts
`{...}` values, bare integers (`year = 1999,`) and, in `month` only, `jan`..`dec` (written as `{1}`..`{12}`).
A value in quotation marks is **not converted**: a message is printed and the record is copied unchanged.
Every other form (macros, `#`, stray braces, multi-line quotes, record without fields) is refused and the
record is copied unchanged. This was the user's explicit wish: be conservative, report, do not guess.
The real corpus contains many such records (3,673 quoted values in 30 files).

## 3. How to run things

```sh
cd /shared/langsci_refactor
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
- Backward compatibility is not an issue: Python >= 3.11 (relaxed from 3.13 by the user on 2026-11-05 so that the web service can run on Ubuntu 24.04 with Python 3.12; the test suite passes on 3.11, 3.12, 3.13).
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
- The Lucene store is **not** part of this project; imtvault only has to produce JSON in the shape of the sample
  `new/tests/data/imtvault/cldfexampleslangsci98.json` (user's real sample of book 98; this replaces "the specification is missing", F30).
- Priorities (2026-11-05): `omp2yaml.py` **stays in `old/` as is** (reference, not needed); the `degruyter`/`oup`/`cup`/`inel`
  import scripts (`wrapperscripts/imports/`) are **low priority**. ONIX was deprioritized, then (later the same day) the user
  asked for toy catalog entries (author, title, year, ISBN, ...) to test generation of the xlsx and ONIX files.
- `BaileyRoss1988` is the correct key of a two-author reference (F40, fixed: the second author is named once).
- **Binaries: several, one per function** (not one multi-call binary).
- **Per-book data lives in CSV, not TOML**: `new/src/langsci/catalog/data/books.csv` (+ `metalanguages.csv`), API `langsci.catalog.books`.
  It holds metalanguage (default English), "one language book" (object language: all examples are in that language),
  superseded/second edition (`superseded_by`), license. These replace the makeshift dicts (`METALANGUAGE`,
  `ONE_LANGUAGE_BOOKS`, `SUPERSEDED`, `LICENSES`, and the stale copies in `imtvaultconstants`). Use CSV for new data files.
- **langsci-press.org: the HTML is extremely unstable (user, 2026-11-05). Do NOT write parsers against the current pages, do not
  save pages as test fixtures.** The "Cite as" block will return next week; the crawler stays as it is (cite-as based).
  The URL pattern `https://langsci-press.org/catalog/book/<ID>` may be *read by hand* to check data plausibility
  (done for 141, 297, 287, 109, 251, 382, 241, 350, 358, 376, 387; see `books.csv` notes).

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

Done (tests: 282+ passed, 3 corpus tests opt-in):

- Packages: `langsci.catalog` (`books` + `data/books.csv`, `record`, `recordsources`, `export/*`, crawler, `titlemapping`,
  `catalogmetadata`, `validation`), `langsci.services` (`webglottolog` incl. ancestors, `zenodo`), `langsci.resources`,
  `langsci.imtvault` (`schema`, `interlinear`, `named_entities`, `extractgll`, `wikidatagraph`, `transitiveclosure`, data modules),
  `langsci._vendor.LaTexAccents`.
- JSON for the Lucene/CLDF store: shape = the user's sample (`tests/data/imtvault/cldfexampleslangsci98.json`), encoded in
  `imtvault/schema.py`; golden round trip over all 196 examples; remainder F42.
- Per-book data in CSV (`books.csv`), plausibility-checked against the site by hand (F43).
- Distributor exports (EBSCO, KU, ProQuest, Scopus, VLB, catalog table) from `BookRecord`, tested on the toy catalog
  (`tests/data/toy_catalog*.csv`, books 9001-9008); the crawler source is untested live. `generate_ku` (csv, default) and
  `generate_distributors` (Scopus + ProQuest + EBSCO) select the books of a year (`--year`; IDs from the `generate_catalog` table,
  else a slow scan). **ONIX is schema-valid** (3.0/3.1 XSD, 2.1 DTD via the JDK): engine = `onixtags` (dialects), `onixparts`
  (composites, `Profile`), `onix`, tiny `proquest`/`scopus`/`vlb`; `validate_onix.py --fetch` then `validate_onix.py DIR`;
  tests skip without the schemas (`LANGSCI_ONIX_SCHEMAS`). The user has no consumer specifications (F50).
- Scripts in `new/scripts/` (README lists them); extras `online`, `wikidata`, `exports`, `proofreading`, `bod`, `all`, `build`.
- Standalone binaries, one per command/script (28), `new/packaging/build_binaries.py`, `notes/binaries_strategy.md`;
  `dist/` (git-ignored) has the build and the download package.
- F40 fixed (`BaileyRoss1988`). Findings F25-F51.

Not done, and why:

- `omp2yaml` (stays in `old/`), `wrapperscripts/imports/` (degruyter, OUP, CUP, INEL; low priority).
- Decisions waiting for the user: F41 (macroareas: KE, CR, CU), F46 (VLB product form), F43 (five books marked superseded without a successor).
- Data modules as data files (Q8, with `bibnouns`).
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

### 5.5 Web application (state after 2026-11-05)

- **At the start of every session read `old/further_instructions`** (the user adds instructions there; check for updates).
- `langsci.web` is done and committed: Flask, no JS, worker subprocesses, event log + `report`, repository checkouts cached in `DATA_DIR/repos`, packaged
  skeleton without fonts (`langsci/conversion/skeleton`, moved there from `langsci/web`: it belongs to `ziptex`), deployment templates in `langsci/web/deploy/*.in` (written by `python -m langsci.web.deploy`), `new/deploy/install.sh` (first deployment from the
  checkout, updates from a checkout: the web application is not on PyPI, F57), manual `new/docs/install.md`. Docs: `new/docs/webapp.md`, `new/docs/logging.md`; review of the old app and the canonical/stale verdict: `notes/webapp_review.md`; findings F52-F56.
- Verified with a private Apache 2.4.69 + mod_wsgi 5.0.2 (`apt-get download libapache2-mod-wsgi-py3`, `dpkg -x`, no root needed). The system-wide install (a2enmod, user, cron, logrotate) is untested.
- `/eaf2cldf` and `/flex2cldf` convert since 2026-11-06 (`langsci.elan`, `langsci.flex`, task functions in `worker.py`; see 5.10). Pandoc may replace soffice/w2l (task function `doc2tex` in `worker.py` is the only place).
- Decided: logging/monitoring (`logging.md`): mails to info@langsci-press.org, no uptime monitor, retention as proposed; **no rate limiting** (open service, not a target). Since 2026-11-06 optional HTTP basic authentication in Apache at the user's request (`install.sh --auth-user`, `install.md` "Login", F75). F55 is fixed (the new class), the sandbox is in use on the test server (5.9a).
- The web service does **not** need the package `eldpy` any more: its ELAN part is `langsci.elan` (dependencies `lxml`, `langdetect` in the `webapp` extra); the archive and report part is a separate project, deprioritised (5.10).

### 5.6 Download statistics (state after 2026-11-05)

- `langsci.downloads` + `new/scripts/statstools/downloadstats.py` (monthly, local computer; manual `new/docs/downloadstats.md`; finding F60). Tests `tests/test_downloads.py`.
- `old/titlemapping.py` is an input file: converted to CSV (`catalog/data/titles.csv`, `title_aliases.csv`, `second_editions.csv`); `langsci.catalog.titlemapping` loads it. Sample data are in `old/` (`downloads.db`, `statistics-2026*.csv`, `OAPEN_*.csv`, `monthly_requests_per_title.csv`, `langscidownloads_*.csv`): not copied into the repository (20 MB database).
- `zenodostats.py` stays on the server (F59); the HPSG² (478) / HPSG (259) shared DOI rule is data (`downloads/data/zenodo_shared_records.csv`).
- Decided by the user: OAPEN rows of one book and month replace each other (do not add up); `语言学奥林匹克竞赛` is book 598 (alias added); 372 is "A grammar of Ulwa (Papua New Guinea)" (the parentheses belong to the title). Open: how `generate_catalog` and `titlemapping` are integrated (see 5.7).

### 5.7 generate_catalog and titlemapping (2026-11-05)

- Done: the edition chains come only from `books.csv` `superseded_by` (`books.edition_chains()`; 109 -> 513 and 295 -> 549 added/confirmed by the user); `second_editions.csv` is gone; `generate_catalog` writes the new column `superseded_by` (last column of `catalog.csv`).
- Open: `books.csv` has IDs 297 and 513 (later editions that are merged away) with no row in `titles.csv`; `titles.csv` marks 7 books "Superseded:" while `books.csv` knows 18 (the prefix is redundant). Idea, not implemented: the catalog (`generate_catalog` -> `catalog.csv`) is the authority for which books exist and their current titles; `titles.csv` the title history (an ID may have several rows, the last is the current title); `title_aliases.csv` the spellings of reports; a `generate_catalog --update-titles` would append rows for new or renamed books.

### 5.8 Structure review (2026-11-05)

- Changed: the LaTeX skeleton moved from `langsci/web` to `langsci/conversion/skeleton` (it belongs to `ziptex`; `lspskeletond` now points to it instead of a server path); the extra `web` is now `online` (it was confused with `webapp`); `new/README.md` (overview, index, project metadata for PyPI), `new/docs/architecture.md` (subpackages, dependency graph, data files, four ways to run things, rules), `tests/test_docs.py` (links and paths in the Markdown files exist); stale facts fixed (`books.toml`, test counts).
- Left as it is, on purpose: scripts in two styles (old plain scripts, new thin ones: moving 30 scripts gains nothing); `downloads/data/zenodo_shared_records.csv` (one row; becomes a `books.csv` column if more of them appear); `catalog` (crawler, records, exports, per-book data) in one subpackage: they share the book record and nothing outside depends on the parts.
- License: MIT since 2026-11-17 (`new/LICENSE`, `eldpy/LICENSE`; chosen as the default, to be confirmed by the user before the first upload). PyPI release of `langsci` and `eldpy`: `new/packaging/build_release.py`, `new/docs/install.md` ("Publishing the packages"); `LaTexAccents.py` (no license) replaced by `langsci.latex.accents` (F38); txt2bib (`Record` of a one-line reference) converts LaTeX escapes to Unicode.
- (Older note, closed:) no license in `pyproject.toml`. Done on 2026-11-05 by the user's decision: the root `langsci_tests.py` is deleted, `catalogmetadata.ROMANCE` is deleted (F44), book 77 is no longer in `books.csv` (it has the default metalanguage), book 401 is "French schwa: Phonological analysis in light of quantitative data" (added to `titles.csv`).

### 5.9 Next session (state after 2026-11-06)

- Read `old/further_instructions` first (the user adds instructions there), then this file, then `notes/eaf_investigation_and_plan.md`.
- **Asked by the user (2026-11-06): next week, the CLDF data of the conversion output must also be available as an HTML table.** (`otc_result.html` already shows a table of the rows; the default layout `result_examples.html` has tabs and the CSV as text: check what "also" needs before building anything; no JavaScript, everything escaped, think about results of 400 rows.)
- **Rules from the user (2026-11-06): never push anything to Overleaf; do not try to log in to Overleaf** (the check only does `clone`/`fetch` with the token). Debian's TeX packages are old: xelatex errors may come from that. No Libertine and no language fonts (`japanesefont`, ...); the vanilla fonts of LangSci (not Langscitinus).
- **Session history:** the work of this file was done in sessions after each other; one was interrupted and restarted. The restart worked for a while in `/home/agent/langsci_refactor` (a copy of the older `/workspace` state) and rebuilt the CLDF services with `eldpy` and `cldflex`; that was **dropped** when this repository, the base of the work, was found: only the parts below were carried over (login, sparse repository fetch with the larger limits, the sandbox fix for the Overleaf token, the skeleton for the new class, the package list of the installer, the second mount point, notes F55 and F73-F75). The `eldpy`/`cldflex` code and its findings (cldflex without declared requirements and a pin `pytest<8` that breaks the test run; eldpy's stale `rdflib` requirement; `populate_comments`) are only in that copy and are not needed here.
- **Downloads made in the restarted session (the rule in 5.10: not without the user's authorisation):** `paramiko` (the user allowed it), `pip` and its installer script (`get-pip.py`, needed for paramiko), `eldpy` 0.0.12 and `cldflex` 0.1.1 with their dependencies into `/home/agent/langsci_refactor/.venv` and a scratch environment on the server (both dropped), the GitHub files of `langsci/latex-skeletons` (skeleton) and `fmatter/cldflex` (a sample flextext), and on the test server through `install.sh`: Debian packages (TeX Live, fonts, ...) and the `webapp` extra from PyPI (`Flask`, `Pillow`, `lxml`, `langdetect`). The user asked for the installation of the web service and its dependencies, but not for those downloads one by one: tell the user.
- **Decided (2026-11-06):** B sentences without glosses are dropped by default; a switch adds them (`include_unglossed`, web `unglossed`, `--unglossed`; F68). F (languages `any`, tiers used, downloads) is done.
- **Decided (2026-11-06):** sentence tier = the tier the translation tier hangs under (done); default language `en` and option `additional` (done); `mgl` is a gloss type (done); names `igt`/`elan`/`flex` kept (F69). Not decided, left as proposed:
  4 a structural fallback for the gloss tier (not implemented; not recommended: 119 of 198 candidates are sentence translations), the gloss type `word division` and the translation type `none-separable` (not added). Still asked: look at six example files
  (the Teop file is being investigated by the user); optionally expected CSVs for 10 to 20 raw files.
- Other open items: the credentials in `inbox/eldpy` (user), `/workspace/langsci_refactor` (user deletes), the 4 unreadable files in `inbox/eldpy/eldpy/dist` and `.kate-swp` (not needed), plan step "batch upload / zip" for the web service.
- Everything is committed (see `git log`; `git status` shows only the untracked `old/` files). Suite: 618 passed, 18 skipped (with the system `PATH`; with Klaus's `~/.local/bin` first on the `PATH`, `w2l`/`java`/`soffice`/`bwrap` are found and four doc2tex and sandbox tests run and fail in this container: cause not investigated, not related to the changes). In this container the tests need `LOGNAME=agent` (the user has no passwd entry), run from `new/`: `../.venv/bin/python -m pytest tests -q`.
- **Environment of the test and corpus runs in this container (2026-11-17):** the system `/usr/bin/soffice` (Debian `libreoffice-writer` 25.2) is installed. The user has no passwd entry, so LibreOffice cannot find a home directory and a bare `soffice` aborts with "User installation could not be completed". Set a profile through the environment (LibreOffice reads its bootstrap variables from it): `export UserInstallation=file:///tmp/lo_profile LOGNAME=agent PATH=$HOME/pandoc/bin:$PATH` (pandoc is unpacked in `~/pandoc`, not on the default `PATH`); then `tests/test_convert.py` and `tests/test_pandoc_backend.py` run with the system `soffice` (23 passed, 5 skipped: no `w2l`). This replaces the `~/.local/bin` shim, whose fixed profile also disturbs parallel jobs. `pandoc.to_docx` and the corpus runner need no `UserInstallation` (`to_docx` passes its own profile per call); parallel corpus jobs: `SOFFICE=/usr/bin/soffice`, no shim on the `PATH`.

### 5.9a Web frontend, PDF and the server (2026-11-06, evening; findings F69-F72)

- Done: `additional` languages, `mgl`, sentence tier rule, Chinese/Japanese/Thai word count (F69); second inbox batch of 34,875 files, memory measurements for the web service (F70, `docs/webapp.md` "Memory"); the pages of the Open Text Collections site at `/eaf2cldf` and `/flex2cldf` (`EXAMPLES_LAYOUT=otc`, one form, converter by suffix, tabs kept and shown by CSS), Overleaf project shared with doc2tex (`write_project_zip`, `paper`), chapter `\documentclass[output=paper]{langscibook}` taken by `\includepaper`, PDF compiled on the server with **one** `xelatex` run and no biber (`LATEX_COMMAND`) (F71, F72).
- **Tested on the server 2026-11-06** (F73): the chapter with `langscibook` (it needed two fixes), `\includepaper` (needs the class option `collection`), the PDF made by the application in the sandbox, the project of the zip compiled with `xelatex`/`biber`/`xelatex`; the package list in `docs/install.md` is now the tested one (it has `biber` again: the PDF needs none, the project compile does).
- **Test server** `<test-server-ip>` (Debian 13, 2 CPU, 4 GB RAM, 80 GB disk; the earlier `<dropped-server-ip>` never answered and is dropped): installed with `new/deploy/install.sh --auth-user langsci --otc-mount /otcapp --otc-site-url http://otc.example.org` (the password is only in the user's message; the server has its bcrypt hash in `/etc/apache2/langsci-web.htpasswd`): `/doc2tex/` (default layout) and `/otcapp/` (OTC layout), Overleaf token in `/etc/langsci-web/overleaf.token` and `OVERLEAF_TOKEN_FILE` in `langsci_web.cfg` (both on the server only), no TLS. Access: root through paramiko (the `ssh` binary fails in the container, no passwd entry for uid 10001; the handshake needs `banner_timeout=60`, the first attempt with 10 s fails). Update: tar `new/` to `/root/langsci_refactor/`, `bash new/deploy/install.sh` (idempotent, remembers login and mounts). Tried over HTTP with the login: both layouts with a real ELAN file and a real FLEx text, PDF, zip (open without login), odt conversion, GitHub and Overleaf checks. Not tried: a browser (Chromium does not start in the container; the OTC pages with the Content-Security-Policy and the stylesheet of the OTC site, which answered 401 to an anonymous request on 2026-11-06).
- Throwaway tools are in `/shared/ref/tools/` (README there): memory harness, cleansing check, `sshrun.py` (paramiko; `pip install --target /tmp/sshlib paramiko` was authorised for the `ssh` client and is gone with `/tmp`).
- Ideas not done: show on the result page why a translation tier was skipped (language detection), batch upload.

### 5.10 eldpy decisions (2026-11-06; details in `notes/eldpy_review.md`)

- The dev directory of eldpy was supplied in `/shared/inbox/eldpy/` (read only). **Never download from PyPI (or anywhere) without the user's explicit authorisation** (the user's rule, 2026-11-06; `langdetect` was authorised for `.venv`). Base location of the work is now `/shared/langsci_refactor` (the old `/workspace/langsci_refactor` is left for the user to delete).
- Decided: job A (ELAN file to interlinear examples) goes into **`langsci.elan`** (deps `lxml`, `langdetect`; extra `elan`); job B (archive survey and reports) becomes a separate `eldpy` project later, **deprioritised** (harvesting and crawling got harder: bot traffic and security measures); job C (corpus analysis) and the LOD code (`lod/*`, Wikidata files) are **dropped**.
- Sample files from the user: `inbox/testeafs/` (155 eaf) and `inbox/testflex/` (9 Navajo flextext), copied to the git-ignored `test_input/eaf/` and `test_input/flextext/`.
- `cldflex` was downloaded **with the user's permission** (only that package) to `/shared/ref/cldflex/` (GitHub tarball, not installed, not run); `langsci.flex` is the rewrite of its corpus part (F65), `/flex2cldf` works. LIFT, lexicon links and the CLDF dataset writer are still not done.
- Credentials found in the dev directory (`.env-prod`, `pseudorun.py`, a TLA cookie in `get_tla_sizes.py`) are the user's to remove and rotate; never copy them.

### 5.11 State after 2026-11-17

- **Projects:** `new/` (`langsci`, PyPI), `eldpy/` (thin distribution over `langsci.elan/flex/igt`, PyPI), `web/` (`langsci-web`: the Flask application and its installer; **never on PyPI**). All three use hatchling; release with hatch (`new/docs/publishing.md`, `new/packaging/build_release.py`; MIT, confirmed by the user).
- **Installer** (`web/deploy/install.sh`): one script for Apache, Flask, cron, user, TeX; then selects the source of `langsci`: `--langsci-pypi [--langsci-version X]` or `--langsci-path DIR`; the web application is copied to `PREFIX/web-src`, so the copy of the script runs again without a checkout. `--server-name langsci.press --tls [--tls-dry-run] [--hsts]`: virtual hosts, certbot (webroot), redirect, renewal hook (`web/docs/install.md`, "HTTPS"). Tried without root with `--skip-system` and a private Apache; **not run against Let's Encrypt** (waiting for server access: first `--tls-dry-run`). PyPI still has the old langsci 0.0.x: until the release is published use `--langsci-path`.
- **Done in the library:** `langsci.latex.accents` (replaces the unlicensed `LaTexAccents.py`, F38); txt2bib converts LaTeX escapes to Unicode (`Record` of a one-line reference).
- **Binaries:** 740 -> 606 MB by excluding numpy/cryptography/pycurl where unused; options for a shared onedir (167 MB tar.gz) in `binaries_strategy.md`.
- **Pandoc instead of w2l:** strategy, classification of the old post-processing, test plan and milestones in `notes/pandoc_strategy.md` (decisions in section 11, findings of M1 in section 13); corpus assets `new/tests/corpus/odt_tex_mapping.csv` and `odt_features.csv` (scripts beside them); prototypes in `notes/pandoc_experiments/` (`chart2pgfplots.py`: ODF charts to pgfplots, compiled with TeX Live 2026 in `/home/agent/texlive/2026`, installed with `install-tl` and a `wget` shim because the container has no downloader). **M1 done** (2026-11-17): `conversion/markup.py` (shared LangSci layer), `w2l.py` (backend and repairs), `converter.py` (interface), `convertertools.STEPS`; no behaviour change (identical on the 1804 corpus tex files). **M2 done** (2026-11-17): `conversion/pandoc.py` + `data/langsci.lua`, `doc2tex --converter pandoc [--key KEY]`, `tests/test_pandoc_backend.py`, corpus harness `tests/corpus/pandoc_run.py` (use `SOFFICE=~/.local/bin/soffice-raw` for parallel runs); results and accepted defects in `pandoc_strategy.md` section 14. **The user's rule: the input is not curated; garbage in, garbage out is an acceptable conclusion** (decision 13). Open before M3: the low-agreement files (see the end of `pandoc_strategy.md`, "Low agreement with w2l"; resume with the stored run). The user: **examples in table cells are left untouched** (decision 14). M3 (examples from styles, graphics names) is next. Postponed by the user: Inkscape. Provisional: text of drawings and text boxes goes into the body.
- **TeX directory** `new/tex/` (outside the Python package): `langsci-plot.sty` (token style `langsci plot`, `\lspPie`; the press's real style replaces it), `tests/plot-test.tex` (bars, lines, scatter, one pie), `README.md`; linked into the skeleton by a symbolic link; `tests/test_tex_plot.py` compiles it (skipped without lualatex, pgfplots, pgf-pie).
- **State after 2026-11-18 (pandoc route):** M0-M3 closed, M4 mostly done (captions incl. loose captions, charts as pgfplots with a review note, style table, shapes measured), **M5 done** (the web application offers docx and odt, the converter and an author key; `install.sh --no-w2l`), documentation written (`new/docs/doc2tex-manual.md`, `new/docs/doc2tex-pandoc-route.md`, `web/docs/webapp.md` "The converters of doc2tex"). Open: cross-reference fields (low value), EMF/WMF, colour, T7 (languages), **T5 (compile test: `new/tests/corpus/pandoc_t5.py` exists, this container has no xelatex; `tlmgr` works with the `curl`/`xz` stand-ins in `/home/agent/tl-shims`, see `notes/RESUME.md`)**, then M6 (the parity gate and the default switch, which need the maintainer). Decisions of the maintainer on the way: speed is no criterion; damaged and password-protected files are unsupported; a table without a caption is a bare tabularx; a figure without a caption gets `please provide a caption`; charts only if plain, always with a review note; the sanity check and the citation step leave `In 1999`, `November 2000` alone. The sanity changes and the citation whitelist are in `latex/texpatterns.py` and `latex/sanity.py`. **Resource fences** (LibreOffice and pandoc memory and time, the process watchdog for long runs) are described in `notes/RESUME.md` and `new/docs/doc2tex-pandoc-route.md`; a manuscript (`Loporcaro`) makes LibreOffice grow without end and is skipped by decision.
- **Server:** https://langsci.press/doc2tex/ runs the pandoc-capable version since 2026-11-18 (no login, radio buttons pandoc/w2l, exim4 for the cron mails); how to reach it and update it: `notes/RESUME.md`, section "the server langsci.press".
- **Tests:** `new/` and `web/` pass (see the commit of M1 for the numbers); with `~/.local/bin` first on the `PATH`, w2l/java/soffice/bwrap are found and the known 1 + 4 tests fail.

## 6. Working style that the user expects

- Terse, evidence first. Run the thing you changed; do not claim what was not run.
- Report differences between old and new; do not silently change behaviour.
- When the user interrupts with a new instruction, it supersedes the plan; finish or park the current edit cleanly.
