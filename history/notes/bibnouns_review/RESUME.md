# RESUME (written 2026-11-24, session paused by the user)

## What is running

- `test_input/fetch_github_bib.py` (detached, started with setsid): fetches `https://raw.githubusercontent.com/langsci/N/master/localbibliography.bib` for N = 16..600, 1.5 s between requests, into `test_input/github_bib/NNNN.bib`; one line per number in `test_input/fetch_github_bib.log` (`N 200 bytes` / `N 404` / `N error ...`); the last line `done` ends it. At the pause: number 195 reached, 73 files. Expected end result: about 250 files.
  - Alive? `pgrep -af fetch_github_bib`. If not and the log does not end with `done`: `cd /shared/langsci_refactor/test_input && setsid nohup python3 fetch_github_bib.py >/dev/null 2>&1 </dev/null & disown` (it skips numbers that are in the log or have a file; numbers with `error` in the log are NOT retried: delete those lines first).
  - A tracked background job (bg_11) waits for `done` and prints the counts; it is gone after a pause. Do not poll in a loop.

## What to do when the fetch is done

1. `grep -c ' 200 ' test_input/fetch_github_bib.log` (about 250 expected; tell the user the real number, and the 404/error counts).
2. Files that have the same content as a file of `/shared/inbox/bib` (the corpus the user put there) are counted once: `build_sets.py` does that by MD5. Tell the user how many of the github files are new.
3. `cd /shared/langsci_refactor/new && ../.venv/bin/python ../notes/bibnouns_review/build_sets.py` rebuilds `set_A/P/B/C/F*.tsv` and `README.md` (8 s). `proposals_by_category.json` holds the proposals for bibnouns (words in at least 5 files of the first corpus; categories below). After the new files: look at the new C words with at least 5 files that are not in the json yet, classify them as before, add them to the json, rerun, and present the result to the user ("set C").
4. The user asked: "include all months and weekdays" (done in the json: English months and weekdays under OCCURREDREPLACEMENTS, the German ones that are not known yet under GERMANWORDS). Nothing of set C is in `bibnouns.py` yet: the user has to approve.

## Decisions of the user in this session (all in the code unless marked)

- Sanity: no dash rule and no punctuation rule inside `\url`, `\href`, `\orcid`, `\doi`, web addresses, citation keys (also broken over lines); the punctuation rule is a prose rule (`sanity.py`).
- bibtex normalization: `adaptkey` leaves keys that name the creators already (`Cangemi.etal2015`); doi.org addresses become `doi = {10....}`, an url (and its urldate) is dropped if there is a doi; urldate is `YYYY-MM-DD` without words ("accessed"); a doi in a plain reference is taken out first, so its digits are never a date.
- txt2bib on the server: unconverted lines go to `DATA_DIR/logs/txt2bib-unconverted.jsonl` (`UNCONVERTED_FILE`).
- bibnouns: `GERMANWORDS` (capitalised German words keep the capital; ~1700); words with a capital after the first letter are protected by the rule `bibtools.protect` (not by lists; the parts of hyphenated words do not count: Ill-Intentioned); conferences are NOT in bibnouns (a separate pattern will do "(Conference|Workshop) on ..."); common words removed from `OCCURREDREPLACEMENTS` (`Motion`, `Visualization`, `Neutralization`, `Neutral`, ... 71), redundant camel-case entries removed, German words moved, short entries (`To`, `La`, `E`, ...) removed; `Mikro` stays; directional words and `Creole(s)`, `Pidgin(s)`, `May`, `Roman`, `Slave` stay.
- The protection never changes a lowercase letter, it only adds braces around what is capitalised already. In Title Case titles the names of bibnouns are applied as in any other title ("that is the whole point"); wrongly keeping `Eastern` there is accepted. No Title Case skip, no homograph tier exist (an experiment was reverted). `EXCLUDES` in `bibnouns.py` is empty and unused (its docstring is stale: reword or drop).
- Open observation, not decided: `Record.upperme` (`conformtitles`) does turn the first letter after `:` into a capital in braces, which contradicts "we never change lowercase to uppercase". Ask the user.

## State of the repository (nothing is committed)

- Changed (see `git -c core.fileMode=false status --short`): `new/src/langsci/bib/{bibnouns,bibpatterns,bibtools}.py`, `new/src/langsci/latex/sanity.py`, `new/docs/user-guide.md`, `new/tests/{test_bibtools,test_sanity_rules}.py`, three goldens in `new/tests/characterization/golden/` (`lib_record_plain_real.json`, `real_normalizebib.out`, `real_normalizebib.sorted.bib`), `web/` (txt2bib log, docs, templates, `events.py`, `config.py`, `deploy/logrotate.in`, `tests/test_web.py`), and the untracked `notes/bibnouns_review/`.
- Suites at the pause: `new` 770 passed, `web` 176 passed (run through the reaper: `python3 test_input/reaper.py .venv/bin/python -m pytest ...`).
- NEVER `git checkout` the goldens (they are uncommitted changes); regenerate with `pytest tests/characterization --update-golden -k "test_record_plain or test_normalizebib_real"` after bibnouns changes and read the diff.
- Use the commit helper of eval (`commit.draft()`), not `git add -A`; the file-mode noise in `git status` is not a change. The user has not been asked to commit yet.

