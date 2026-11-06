# The 6.6k ELAN files: investigation, attack plan, web plan (2026-11-06)

Everything below is **aggregate**: counts and tier-structure statistics, no text of the files. The numbers come from the tool `scripts/elantools/eafsurvey.py`
(`langsci.elan.survey`; it reproduces the table of section 3) and from throwaway scripts in `/tmp/eaf_survey/` for the tier statistics and the fuzzing (see 6).

## 1. The corpus

- `inbox/testeafs/`: 6,673 files, 1,885 MB. 155 are the raw samples of the first delivery (they are in `test_input/eaf`); **6,518 are cleansed** with `scripts/elantools/cleanse_eaf.py`
  (checked before reading anything: every PARTICIPANT is `P<n>`, no AUTHOR/ANNOTATOR/media path is left, **no non-ASCII letter** in any annotation, and the English stopwords that
  occur are one or two frequent words per file, 90 % of them a single word: hash collisions of frequent words, not text).
- **4,697 distinct contents**: 1,970 groups of identical files (3,946 files), so 1,976 files are copies. Counts below are given for all files and, where it matters, for distinct contents.
- ELAN `FORMAT`: 2.7 (3,574 files), 2.6 (1,128), 2.8 (1,067), 3.0 (442), 2.4 (187), 2.3 (148). Size: median 87 KB, 90 % below 743 KB, largest 14.5 MB. Tiers per file: median 7, 90 % up to 22, maximum 72; one file has no tier.
- Per the maintainer the files are **wild**: inconsistent and odd on purpose, to test robustness; files that do not parse are acceptable.
- 349 different linguistic types are used; 72 of them are in `elan/data/tier_types.csv`, covering 51.8 % of the 64,606 tiers.
- The cleansed files cannot be used to test language detection (hashed words have no language): all the numbers below were made with `populate(major_languages=None)` (new: the linguistic type alone decides).

## 2. Robustness: what happens when the reader meets them

| Test | Result |
|---|---|
| `ElanFile` + `populate` + `examples` on all 6,673 files | **0 parse errors, 0 exceptions**; median 5 ms, 99 % below 0.8 s, slowest 5.3 s; 433 s in all |
| Fuzzing: real files (60 below 400 KB, and the 9 FLEx files) mutated by truncation, random bytes, deleted or dropped attributes, rewired `ANNOTATION_REF`/`PARENT_REF`/IDs, duplicated or moved elements, odd texts; through `ElanFile`/`read_examples`, `to_csv` and `to_tex` | 3,000 cases: 1,443 read, 1,557 refused with `ElanError`/`FlexError`, **0 other exceptions, 0 timeouts**, slowest 0.33 s; further rounds: see section 7 |
| `/eaf2cldf` with the largest samples (3.6 MB) through the Flask test client and a real worker | 0.5 to 0.7 s, result page 261 KB for 526 examples |

## 3. What the reader finds (language detection off)

| | all files | distinct contents (4,697) |
|---|---|---|
| **examples found** | 1,174 (17.6 %), 82,712 examples, median 17 per file | 869 (18.5 %) |
| no gloss tier of a known type, **flat** (no tier deeper than one level) | | 2,773 (59.0 %) |
| no gloss tier of a known type, tiers two or more levels deep | | 955 (20.3 %) |
| gloss tier found, **0 examples** | 105 (1.6 %) | 100 (2.1 %) |
| | 80.8 % without a gloss tier | |

Of the examples found: 89.8 % of the rows are `MORPHEME_ALIGNED`; 430 files have a translation for every example, 722 none; 1,111 have the primary text for every example.
Recognised tiers by kind (files): transcription 5,784, translation 2,791, gloss 1,279, comment 105.

### Reasons, by size

1. **Most files contain no glossing at all (59 % of the distinct files).** They are flat: a transcription and mostly a translation, no word or morph tiers. Together they have 388,082 transcription annotations
   (largest recognised tier per file; 2,307 files have a recognised transcription tier, 759 a recognised translation tier). With the present rule (a gloss tier is required) they give nothing.
