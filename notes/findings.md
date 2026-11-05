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

Python is required to be 3.11 or newer (was 3.13; relaxed 2026-11-05, tested on 3.11, 3.12, 3.13). Pillow (`sanity` extra) and GitPython (`git` extra) are optional.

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
| F29 | `catalogmetadata.ONE_LANGUAGE_BOOKS[483]` had an empty ISO code and the name `'Celtic '`. `imtvaultconstants` had stale copies of `ONE_LANGUAGE_BOOKS` (23 entries; 287 was a typo for 297), `SUPERSEDED` (7 IDs) and the metalanguage lists. | fixed: one place, `catalog/data/books.csv` (`langsci.catalog.books`); 483 has no ISO code (family level glottocode). |
| F30 | `imtvault.extractgll` could not run: wrong kwarg `parent_entities`, `thisgll.book_ID` did not exist (`gll` sets `doc_ID`), the language *name* from `\ili{}` was passed as `glottocode`, the abbreviations from `abbreviations.tex` were never passed on, after a `UnicodeDecodeError` the previous file's text was used; `gll` lacked `ancestors`, `coords`, `countries`, `macroareas`, `rightsholder`. | fixed against the user's sample `tests/data/imtvault/cldfexampleslangsci98.json` (`imtvault/schema.py`, golden round trip over all 196 examples); `rightsholder` comes from `rightsholders.csv`. Remainder: F42. |
| F31 | `named_entities.get_title` called `wptools` which was never imported; the bare `except` hid the `NameError`, so an uncached ID always got the label `None` (and the `None` was cached). `get_parent_entities`: `parent not in entities` compares an ID with a list of dicts, so it is always true; the default exclusion list is `misextractions`. | kept (explicit, documented in the code); open. |
| F32 | `wikidatagraph` imported `nonsense` from `philosophicalnonsense.py`, a name that file does not define (`excludelist`): `ImportError`. | fixed: uses `wikidata_exclude.excludelist`; `philosophicalnonsense.py` (byte-identical copy) is not migrated. |
| F33 | `wikidata_ids` has 7,069 entries but 2,949 distinct IDs; `misextractions` 1,897 / 1,553; `wikidata_exclude` 1,518 / 1,500. The crawl does not skip an ID that was already crawled earlier in the same initial list. | open (duplicate network requests). |
| F34 | `imtvault` module code read `g2.json`, `entitiestitles.json`, `closure.csv` from the working directory **on import**. | fixed: read on first use. |
| F35 | `transitiveclosure`: an unknown loop stopped the run with `0/0` (`ZeroDivisionError`). | an `OntologyLoopError` naming the loop; same behaviour otherwise (checked against the old code on 300 random trees). |
| F36 | `interlinear.striptex`: `re.sub(r"\footnote{...}")` read `\f` as form feed; footnotes were never removed. | fixed (same class as F15). |
| F37 | `omp2yaml.py` opens a MySQL connection with user and password at import time. | stays in `old/` (maintainer); never copy the credentials into `new/`. |
| F38 | `LaTexAccents.py` (third-party, unmodified) has invalid escape sequences (`SyntaxWarning`; a `SyntaxError` in a future Python); it has no licence header. | open; the file now lives in `langsci/_vendor/`. |
| F39 | `exports/generate_ku.py` imports `get_download_url` from the crawler; no such function exists. `exports/ku_csv.py` imported from `langsci.langscipressorg_webcrawler` (missing `catalog.`). | fixed: `generate_ku.py` is rewritten on `BookRecord` (the column holds the open-access PDF URL, see F47); `ku_csv.py` is replaced by `generate_ku.py --format csv`. |
| F40 | `Record("Bailey, Guy & Ross, Garry. 1988. ...")`: for plain-text references with two authors the second author was put into the key twice (`BaileyRossRoss1988`, with `BaileyRoss1988` in `ids`): `Record.__init__` appended the second creator, then `conform()` -> `adaptkey()` did it again. Same in the old code. | fixed (maintainer: `BaileyRoss1988` is correct): `adaptkey` skips keys that were built from the text; no `ids` entry. Goldens `lib_record_plain_real.json` and `real_doc2tex.*` regenerated after reviewing the diff (only the doubled names and the debug prints disappeared). |
| F41 | `resources/macroareas.py` (country -> Glottolog macroarea): `KE` (Kenya) is "Eurasia"; `CR` (Costa Rica) and `CU` (Cuba) are "South America" (Glottolog: Africa / North America). The user's sample JSON (Ik, KE+UG) has `['Eurasia','Africa']`, i.e. it was produced with this table, and the golden test keeps it. | **open**: needs the maintainer's decision (fixing changes exported data). |
| F42 | Sample JSON: `abbrkey` is `{}` for 2 examples and misses `ACC` in `(he:ACC)` for a third; the rule behind this is unknown. The 10-hex part of `ID` is not reproducible for the 145 sample examples whose source words are non-ASCII (hash input unknown; only the 51 ASCII ones match). | open. |
| F43 | Plausibility check against the book pages (read by hand, 2026-11-05): 141 is the first edition of 297 (both "The Verb in Nyakyusa"; now both one-language books, 141 -> 297); 287 -> 380 (page: "a new version is at 380"); 109 -> 513; 251 -> 410; 382 is a book about Italian written in English, its ISO code `deu` was wrong (now `ita`); 472 "Papua Malay" is spelled "Papuan Malay" like book 78 (same glottocode). Books 241, 350, 358, 376, 387 are marked superseded in the old table but their pages name no successor. | applied in `books.csv` (notes column); the five unconfirmed ones are open. |
| F44 | `catalogmetadata.ROMANCE` was not used anywhere and its purpose was undocumented (it had duplicates). **Deleted** (user, 2026-11-05): it was made at the request of FID Romanistik, who never asked for the data again. | fixed. |
| F45 | The old KU, ProQuest, Scopus and EBSCO scripts looked up `METALANGUAGE.get(book_ID)` with a string ID, so the metalanguage was always `eng`; `bodxml2.py` too. Also: KU cover URL contained a literal `{ID}`, collection name hardcoded to the year, authors joined by `&`; `ku_csv.py` BISAC typo `LAN9000`; `generate_proquest` hardcoded `CollectionSequenceNumber` 9; `generate_catalog --chapters` header lacked the chapter columns; the old "ONIX 2.1" output was the 3.0 structure under the 2.1 namespace, the `onix3` variant mixed upper and lower case tags, scopus had a malformed `ProductForm` and `Date`. | fixed in `langsci.catalog.export` (record + schema-ordered builders). |
| F46 | VLB template (`vlb-onix-langsci.xml`): product form BB (hardback, 18x24.5 cm) but the identifier is the digital ISBN. Probably a bug; kept as in the user's file. | open, user decision. |
| F47 | Series number, PDF URL, page count, ORCID and edition number are not provided by the crawler functions (the "Cite as" block has no series number in the current layout). The KU "Link to download title" file name cannot be derived reliably (`Kašćelan` stays Unicode, `Feldmüller` becomes `Feldmueller`, 3+ authors `EtAl`), so `BookRecord.pdf_url` is filled by the CSV source only. | open. |
| F48 | langsci-press.org HTML is unstable (user): no parser was written against the current layout, no page was saved as fixture; the crawler remains cite-as based and is tested only on a synthetic page. | by decision. |
| F49 | The ONIX written so far was never validated and was NOT valid. 3.0 (ProQuest, Scopus): no namespace (the XSD requires it); `EpubLicense` without the required `EpubLicenseName`. 2.1: `CopyrightStatement` without `CopyrightOwner`; `dateformat` on `PublicationDate`, which the DTD does not declare. VLB 3.1 short: no namespace; reference tag names for the licence inside the short document and at the wrong place; `d103` (TextFormat as element) does not exist; missing `x427`; `UnpricedItemType` must be `j192`. Also deprecated: `AudienceCode` (now `Audience`), `DateFormat` element (now the `dateformat` attribute). | fixed; validated with the Issue 75 XSDs (3.0, 3.1) and the 2.1 DTD, `tests/test_onix_validity.py`. |
| F50 | Not verifiable by schema: ONIX 2.1 `TextTypeCode` 47 (open access statement), cover `FeatureValue` D503 (PNG; OMP may serve JPEG), the creators as `CopyrightOwner` in 2.1 (the DTD only requires some owner), sender/publisher ID type 05 with `978-3-98554` (from the old files). | open: ask ProQuest/Scopus/VLB for their specifications (the maintainer has none). |
| F51 | libxml2 cannot validate against the ONIX 2.1 DTD ("content model not deterministic"); `onixvalidate` uses the JDK for 2.1. Line numbers of 2.1 errors refer to the re-serialized message. | by design. |
| F52 | The old web app (Pyramid) ran converters inside the request, without timeouts or size limits for the work, kept every upload and every public zip forever, put the Overleaf token into URLs, logs and the clone's `.git/config`, cloned on `GET`, used `os.chdir` under threads, and followed symlinks in cloned repositories (a link named `main.tex` shows any readable file in the error excerpts). 12 items with fixes: `notes/webapp_review.md`. | fixed in `langsci.web` (worker subprocess, limits, sandbox, POST, token via `GIT_ASKPASS`, symlinks stripped). |
| F53 | The old `/doc2bib`-style `normalizebib` page called `normalize(..., split_preamble=False)`: the `@` of a first record was doubled and a leading comment dropped. | `langsci.web` uses the default (as the command does). |
| F54 | `normalize` still prints debug lines from `adaptkey` into its output stream. Seen in the web page output of the old app. | open (not touched: output change). |
| F55 | The skeleton's `langscibook.cls` does not compile with TeX Live 2026 here: `\reserveinserts` is undefined (`etex.sty` is a no-op since the 2025 kernel), `scrpage2.sty` is gone, and the zip's `main.tex` used the modified fonts `*_B.otf/ttf` (`modfonts`). The fonts were removed from the packaged skeleton (user instruction) and `modfonts` dropped; the class then loads the TeX installation's Libertine/Arimo (the font section passes, compile stops later at `scrpage2`). | open: the class needs the maintainer's current version, or Overleaf's TeX Live (2025) is the target. Compile on Overleaf not tested. |
| F56 | `ISBNP` (`langsci.latex.texpatterns`) was `\\lsISBNdigital}{(.*)}`: it matched only the tail of `\renewcommand{\lsISBNdigital}{...}`, was greedy (on a line with more commands it captured them too) and did not know `\ISBNdigital{...}`. `registerzenodo` read `.search(...).group(1)` for every field and crashed with `AttributeError` when one was missing; it also matched `% \BookDOI{}` in comments. | fixed: both forms are read, `%` comments are removed first, a missing/empty/placeholder title, author, blurb, digital ISBN or book DOI stops the run (`MetadataError`, exit status 1) with a message that names each field and what to write (`tests/test_zenodo_metadata.py`; golden `lib_texpatterns.json` updated). `DOIP` is still greedy (fine with one command per line, which is assumed). |
| F57 | `langsci` on PyPI is the old package (latest 0.0.48; no `langsci.web`). `install.sh --from-pypi` would install it, and the web service could not start. The refactored package is 0.1.0 (higher, so pip will prefer it once published). | `install.sh` stops with a message if the installed release has no web service; open: publish 0.1.0 (`install.md`, "Publishing"). |
| F58 | The old application wrote into public directories of the production host: zips to `/var/www/wlport/<uuid>.zip` (`convertertools.wwwdir`) and, in the doc4tex views, tex files to `/var/www/html/overleaf/` (`views.py:213`); both were never cleaned up. Observed 2026-11-05 on www.langsci-press-gug.org (Apache 2.4.29 Ubuntu; `/` is the Ubuntu default page, `/doc2tex/` the old app): `/wlport/` and `/overleaf/` answer 404 over https (no directory listing); whether old files can still be fetched by name was not tested. | the new app writes nothing below the document root (zips are served by the app, 24 h); open: delete the old files on the production host when the new service replaces the old one. |
| F59 | `old/zenodostats.py` (it is the only valuable thing on the old server besides the web app; the maintainer runs it from a cron job **once a day**). **Decision (user, 2026-11-05): it stays on the server and is not part of the package**: no port, no tests, no binary (an in-package port was written and deleted). It depends on langsci-press.org serving the expected HTML, which it currently does not: checked 2026-11-05, the book pages link `https://doi.org/10.5281/zenodo.N` (book 134: only the book's own DOI), the script matches `https://zenodo.org/record/N`, so it finds no records. Defects seen in the versions that were in `old/`: the `INSERT` outside `if downloads > 0` (a zero record repeats the previous row; first record: `NameError`); in the shorter variant `if zenodoIDs is []` is never true, so **a row with 0 downloads is inserted for every book every day while no records are found** (it pollutes the history); only the first catalog page (25 books) is read; the zenodo.org figure is the second "All versions" cell (= API `unique_downloads`). Two variants exist in `old/` (they differ in the database path, the number of columns and how the figure is read): which one runs on the server is not known here. | open: the maintainer decides; when the server is rebuilt the script, its database and its crontab entry must be saved and restored (`new/docs/install.md`, "Replacing the old server"). |
| F60 | `old/downloadstats.py` ported to `langsci.downloads` (manual `new/docs/downloadstats.md`) together with its input `old/titlemapping.py` (now CSV data). The sample data show: the Zenodo database has the 6-column table of the first variant of `zenodostats` (book, year, month, day, chapter downloads, record; record -1 = book total), no day-28 rows in 2024_09 and 2024_10; the history table to use is `langscidownloads_2023.csv` (the two older tables differ in 2,000+ cells, e.g. editions not merged); OMP reports end with a book, not a trailer; the title `语言学奥林匹克竞赛` is not in the title data. **HPSG² (478) has the DOI of HPSG (259)**: its first non-zero Zenodo figure (18,121 in 2024_11) equals 259's cumulative figure of that month (the history of the record) and was counted twice: it is now subtracted (data file `zenodo_shared_records.csv`); from then on both books show the same monthly Zenodo figures. Defects of the old script that are fixed: the OMP report's last line was dropped (`[6:-1]`); the cut-off test `int(month[5:6]) < 12` also dropped 2023_12; unmatched titles went to book -1; the colour of a book in the plots depended on `hash()` (randomised per run); "last month" was the current calendar month; rule 2 (spreading the Zenodo history) spread over months before a book existed for editions younger than 2024. The two rules the script applies to repair figures (a cumulative number that goes down: half the previous month; the Zenodo history of 2024_01 spread over earlier months) are kept and documented. The old script has **no list of corrected figures** (`suspicious_IDs` was for debugging; confirmed by the user). | fixed/ported; 24 tests. Open: see handover 5.6. |
| F61 | In the new `titlemapping.py` the alias `A grammar of Ulwa (Papua New Guinea)` pointed to book 372, which had no title of its own in the list (rankings would have shown "book 372"). The title was added to `titles.csv` from the alias; **confirmed by the maintainer** ("A grammar of Ulwa (Papua New Guinea)": the parentheses belong to the title). `语言学奥林匹克竞赛` is book 598 (alias added). `title_to_ID` no longer prints "title ... not found" (callers get -1; `downloadstats` lists the unmatched titles itself); its test that pinned the printout is replaced. | fixed. |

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
    `get_wiki_citation` is gone (F26).
12. Keys of two-author plain-text references: `BaileyRoss1988`, not `BaileyRossRoss1988` (F40).
13. Per-book data (metalanguage, one-language books, editions, license) is in `catalog/data/books.csv`; the dicts
    `METALANGUAGE`, `ONE_LANGUAGE_BOOKS`, `SUPERSEDED`, `LICENSES` are gone. Default license string is `CC-BY 4.0` (the old
    scripts used `CC-BY`, `CC-BY  4.0` and `CC-BY 4.0`). Corrections from the site (F43).
14. Distributor exports (F45): metalanguage now really reaches EBSCO/KU/ONIX; ISO 639-3 is written as 639-2/B (`ger`,
    `fre`, `chi`) where the formats want it; KU authors `Last, First;`; ONIX 2.1 is a real 2.1 message; books without a digital
    ISBN are skipped and reported; PDF download is opt-in. The scripts take IDs and `--source crawler|toy|csv`.
15. `extractgll` output: one file per book (`langscijson/cldfexamples<provider><ID>.json`), IDs `<provider><doc_ID>-<hash>`,
    `rightsholder` from `rightsholders.csv`, parent entities opt-in (`--parents`), Glottolog errors are no longer swallowed (F30).
16. ONIX (2026-11-05): all generated files are schema-valid (F49). The ONIX engine is split into a tag dialect table, composite
    helpers, `Profile`s and tiny consumer modules (`onixtags`, `onixparts`, `onix`, `proquest`, `scopus`, `vlb`); 3.x files carry the
    ONIX namespace; `generate_ku` and `generate_distributors` select by publication year; `validate_onix` is new.

## 4. Open items and decisions

- **F19, F20, F21, F24, F27, F28, F31, F33, F38, F41-F47** above.
- **One package: decided** (one distribution `langsci`, extras for the heavy dependencies). `catalog`, `services`, `imtvault`,
  the press scripts and the distributor exports are migrated; see `notes/handover.md` for what is left.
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