## Proposals for bibnouns (json), counts

LANGUAGENAMES 192, COUNTRIES (countries, regions, exonyms) 58, COUNTRIES (peoples, demonyms) 31, CITIES 53, OCCURREDREPLACEMENTS (person names) 136, (organisations, products, software) 25, (months, weekdays) 19, (religion) 8, GERMANWORDS (months, weekdays) 13. Ambiguous items the user may want to veto: Mark, Leo, Mel, Hui, Ross, Earl, Holmes, Ladd, Penn, Fore, Bodo, Cham, Dari, Gulf, Orient, Occident, Imperial, Victorian, Republican; combining forms Sino, Tibeto, Uto, Italo, Ibero, Circum, Nyungan, Burman are under LANGUAGENAMES.

## Update (fetch done)

- The fetch finished: 308 files (200), 277 not found (404), 0 errors. 63 of the 308 have the same content as a file of `inbox/bib`, 5 more are identical among themselves: about 240 are new. Corpus now: 993 files of different content (`0859.bib` of the inbox is unreadable), 437,482 title/booktitle values.
- `build_sets.py` was run on the whole corpus: A 5,058, P 5,384, B 7,470, C 22,613, F 187 different strings. The new C candidates (at least 5 files, fewer than 5 in the first corpus) were classified and added to `proposals_by_category.json`: 826 words in total (805 of them still in C; the rest are months and weekdays that bibnouns knows already). Presenting them to the user ("set C") is the next step; nothing is added to bibnouns before the user approves.

## Update 2 (user instructions)

- Strings with a space (`{Optimality Theory}`) are not picked up any more (`build_sets.py` skips them): A 4,445, P 4,008, B 4,228, C 15,444, F 88 different strings.
- The proposals are grouped by parent category, without the OCCURREDREPLACEMENTS label: LANGUAGENAMES 308, COUNTRIES 138 (countries, regions, exonyms and peoples), CITIES 79, PERSONS 211, ORGANISATIONS AND SOFTWARE 31, MONTHS AND WEEKDAYS 31 (English and German), RELIGION 8, GERMANWORDS 19; 825 words (805 still in C). `bibnouns.py` has no lists PERSONS, ORGANISATIONS, MONTHS, RELIGION yet: when the user approves, create them (or sort the existing OCCURREDREPLACEMENTS entries into such parent categories: the user said "collapse the occurredreplacements in their parent category, eg persons"; ask which of the two is meant) and add them to `PRESERVATIONPATTERN`.

## Update 3 (bibnouns restructured)

- `COUNTRIES` is now `GEOGRAPHY`. `August` is out of `LANGUAGENAMES` (it stays, with the other English months, in `OCCURREDREPLACEMENTS`). German months and weekdays are in `GERMANWORDS`.
- `OCCURREDREPLACEMENTS` (1,120 entries) was sorted: 235 were in another list already and were dropped, the rest went to `LANGUAGENAMES` (+291), `GEOGRAPHY` (+176), `CITIES` (+52), `GERMANWORDS` (+6) and the new lists `PERSONS` (238), `ORGANISATIONS` (18), `RELIGION` (19). 86 entries stay in `OCCURREDREPLACEMENTS` (English months, directions, Creole/Pidgin/Roman/Slave, Mikro, Aboriginal, odd transliterations, ...). The new lists are in `bibpatterns.PRESERVATIONPATTERN`; the goldens were regenerated (`Niger-Congo` and `Indo-European` are now protected as one word).
- The proposals (`proposals_by_category.json`) use the same names; PERSONS, ORGANISATIONS (key: "ORGANISATIONS AND SOFTWARE"), RELIGION now exist as lists, so approved words can be appended there.

## Update 4 (restructuring, fences)

- Approved proposals are in `bibnouns.py` (788 words). Lists now: `CITIES`, `GEOGRAPHY` (with the former continents, oceans, countries, plus Roman/Creole/Pidgin), `LANGUAGENAMES`, `CALENDAR` (new: English and German months and days), `PERSONS`, `ORGANISATIONS`, `RELIGION`, `OCCURREDREPLACEMENTS` (19 leftovers), `GERMANWORDS` (with `Mikro`), `EXCLUDES` (134 strings dropped on purpose). `CONTINENTNAMES` and `OCEANNAMES` no longer exist.
- Reasons for everything that was dropped: `notes/bibnouns_dropped.md`. Fences: `EXCLUDES` is subtracted in `bibpatterns.PRESERVATIONPATTERN`; `tests/test_bibnouns_dropped.py` (67 tests); `build_sets.py` writes set D and never proposes them.
- `new` suite: 837 passed. Nothing is committed.

## Update 5 (OCCURREDREPLACEMENTS dissolved)