2. **Word-level examples.** In 49 distinct files (59 files, **15,220 of the 82,712 examples, 18 %**) there is one example per word, not per sentence: the glosses hang below a *Time_Subdivision* or
   *Included_In* word tier, so the time-aligned ancestor of a gloss is a word (21 files `ge < m[Included_In] < t[Included_In] < ref`, 15 `Gloss < Morpheme Break < Words[Time_Subdivision] < Utterances`, 8 `Gloss < txR`).
   The original eldpy has the same behaviour (the comparison with it is exact); it is a design limit, not a port error.
3. **Gloss tiers with other names or positions** (about 4 % of the files without a recognised gloss tier, 197 of 3,728 distinct): `mgl` (74 files), `none-separable` (76, structure `none-separable < time-aligned < default-lt`),
   a tier called `gloss` of the type `word division` (30), `txt` (31), `Translation` at depth 3 and the Chinese `单词翻译` ("word translation": 151 files have it below a word tier below a sentence tier) i.e.
   **word-by-word translations that play the part of glosses**.
4. **100 of the 105 "gloss tier found, 0 examples" files** (98 of the 100 distinct): the gloss tier exists and is empty. Nothing to repair.
5. **Translation missing in 495 of the 869 distinct example files.** The unknown-typed tiers that look like translations (depth 1, symbolic association, several words per annotation, no capitals) are *notes*: `notes` (171 files), `nt` (121),
   `ftn`, `txd`, `nc`, `ng`: they are comments, not translations: **do not add these names as translation types**. Most of the 495 have simply no translation tier.
6. Types that are *wrongly* in the lists: none seen in this corpus; `word` (in the gloss list, 186 files) is a word tier in FLEx-derived files: its tier has the gloss tier's place only if no other candidate has more varied glosses.
   (`retain_gloss_tier` takes the tier with the highest ratio of distinct glosses, so POS tiers `ps`, 1,026 extra candidates in 869 files, do not win.)

### A structural detector for gloss tiers (measured, not built)

"A tier of symbolic association whose parent is a subdivision tier that has a parent of its own" (the word tier is a subdivision of the sentence tier):
it contains the type-recognised gloss tier in **94.0 %** of the 869 distinct example files (817); the extra candidates are POS tiers (`ps` 1,026, `pos` 14) and FLEx's `word-item` (457), which the
"most varied glosses" rule ranks lower. In the 3,728 files without a type-recognised gloss tier it finds a candidate in 197.

## 4. Attack plan (value measured above; every step small, tested, with the corpus test as guard)

Principle (maintainer): robustness first. A wrong or invented example is worse than none; "no example found" must always come with the tier overview (it does, in the web service).

| Step | What | Value (measured) | Risk | Decision needed |
|---|---|---|---|---|
| **A** (done) | no crash, no hang, bounded memory on wild files: safe parser, loops and orphans left out, `ElanError` for everything else; fuzz and corpus runs | 0 exceptions in 6,673 files and 3,000+ mutations | | |
| **B** (done, switch) | **Sentences without glosses**: dropped by default (maintainer, 2026-11-06); `examples(include_unglossed=True)`, web `unglossed`, command `--unglossed` give one row per sentence of the best transcription tier with its translation and comment, `Analyzed_Word` and `Gloss` empty; LaTeX without `\gll`. Measured: files with rows 1,174 -> 5,552, rows 82,712 -> 857,306 (774,944 without gloss); in about 570 files (242,626 of the added rows) the chosen tier still holds single words, see C | 2,773 distinct files (59 %), 388,082 sentences | | |
| **C** | **Sentence ancestors for time-subdivided word tiers**: find the sentence of a word by time inclusion (`Time_Subdivision`, `Included_In`) instead of taking the word as the sentence | 49 distinct files, 18 % of the examples, which are now one-word rows | medium: needs the time slots; compare with the old output (they differ on purpose) | yes/no (changes the output of those files) |
| **D** | gloss types by **name**: add `mgl` (74 files); check `none-separable`, `txt`, a tier `gloss` of type `word division` by structure before naming them | about 150 files | low | add names? |
| **E** | **structural fallback** for the gloss tier when no known type is present (section 3) | up to 197 files; includes word-by-word translations (`单词翻译`, `Translation` at depth 3) | medium: a fallback can pick a wrong tier; report which tier was taken | yes/no |
| **F** | web: tick box "I do not know the language of the translations" = `major_languages=None` (default stays `en`); show which tiers were used (transcription, translation, gloss, comment) on the result page | the cleansed corpus cannot be tested with detection on; detection fails for short tiers anyway | low | |
| **G** | batch tool for many files: `python -m langsci.elan DIR OUT` (CSV and tex per file, a summary table with the counts of this section, duplicates by content hash reported once) | reproduces section 3 on any corpus, also for the maintainer's real files | low | |
| **H** | corpus test (opt-in, path in an environment variable): no exception, no file slower than 30 s, and the counts of section 3 as lower bounds | keeps A and any later step honest | low | |

