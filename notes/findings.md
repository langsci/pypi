# Findings: refactoring of the LaTeX part of `langsci`

Consolidated status. Supersedes the running log in `strategy_latex_part.txt`, which is kept for history.
Scope: what is in `old/` and was analysed: `langsci/{bib,latex,conversion}` and the scripts
`bibscripts/*`, `textools/*`. The directories `old/langsci/catalog/`, `old/langsci/imtvault/` and
`old/langsci_tests.py` arrived later and have **not** been analysed yet (PRESS / CLDF part).

## 1. Result so far

| Goal (`instructions/01_goal.txt`) | State |
|---|---|
| Installable package instead of symlinks | Done. `new/src/langsci`, `pip install -e new/`, `find new -type l` is empty, no `sys.path` tricks. |
| One copy of each module | Done for `bib`, `latex`, `conversion`. |
| Central tasks as commands | Done: `doc2tex`, `normalizebib` (`langsci.cli.*:main`). |
| Secondary scripts | Done: `new/scripts/{bibscripts,textools}` + `README.md`; no star imports, no `sys.path` hacks. |
| Behaviour preserved | Yes, except the intentional changes in section 3. Verified by golden tests made from the old code, by the corpus tests and by differential runs (section 5). |
| One package or several | Open. Needs the PRESS / CLDF code. Default stays one distribution with optional extras. |
| `langsci_tests.py` to `new/tests` | Not done (file only just arrived). |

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
| F10 | No tests, no docs. | fixed: 111 tests + opt-in corpus tests; this guide. |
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

## 4. Open items and decisions

- **F19, F20, F21** above.
- **One package or several**: wait for the analysis of `catalog/`, `imtvault/`, `langsci_tests.py`.
- **Phase 4 cleanup not done**: remove now-unused imports, type hints, `bibnouns` as data files (Q8),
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
