# Findings: refactoring of the LaTeX part of `langsci`

Consolidated status. Supersedes the running log in `strategy_latex_part.txt`, which is kept for history.
Scope: what is in `old/` and was analysed: `langsci/{bib,latex,conversion}` and the scripts
`bibscripts/*`, `textools/*`. The directories `old/langsci/catalog/`, `old/langsci/imtvault/`,
`old/langsci_tests.py` and `old/wrapperscripts/` arrived later; their import structure is mapped (see
`notes/handover.md`), their code is **not** migrated yet (PRESS / CLDF part).

## 1. Result so far

| Goal (`instructions/01_goal.txt`) | State |
|---|---|
| Installable package instead of symlinks | Done. `new/src/langsci`, `pip install -e new/`, `find new -type l` is empty, no `sys.path` tricks. |
| One copy of each module | Done for `bib`, `latex`, `conversion`, `catalog`, `services`, `resources`, `imtvault`. |
| Central tasks as commands | Done: `doc2tex`, `normalizebib` (`langsci.cli.*:main`). |
| Secondary scripts | Done: `new/scripts/{bibscripts,textools}` and the press scripts + `README.md`; no star imports, no `sys.path` hacks. |
| Behaviour preserved | Yes, except the intentional changes in section 3. Verified by golden tests made from the old code, by the corpus tests and by differential runs (section 5). |
| One package or several | **Decided: one distribution `langsci`** with optional extras (user decision). |
| `langsci_tests.py` to `new/tests` | Done: `tests/test_legacy_langsci_tests.py`; the assertion-free `TestSanity` is dropped, 6 cases are an expected failure (F40, same in the old code). |

Python is required to be 3.13 or newer. Pillow (`sanity` extra) and GitPython (`git` extra) are optional.

## 2. Findings

Legend: **fixed** = changed in `new/` and covered by tests; **kept** = behaviour deliberately unchanged;
**open** = known, not changed.