Not planned: archive crawling (deprioritised: bot traffic and security measures), corpus statistics, the Wikidata/NERD part of eldpy (dropped by decision); `lg` (one value for the whole tier, probably a language tag [INFERENCE]) is not a gloss.

## 5. FLEx: `langsci.flex` and the cldflex issues

`cldflex` (F. Matter, Apache 2.0) was downloaded with the maintainer's permission to `/shared/ref/cldflex/` (outside the repository; the GitHub tarball, 1,805 lines of Python, version 0.1.2.dev; **not installed, not run**:
it needs pandas, bs4, morphinder, humidifier, cldfbench, ...). Its test data (`apalai.flextext` and the expected `wordforms.csv`) served as the oracle.

`langsci.flex.read_examples(path)` gives one `langsci.igt.Example` per phrase (same rows as ELAN), with `lxml` only. Checked against the oracle: of 309 words 292 agree in form and gloss; 16 of the 17 differences are by design (`cldflex`
lists clitics as separate word forms, here they are attached with `=`), one is an unglossed morph (`1-son-***` here, `1-son` there: the star keeps the hyphens of form and gloss balanced). On the 9 Navajo files of the maintainer:
1,429 rows for 1,429 phrases, form and gloss always have the same number of words, 0 to 0.3 s per file.

The four open issues and the closed ones of https://github.com/fmatter/cldflex/issues (all but one reported by the maintainer himself), as they apply to `langsci.flex`:

| Issue | Problem in cldflex | In `langsci.flex` |
|---|---|---|
| #1 (closed) enclitics doubled (`ause=da=da`, `old woman=NOM=NOM`) | morph and word level both appended the clitic | clitics are morphs of the word, added once; test `test_clitics_are_attached_with_an_equal_sign_not_doubled` |
| #2 `segnum` must be in the gloss language, else a hard failure without output | `segnum_<gloss_lg>_phrase` | the phrase number is taken in any language (the gloss language first); else the phrases are counted; tested |
| #3 `KeyError: catalog.ini has no entry for glottolog` for `cldf=True` | CLDF dataset creation looks up Glottolog | not needed: only the rows are made (the CLDF *dataset* with metadata, lexicon links, form slices and `LIFT` input is **not** part of `langsci.flex`) |
| #4 `None` when splitting `Sentence_Number` into sentence and phrase number | split on `.` of a missing value | the number is not split; a missing one gives a counted ID; tested |
| #5 `click`, `writio`, `pandas` missing on a fresh install | undeclared dependencies | only `lxml` (declared in the extras `flex`, `webapp`, `test`); no pandas |

Not done and not planned now: `LIFT` dictionaries and wordlists (`cldflex dictionary`, `wordlist`), lexicon-based form slices, the CLDF dataset writer (`cldf-ldd`, `cldfbench`).

## 6. How to reproduce

```sh
# the counts of section 3, for any directory of ELAN files (detection off by default; --csv gives one row per file)
.venv/bin/python new/scripts/elantools/eafsurvey.py /shared/inbox/testeafs --csv survey.csv
# the opt-in guard: no crash, no file slower than 30 s
LANGSCI_EAF_SURVEY=/shared/inbox/testeafs .venv/bin/python -m pytest -o addopts="" -m corpus new/tests/corpus/test_elan_survey_corpus.py -s
```