- The list `OCCURREDREPLACEMENTS` no longer exists. Directions (with their Glottolog twins) and `Neanderthal`, `Aboriginal`, `Carry-the-Kettle` are in `GEOGRAPHY`; `Roman`, `Creole*`, `Pidgin*`, `Englishes`, `Englishness`, `Welshness`, `Babel`, `Singlish` in `LANGUAGENAMES`; `Wyclifite` in `RELIGION`; `Nano`, `Phoca`, `Swish` in `EXCLUDES` (137 strings now). Lists: CITIES, GEOGRAPHY, LANGUAGENAMES, CALENDAR, PERSONS, ORGANISATIONS, RELIGION, GERMANWORDS, EXCLUDES. `new` suite: 837 passed. Nothing is committed.

## Update 6 (Unicode)

- Every entry of every list in `bibnouns.py` is in Unicode NFC (tested); exact duplicates are gone (GEOGRAPHY 563, LANGUAGENAMES 11,987 entries). `build_sets.py` normalises the corpus to NFC before it counts. The library does NOT normalise titles: input files must be run through `unicodedata.normalize("NFC", text)` first (the maintainer: "we can run a Unicode normalizer on future input files as a preprocessing step"). `new` suite: 856 passed.

## Update 7 (2026-11-27: the bibliographies of all IDs, proposals for approval)

- The user asked for the bibliography of every ID known to the catalog (357: `titles.csv`, `title_aliases.csv`, `books.csv`). Four passes (`test_input/fetch_github_bib*.py`, logs next to them): (1) `localbibliography.bib` on `master` (this week), (2) on `main` (ID 315), (3) for the IDs without one `main.tex` was fetched and the files that it names (`\bibliography{...}`, `\addbibresource{...}`) were fetched from the same repository: 74 `JABbib-merge.bib`, 109 and 513 `alexis.bib`, 177 `gt.bib`, 228 `relevant/localbibliography.bib`, 275-277 `SAIC-vol1..3.bib`, 295 `bibliogj.bib`, 321 `bibliographie.bib`; (4) the default branch (`HEAD`), the repository page and the file list of the repository (GitHub API) for the rest: 16 `biblio.bib`, 17 `PiteGrammarBibSDL.bib`, 18 `diss.bib`, 20 `Lichte/literatur.bib`, 25 `gt.bib`, 46 `egbd.lsp/localbibliography.bib`, 48 `enfield.merge/localbibliography.bib`, 49 and 51 `references.bib`, 50 `paul.bib`, 76 `editedskeleton/localbibliography.bib`, 88 and 143 `skeleton/localbibliography.bib`, 163 `phrasal-lfg.bib`, 353 `germanic.bib`. Left out: biblatex scratch files (`*-blx.bib`, 306 bytes), `collection_tmp.bib`, the test file of a style package (155). `test_input/github_bib/` has 334 files (`github_bib_extra/` the separate files). **30 IDs have no bibliography**: 234 and 624 have no repository (404); 25 repositories are empty on their default branch (192, 195, 255, 287, 297, 311, 325, 373, 380, 401, 408, 435, 438, 478, 497, 502, 505, 507, 508, 524, 549, 554, 555, 589, 598); 284 has chapters and figures only; 274 names `localbibliography.bib` in `main.tex` but the file is not in the repository; 155 has only a test file. The files are not fetched again (the user: no need).
- `build_sets.py` on 1017 files (995 before, 461,384 title values): C 13,959 strings. The strings of C braced in at least 5 files (1,023) were read again; the new bibliographies raised Jamsay, Nawdm and Vitu to five files (and Haspelmath, Newmeyer). Proposals (`proposals_2026-11-27.json`, second version): CITIES 8, GEOGRAPHY 16 (with Hong), LANGUAGENAMES 25, PERSONS 20, ORGANISATIONS AND SOFTWARE 8 (with Stan, Ontolex-Lemon and Delphi, kept at the maintainer's request), RELIGION 1, GERMANWORDS 25 (103 words); FIRST NAMES 24 (the maintainer does not want them missed; the category does not matter: they went into PERSONS; `Sapir's` is in PERSONS); the tier of the 3-4 files words (LANGUAGENAMES 93, GEOGRAPHY 15, PERSONS 11). Dropped by the maintainer, never proposed again: Aktuell, Greeklish, Lusophone, Pampa, Weaver, Copiale. Left out as common words: Average, Council, Republic, Parliament, the conferences, the Spanish, Italian, Portuguese, Turkish and Greek title words. **Approved by the maintainer ("add all but the dropped ones") and ADDED to `bibnouns.py` on 2026-11-27: 246 words** (CITIES 8, GEOGRAPHY 31, LANGUAGENAMES 118, PERSONS 55, ORGANISATIONS 8, RELIGION 1, GERMANWORDS 25; appended at the end of each list). Amazonia (41 files) had been overlooked.
- 144,951 records in the first 309 files (not counted again for the 25 new ones); 5,014 (3.5%) are not parsed by `bibtools.Record` (quotation marks instead of braces, a `%` comment after the key, `_orig = ...`: 0495 and 0496 with 951 each, 0427 with 349) and so have no bibstring in IMTVault.