| ID | Finding | State |
|---|---|---|
| F1 | Scripts used `from langsci.bib.bibtools import *` and relied on names leaking from it (`sys`, `re`, `bibpatterns`). | fixed: explicit imports. |
| F2 | `Record` has two modes behind one constructor: `bibtexformat=True` (clean a BibTeX record) and `False` (parse a plain-text reference, used by `doc2tex`). High-risk 235-line `__init__`. | kept; covered by golden and unit tests. |
| F3 | 118 invalid-escape warnings (non-raw regex strings; Python 3.12+ warns, later errors). | fixed by script; every file's AST is identical before/after. |
| F4 | Scripts are top-level code bound to the current directory (`chapters/*tex`, `sorted.bib`, ...). | kept (central ones are wrapped in `main()`). |
| F5 | Mutable default arguments and global state (`bibtools.keys`, `indextools.ignoredic`). | fixed (see F11-F14 and section 3). |
| F6 | `convert()`: `os.chdir`, `os.system` with f-string paths, `str.replace("odt","tex")` on the whole path, dead `WD` assignment. | fixed. |
| F7 | `bib/bibnouns.py` is 14,000 lines of data in code; `bib/newbibnouns.txt` is referenced by nothing. | open (question Q8: data files?); `newbibnouns.txt` was not copied. |
| F8 | Hygiene: empty `langscibibtex.py`, dangling symlink, stale `__pycache__`, no `.gitignore`. | fixed (file removed in `new/`, symlink ignored, `old/` untouched). |
| F9 | `LaTexAccents.py` is third-party code (Hayk Aleksanyan), imported by nothing. | kept unmodified in `new/scripts/textools/`. |
| F10 | No tests, no docs. | fixed: 126 default tests + 3 opt-in corpus tests; this guide. |
| F11 | `normalize()` copied the first record of a file unchanged (treated as preamble). | fixed. |
| F12 | Records without author and editor crashed `normalizebib` (`KeyError`); 69 of 266 corpus files failed. | fixed: all 266 process. |
| F13 | `deduplicate_bib` printed only the last record per author/year, `@@type` for the first; skipped records vanished; merging compared the wrong dict key (`get("field")`). | fixed (see section 3). |
| F14 | `--restrict` dropped cited records whose key had been renamed. | fixed: the former key in `ids` counts. |
| F15 | Five sanity rules could never fire (`\footnote`, section without `\label`, nested tabular, `\textipa`, bib `number`); the `\label` pattern was an invalid regex escape. | fixed. |
| F16 | `convert()` output depended on `PYTHONHASHSEED` (IPA warning printed a set). | fixed: sorted. |
| F17 | Unicode surrogates: `getModtext` turned each half of a w2l surrogate pair (`[D83D?][DE00?]`) into a lone surrogate via `unicode_escape`; `doc2tex` then aborted when writing. | fixed at the root: pairs become the real character, a lone half becomes `UNICODESURROGATE<hex>`. |
| F18 | w2l fails on some odt structures (OLE objects, indexes; Java `URISyntaxException`). | kept; not a regression, old and new fail alike. |
| F19 | `getModtext`: the rule "remove marked up white space and punctuation" never matches (the pattern is a normal string, so `\t` is a TAB) and its replacement `"\2"` is the character U+0002. | **open**; fixing it changes `doc2tex` output. |
| F20 | `deduplicate_bib` keeps only the fields in its `keepfields` list; all other fields (isbn, keywords, ...) are dropped from the output. By design, but it is data loss. | **open**. |
| F21 | `Record(text)` for plain-text references is regex based; a loose pattern can garble data. | **open**, see section 6. |
| F22 | Bib field values: the old parser only understood `{...}` values; quoted values (`author = "X"`), bare integers and month macros garbled the record. | fixed: `parsefields` accepts `{...}`, bare integers (`year = 1999,`) and, in `month`, `jan`..`dec` (written as `{1}`..`{12}`); a value in quotation marks is reported and the record is kept unchanged. Anything else is refused and kept verbatim. |
| F23 | `checkmonths` flagged `month = {3}` as incorrect (`int("{3}")`). | fixed. |
| F24 | `asciify.py`: pyflakes reports the dict key `'_'` twice with different values (lines 51, 79). | **open**, not looked at. |
| F25 | `catalog/onixtemplates.py` cannot be imported: `proquest_template` is an f-string over names that do not exist at module level (`NameError: today`). Nothing imports it; `generate_proquest.py` has its own copy. | not migrated (ONIX is deprioritized by the maintainer). |
| F26 | `langscipressorg_webcrawler.get_wiki_citation` used undefined names (`citeinfo`, `book_ID`, ...): always `NameError`. `wrapperscripts/omptools/wikicite.py` has the working version inline. | removed in `new/`. |
| F27 | `get_ISBN_digital/softcover/hardcover(soup, drophyphens=...)` ignore the argument (always `True`). | open, kept. |
| F28 | `titlemapping`: the titles "Einführung in die grammatische Beschreibung des Deutschen" and "Analyzing meaning" belong to two IDs each; `title_to_ID` returns the last one. IDs 157, 195, 255 are listed under several categories of `booklist`. | open, data question. |
| F29 | `catalogmetadata.ONE_LANGUAGE_BOOKS[483]` has an empty ISO code and the name `'Celtic '`. `imtvaultconstants.ONE_LANGUAGE_BOOKS` (23 entries) and `SUPERSEDED` (7 IDs) are stale second copies of the data in `catalogmetadata` (61 entries; 18 IDs); entries in both agree. | open: `imtvault` should import the `catalog` tables once the maintainer confirms. |
| F30 | `imtvault.extractgll` cannot run: `gll(..., parent_entities=True)` is not a parameter (`extract_parent_entities`), `thisgll.book_ID` does not exist (`gll` sets `doc_ID`), the language *name* from `\ili{}` is passed as `glottocode`, the abbreviations read from `abbreviations.tex` are never passed on, after a `UnicodeDecodeError` the previous file's text is used. `integrate_entities.py` expects `book_ID` in the JSON. The JSON specification for the Lucene import is not in the repository. | **open, blocked**: needs the specification of the JSON. |
| F31 | `named_entities.get_title` called `wptools` which was never imported; the bare `except` hid the `NameError`, so an uncached ID always got the label `None` (and the `None` was cached). `get_parent_entities`: `parent not in entities` compares an ID with a list of dicts, so it is always true; the default exclusion list is `misextractions`. | kept (explicit, documented in the code); open. |
| F32 | `wikidatagraph` imported `nonsense` from `philosophicalnonsense.py`, a name that file does not define (`excludelist`): `ImportError`. | fixed: uses `wikidata_exclude.excludelist`; `philosophicalnonsense.py` (byte-identical copy) is not migrated. |
| F33 | `wikidata_ids` has 7,069 entries but 2,949 distinct IDs; `misextractions` 1,897 / 1,553; `wikidata_exclude` 1,518 / 1,500. The crawl does not skip an ID that was already crawled earlier in the same initial list. | open (duplicate network requests). |
| F34 | `imtvault` module code read `g2.json`, `entitiestitles.json`, `closure.csv` from the working directory **on import**. | fixed: read on first use. |
| F35 | `transitiveclosure`: an unknown loop stopped the run with `0/0` (`ZeroDivisionError`). | an `OntologyLoopError` naming the loop; same behaviour otherwise (checked against the old code on 300 random trees). |
| F36 | `interlinear.striptex`: `re.sub(r"\footnote{...}")` read `\f` as form feed; footnotes were never removed. | fixed (same class as F15). |
| F37 | `omp2yaml.py` opens a MySQL connection with user and password at import time. | stays in `old/` (maintainer); never copy the credentials into `new/`. |
| F38 | `LaTexAccents.py` (third-party, unmodified) has invalid escape sequences (`SyntaxWarning`; a `SyntaxError` in a future Python); it has no licence header. | open; the file now lives in `langsci/_vendor/`. |
| F39 | `exports/generate_ku.py` imports `get_download_url` from the crawler; no such function exists. `exports/ku_csv.py` imported from `langsci.langscipressorg_webcrawler` (missing `catalog.`). | `generate_ku.py` not migrated (blocked: what `get_download_url` returned is unknown); `ku_csv.py` import fixed. |
| F40 | `Record("Bailey, Guy & Ross, Garry. 1988. ...")`: for plain-text references with two authors the second author is put into the key twice (`BaileyRossRoss1988`, with `BaileyRoss1988` in `ids`). `Record.__init__` already appends the second creator, then `conform()` -> `adaptkey()` appends it again. Same in the old code; the old `langsci_tests.py` (written before `adaptkey`) fails on it. Affects `doc2tex` and the web application. | **open**; fixing changes keys in the output. The 6 cases are an `expectedFailure` test in `tests/test_legacy_langsci_tests.py`. |