Step G (the tool) and step H (the guard) are done. The tier statistics (depth, shape of the texts) and the fuzzing script were throwaway (`/tmp/eaf_survey/tiers2.py`, `fuzz.py`: they read the
maintainer's private files); the *guarantee* of the fuzzing is now a permanent test, `tests/test_robustness.py`: seeded mutations of a synthetic ELAN and a synthetic FLEx file
(truncation, damaged bytes, missing attributes, references into nowhere and into loops, duplicated and misplaced elements, odd texts, 100,000 nested elements, a chain of 20,000 references): only
`ElanError`/`FlexError`, results that can be written as CSV and LaTeX.

## 7. Fuzzing, all rounds

| Round | Cases | Read | Refused (`ElanError`/`FlexError`) | Other exceptions | Timeouts | Slowest |
|---|---|---|---|---|---|---|
| seed 1 | 3,000 | 1,443 | 1,557 | **0** | 0 | 0.33 s |
| seeds 21, 22, 23 (3 x 6,000) | 18,000 | 8,432 | 9,568 | **0** | 0 | 0.89 s |

(A round of three runs with the same seed was a mistake of the shell and is not counted.) The fuzzer works on real files below 400 KB (60 ELAN files and the 9 FLEx files of the first delivery; 4 of 5 cases ELAN, 1 of 5 FLEx)
and also writes the rows as CSV and LaTeX. The permanent version is `tests/test_robustness.py`.

## 8. Web integration: state and plan

**State (2026-11-06).** `/eaf2cldf` and `/flex2cldf` convert one uploaded file (worker subprocess with CPU, file-size and wall-clock limits and the optional sandbox, like `doc2tex`; no network; the upload is deleted when the job
is finished, the result kept for a day): form with the options, result page with two tabs (csv, latex), refusals with the reader's own message and without a server path, an overview of the tiers when nothing is found. Options:
languages of the translations (or `any`: no detection), the types of the four kinds of tiers, the gloss tier, the LaTeX type, primary-text line, standalone preamble, title; for FLEx the two languages. Tests: `tests/test_web.py`
(real workers), `tests/test_robustness.py`.

**Capacity, measured on the 6,673 files** (the web numbers are for one file, as the service takes one):

| | |
|---|---|
| largest file | 14.5 MB, read in 0.56 s, peak memory 138 MB (about 10 times the file size); the upload limit is 25 MB (`MAX_CONTENT_LENGTH`), so at most about 250 MB per worker [INFERENCE for the upper end] |
| most examples in a file | 1,629: csv 0.2 MB, latex 0.2 MB; 3 files have more than 1,000, none more than 5,000: a result page of a few hundred KB, no paging needed |
| time | median 1 ms, slowest file 0.56 s: the timeout of 120 s (`TIMEOUTS`) is generous; `MAX_JOBS` = 2 workers at a time are enough for single files |
| memory limit of a worker | not set (only CPU and file size): `RLIMIT_AS` would stop a pathological upload before the machine swaps; it must not be set for `doc2tex` (Java); so per task: `MEMORY_LIMITS = {"eaf2cldf": 1 GB, "flex2cldf": 1 GB}` (to be added) |

**Plan, in this order** (each step small, with a test):

1. **(done)** **Say which tiers were used** on the result page (transcription, translation, gloss, comment: tier ID and linguistic type) and how many examples have no translation. It answers "why is my translation missing" without reading a manual,
   and shows a wrong choice at once. (`ElanFile.tiers_used` after `examples()`.)
2. **(done)** **Download the two results as files** (`examples.csv`, `examples.tex`, with `Content-Disposition`), next to the text areas. A CSV with tabs inside the cells (words and glosses are tab separated) does not survive copying
   out of a text area; this is the more urgent reason, the size is not.
3. The decisions B, C, E of section 4 become **options** of the form (a tick box each, default as now) once the maintainer has decided; the result page names what was done ("sentences without glosses": n).
4. **(done)** **Command line twin**: `eaf2cldf FILE...` and `flex2cldf FILE...` as console commands (like `doc2tex`; `langsci.cli.eaf2cldf`, `.flex2cldf`), writing `NAME.csv` and `NAME.tex` for every file into `--out DIR`, so that the same conversion runs on a
   laptop without the web service (the binaries are built from the commands). Bulk work (the 6.6k files) belongs here, not on the server; `eafsurvey` gives the table first.
5. **Several files at once** only if wanted: up to 20 files or one zip, total size limited, one result table with a row per file (name, category, number of examples, error) and one zip with the results; every file in its own worker
   (limits apply per file; a refused file does not stop the others). Not planned for the first release: authentication, a queue with e-mail notification, anything that keeps manuscripts longer than a day.
6. Memory limit per task (see the table), counts of examples in the event log (a number, no content), a line in `docs/logging.md`.
7. Documentation: the user guide section "What to expect from real files" is linked from the form; examples of tier names that are recognised.

**Not for the web service:** the survey of a corpus (`eafsurvey`), archive harvesting (deprioritised), the CLDF dataset writer of `cldflex` (LIFT, lexicon links).

## 9. The open issues of eldpy (https://github.com/ZAS-QUEST/eldpy/issues, read 2026-11-06; 16 open of 22, all but two by the maintainer)

Those that concern the ELAN part, and what became of them in `langsci.elan` (the others concern archives, caches, RDF and OLAC: not in `langsci`):

| # | Issue | In `langsci.elan` |
|---|---|---|
| 1 | counts returned for glosses are far too high; recheck data model, parsing, tallying | the statistics were not ported (corpus analysis dropped); the data model is checked by the golden comparison (identical rows on 155 files) and by `survey` (rows, aligned share, counts per category) |
| 8 | better handling of the Annotation class: IDs and references to parents, identification of time spans | the class is a `NamedTuple` (`id_`, `parent_id`, `previous_id`, `text`); references are followed iteratively, loops and missing parents are defined (left out), time spans are not used |
| 9 | streamline XML acquisition: when to parse, what to cache | one parse per file (`ElanFile`), without entities and network; nothing is cached |
| 10 | proper exception handling: custom errors caught by the callers | `ElanError` (`FlexError`) for every unreadable file, nothing else escapes (3,000 + 18,000 mutated files, `tests/test_robustness.py`) |
| 17 | turn into a proper python package | `langsci.elan` is a subpackage of `langsci` (extra `elan`); a separate distribution of the rest is the maintainer's decision |
| 20 | provide eaf files for testing: positive files give output, negative files give meaningful errors with hints | synthetic files in `tests/test_elan.py` for: no transcription / translation / gloss tier (rows with `PRIMARY TEXT NOT RETRIEVED`, `TRANSLATION NOT RETRIEVED`, or none), glosses and words that do not match (`WORD_ALIGNED`), corrupt XML, several translation tiers (most text wins), several gloss tiers (most varied wins, or by name), flat hierarchies, blank cells. **Open:** the hint "how to remedy" is the tier overview of the web page and `tiers_used`; a check of the glosses against the Leipzig Glossing Rules list (`langsci.resources.lgrlist`) is not done (`lgr_conformance` is about hyphens only) |
| 21 | differentiate CLDF `Primary_Text` and `Analyzed_Word` (cldf/cldf issue 153) | they are separate columns: `Primary_Text` is the sentence as transcribed, `Analyzed_Word` the words as analysed (tab separated, morphemes with `-` and `=`) |
| 22 | prune empty `[[], []]` word-gloss pairs | **done**: an empty word with an empty gloss is a gap and is left out (280 pairs in 23 files of the 6.6k); an empty word with a gloss, or a word with an empty gloss, is kept (24,331 and 9,410 pairs): they are information |
| 18 | support for the Pangloss format | not started (a different XML; the Pangloss collection is converted to ELAN by B. Galliot's XSLT converter, which would give `.eaf` files for `langsci.elan`) [INFERENCE from the issue text] |