## 3. Intentional behaviour changes (old -> new)

For users of the old scripts and for the web application:

1. **No record is ever deleted** (rule from the maintainer). Only text without any `=` is dropped.
   `normalizebib` and `deduplicate_bib` keep records they cannot parse and non-entry records (`@string`,
   `@comment`, `@preamble`) verbatim. `--restrict` still removes uncited records, because the user asks for it.
2. `normalizebib` now normalizes the first record and processes records without author/editor.
3. `--restrict` matches the cited key against the current key **and** the former keys in `ids`.
4. Duplicate keys are reported per file (they never were).
5. `deduplicate_bib` prints every record. When duplicates are merged, the first record keeps its key and
   type, each other field takes the longer value, and the key of the dropped record (plus its `ids`) goes
   into `ids`. `ids` is now also kept for records that are not merged.
6. Sanity: five rules now fire (F15). The file lists that `SanityDir` printed are gone.
7. `fixindex`/`indextools`: an unparsable index line is kept and a warning is written to stdout (it was dropped);
   each conversion is announced once per file, not once per process.
8. `doc2tex` / `convert()`: surrogates (F17); the IPA warning is sorted; the process working directory
   is no longer changed; odt and tex files are found next to the input / in `tmpdir`; paths with quotes,
   spaces or `$` work.
9. `Document.ziptex(skeletondir, outdir, workdir)`: the directories are configurable (defaults are the old
   server paths); no `os.chdir`.
10. Bib field values (F22): quoted values are reported and the record is kept unchanged; bare integers and
    month macros are accepted; `month` is written as a number. `sanitylocal` prints `N possible errors found`
    with a space (it was `Npossible`).
11. Press code (2026-11-05): `imtvault` reads its cache files on first use, not on import; `wikidatagraph` uses
    `wikidata_exclude.excludelist` (F32); an unknown ontology loop raises `OntologyLoopError` (F35); footnotes are removed
    in `interlinear.striptex` (F36); `named_entities.get_title` no longer pretends to query Wikidata (F31);
    `get_wiki_citation` is gone (F26); `ku_csv.py` import fixed (F39). `onixtemplates`, `generate_ku`, `generate_proquest`,
    `generate_scopus`, `omp2yaml` and `imports/` are not migrated.

## 4. Open items and decisions

- **F19, F20, F21, F24** above.
- **One package: decided** (one distribution `langsci`, extras for the heavy dependencies). Still to do:
  migrate `catalog`, `services`, `imtvault`, the press scripts; see `notes/handover.md`.
- **Phase 4**: 4.1 (unused imports) done; open: `bibnouns` as data files (Q8), dead code, type hints,
  splitting `Record.__init__`.
- **Pandoc** is to replace w2l in the long run; "good output" has to be defined first. The tests are written
  so that the converter sits behind `convert()`.
- **soffice** only matters for docx/doc; it works in the current environment.
- `old/` has not been modified (asked before deleting anything: nothing was deleted).

## 5. How the results were verified

- **Golden tests** (`new/tests/characterization`): outputs of the *old* code on invented and real inputs.
  Tests whose behaviour changed on purpose are skipped for the old code and their goldens were regenerated
  from the new code after reviewing the diff.
- **Old code really means old code**: `old/langsci` has no `__init__.py`, so an installed `langsci` shadows it
  silently. Run the old target in `.venv-old` (a venv without `langsci`); the test setup asserts this.
- **Corpus tests** (`pytest -m corpus`, data in `test_input/`, not in git): 266 bib files (all process, no
  record lost), 1,804 tex files (new sanity report = old report + the five fixed rules), odt subset (30 files)
  identical old vs new apart from the IPA warning order. Set `PYTHONHASHSEED=0` when comparing runs.
- **Sanity rules**: one flagged and one clean example per rule (55 rules: 38 for tex, 17 for bib); a completeness test fails when a
  rule is added without examples.

## 6. Long term: plain-text references to BibTeX

Constraint: users deliver wild input, permissiveness garbles data, and the code must stay manageable.
Decision: keep the regex cascade in `bibpatterns.py`; reject rather than guess (unmatched text stays text, as
today). Cheap guards if wanted later: (1) plausibility check of a parse (year range, ascending pages, author
and title present); (2) token accounting (the fields must account for the input tokens); (3) a labeled gold
set as tests, not code (garbled output = failure, rejection = allowed). Not now: style grammars, external
taggers, Crossref lookup, LLMs. Keep the contract `Record(text).bibstring` so a backend could replace it.
Check first whether `\textit{}` from w2l survives into the reference block (italics mark titles).
