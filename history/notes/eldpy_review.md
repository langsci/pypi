# eldpy: what it is, and where it should live (2026-11-06)

Source: the user's dev directory `/shared/inbox/eldpy/` (read only; nothing copied into this repository; nothing run; no `.env*` file opened).
Three read-only passes (archives; reports; ELAN + LOD with a comparison to `langsci`). Earlier review of the PyPI wheel 0.0.12: discarded.
No `.eaf` test files exist (`testeafs/` empty). The copy has no git history. `.env-prod` was **not** deleted (root-owned, see "Secrets").

## 1. What eldpy does: three jobs, plus an LOD leftover

| Job | Modules | State |
|---|---|---|
| **A. ELAN file to interlinear examples** (the web service's `/eaf2cldf`) | `elan/{elanfile,helpers,annotation,tier,constants,eldpyerror}.py`, `helpers.py` (the ELAN half), `cldf2gb4e.py` | `ElanFile.get_cldfs()` and `get_fingerprint()` look functional; `print_overview`/`tier.py` broken. 8 files, ~1,500 lines, deps `lxml` + `langdetect` only. |
| **B. Survey of the DELAMAN archives** (AILLA, ELAR, PARADISEC, TLA): how many files, bytes, seconds of audio/video/ELAN per language and phylum | `archives/*` (Archive/Collection/Bundle/File + one scraper set per archive), `download.py`, `delaman.py`, `scrape_*`, `pypreservica_api_wrapper.py`, `language_metadata.py`, `phyla.py` (data), `analyze2025.py` (71 plots, maps) | Pipeline: scrapers -> nested JSON -> SQLite (`delaman2025a.db`: `files`, `languagesfiles`, `phyla` + views) -> `analyze2025.py`. Working: ELAR via Preservica, PARADISEC via GraphQL, AILLA via `scrape_ailla.py`/backend API. TLA object walk broken. **The DB schema (DDL) is not in the repository.** |
| **C. Corpus analysis of downloaded ELAN files** | `bulk.py`, `archives/collection.py`, `archive_rdf.py` (fragment, syntax error), `reports/colexify.py`, `executables/analyze_eafs.py`, `testing.py` (scratch) | Statistics, tier fingerprints, glosses cache, colexification pairs, RDF export (LIGT/NIF). Partly broken, depends on module-level state and relative `cache/` paths. |
| LOD leftover | `lod/*`, `wikidata_ids.py`, `superclasses.json`, `closure.csv` | **Superseded by `langsci.imtvault`** (transitive closure with loop handling, Wikidata crawler, NERD client, blacklist). `lod/lod.py` (rdflib URI mappers) is dead. |

Data in the tree: `phyla.py` (8,044 lines, data) and `archives/tla_sizes.py` (57,283 lines, data) are Python files; `mandanaunits.csv` is the input of `phyla.py`; `archives/paradisec.json` 90 MB; `tla_copy_f.bak.json` 25 MB; `closure.csv` 16.6 MB; 71 generated PNGs; stale `report*.csv`; `isoglotto*.json` (glottocode<->ISO maps).

## 2. Findings (all unverified by running, there is nothing to run them on)

Structure
- The "nested structure": `eldpy/` (wrapper, stale `setup.py` 0.0.4) > `eldpy/` (pyproject 0.0.12, hatch) > `eldpy/` (package). Hatch `include = ["eldpy/*.py"]` ships only top-level modules, so the subpackages `elan/`, `archives/`, `lod/`, `reports/` are **not in the wheel**; `elanfile.py` cannot be imported from it.
- Three import styles: `eldpy.x` (helpers, language_metadata), bare `archive`, `delaman`, `webglottolog`, `elanfile` (bulk, analyze2025, executables), top-level `pypreservica_api_wrapper`. Circular import `archives.archive` <-> `delaman`.
- Scripts run at import (`analyze2025.py`, `delaman.py` builds the `archives` dict, `language_metadata.py` builds dicts, `elanfile.py` calls `logging.basicConfig(filename="eldpy.log")`). Paths are relative to the current directory; `archive_overview.py` has `/home/snordhoff/...`.
- Duplicates: `phyla.py` and `pypreservica_api_wrapper.py` twice (identical, top level and `archives/`); the three `pseudorun.py` are one file plus two symlinks; `wikidata_ids.py` in the project root, an empty `wikidatagraph.py`, empty `imtwords.json`, empty `langscibooks/`, `langscijson/`, `paradisecjson/`.
- Not Python 3: `testing.py`, `archive_rdf.py` (class body without its `class` line), `get_elasticsearch_index.py` (Java), `lod/wikidatagraph.py` (py2 `print`).

Job A (what the web service needs)
- `populate()` finds tiers by `LINGUISTIC_TYPE_REF` against hand-collected lists (`ACCEPTABLE_*_TIER_TYPES` in `constants.py`), not by tier hierarchy. Transcription tiers are dropped if `langdetect` says they are in `major_languages` (default `("en",)`) at p > 0.95; translations are kept only if they are in one of them (`populate()` passes the same tuple to both; the old form's `spanish` flag now means `("en","es")`). `langdetect` is not seeded: same file, possibly different tiers.
- `get_cldfs` picks the translation tier with most characters and the gloss tier with the highest distinct/total gloss ratio unless `provided_gloss_tier_name`; rows: `ID, Primary_Text, Analyzed_Word, Gloss, Translated_Text, Comment, LGRConformance` (words and glosses tab-joined; `MORPHEME_ALIGNED`/`WORD_ALIGNED`). Literal fallbacks `"PRIMARY TEXT NOT RETRIEVED"`, `"TRANSLATION NOT RETRIEVED"`. The columns now agree with `cldf2gb4e` (the old web code's `Glosses`/`Translation`/`LGR` were the stale half). `get_cldfs(matrix=True)` returns the rows without CSV.
- `cldf2gb4e` writes `examples` (langsci-gb4e `\ea \gll \glt \z`), `lines`, `columns`, `pages`, `translation`; it is the **inverse** of `imtvault` (which reads `\gll` from books and writes JSON), no overlap. Invalid escapes (`"\#"`, `"\maketitle"`) must become raw strings.
- Bugs: `ElanFile.xml()` default lxml parser (entities, network: untrusted uploads need `resolve_entities=False, no_network=True`); `elanfile.py:339` malformed XPath string (no `f`, no closing quote); `elan/helpers.py:77,82` uses `self` in a plain function; `elan/tier.py` uses `re`/`constants` without import (and is unused); stray `print(tier)` at `elanfile.py:241`; `NER_BLACKLIST` has a missing comma (`"Q49084,Q17646620"` is one string).
- `ElanFile(path, url, ...)`: `url` is archive provenance, meaningless for an upload.
- `constants.LGRLIST` is **identical** (83 entries) to `langsci.resources.lgrlist.LGRLIST`. `NER_BLACKLIST` (15) is a strict subset of `imtvault.misextractions`.
- No FLEx code anywhere: `/flex2cldf` still needs `cldflex` or something else.

Job B/C
- Hard-coded old site layouts (AILLA Islandora, ELAR `elar.soas.ac.uk`, TLA Drupal login), brittle XPaths, `download.py` bulk flow interactive (`input`, `getpass`). `eldpy/webglottolog.py` duplicates `langsci.services.webglottolog` (which has the same five functions plus `glottocode2ancestors`).
- `get_tla_sizes.py` never writes its result; `archive_overview.py` and `elar_archive_report.py` (counts only the first asset of each session) are stale; `analyze2025.py`: `plot_zero_records`/`plot_existing_records` never called, "bundles" query is a copy of "collections", "total bytes" does `count(bytes)`.
- `bulk_cache` writes `elanpaths`, `bulk_populate` never reads it; `archive_rdf.get_eaf_hash` uses `hash()` (randomised per process: IDs not stable).

Secrets (to be handled by the user, not by this repository)
- `eldpy/eldpy/eldpy/.env-prod`: Preservica username, password, tenant, server, folder ID. Not deleted (no write permission); `.env` only holds `ENV_PATH`.
- `/shared/inbox/eldpy/pseudorun.py` (+ two symlinks): ELAR and TLA passwords in plain text (commented-out calls).
- `get_tla_sizes.py:12`: a Drupal session cookie value; `archives/paradisec_archive.py:202`: a login e-mail address; `download.py`: cookie names.
- Rotate; keep `.env*` and `pseudorun.py` out of every archive and wheel (`.gitignore`).

## 3. Proposal

The three jobs have different users, dependencies and lifetimes, so they get different homes.

```mermaid
graph TD
    subgraph langsci
        resources
        elan --> resources
        web --> elan
        imtvault -.later, optional.-> elan
    end
    subgraph eldpy [eldpy - research project, separate distribution]
        archives
        store --> archives
        report --> store
        corpus --> archives
    end
    corpus --> elan
    report --> services[langsci.services.webglottolog]
```

### 3.1 `langsci.elan` (job A): new core subpackage

```
src/langsci/elan/
    __init__.py       public API: ElanFile, examples(), to_gb4e()
    eaf.py            ElanFile: parse, tier hierarchy, timeslots, annotations (elanfile + annotation + elan/helpers)
    tiers.py          choosing transcription/translation/gloss/comment tiers, language detection (seedable, injectable)
    examples.py       Example rows (dataclass of the 7 columns), LGR alignment; get_cldfs -> list[Example], to_csv()
    gb4e.py           examples -> LaTeX (cldf2gb4e: examples, lines, columns, pages, translation)
    fingerprint.py    tier-tree fingerprint (for the corpus analysis; not used by the web)
    data/tier_types.csv   kind,linguistic_type  (transcription/translation/gloss/comment/word): data, not Python lists
```
- Dependencies: `lxml`, `langdetect` (new extra `elan`; `webapp` includes it). LGR list from `langsci.resources` (identical to eldpy's).
- Layering (`tests/test_layering.py`): `elan: {resources}`, `web: {bib, latex, conversion, elan}`; `elan` imports nothing of the press.
- Behaviour choices to make explicit as findings: parser without entities/network, `langdetect` seeded or replaced by an explicit language parameter, `url` dropped, no `print`, no log file, `EldpyError` -> `langsci.elan.ElanError`, tier lookup unchanged (by type names) until the user decides otherwise.
- Web: task function `eaf2cldf` in `web/worker.py` (limits and sandbox as for `doc2tex`); the placeholder view becomes real; options of the old form map to `major_languages`, tier-type candidates and `provided_gloss_tier_name`.
- Tests: a synthetic `.eaf` (hierarchy, two translation languages, glosses with `PREVIOUS_ANNOTATION`, empty tiers), golden rows and gb4e output; no real corpus needed. Real `.eaf` files can be added later as opt-in corpus tests like `test_input/`.
- `imtvault` later: an adapter from ELAN `Example` to the `imtvault` JSON schema needs language/rights/`doc_URL` metadata that an `.eaf` does not carry; not part of this step.

### 3.2 `eldpy` (jobs B and C): stays a separate distribution, restructured, depends on `langsci[elan,online]`

```
eldpy/                      one repository level, not three
    pyproject.toml  README.md  LICENSE  .gitignore (.env*, cache/, *.db, plots)
    src/eldpy/
        archives/   base.py (Archive, Collection, Bundle, File as dataclasses; one interface)
                    ailla.py  elar.py  paradisec.py  tla.py        (query: JSON out)
                    preservica.py                                  (pypreservica_api_wrapper, once)
        download/   one module per archive; credentials by environment/prompt only
        store/      schema.sql (the DDL and the views: today missing), load.py (JSON -> SQLite)
        report/     queries.py, plots.py, maps.py, cli.py          (analyze2025 as functions, no import-time work)
        corpus/     bulk.py, colexify.py, rdf.py, statistics.py    (uses langsci.elan.ElanFile)
        data/       phyla.csv (from mandanaunits.csv), iso_glottocode.csv, tla_sizes.csv.gz, language_overrides.csv
    scripts/        one-offs (get_tla_sizes, update_tla_sizes, scrape_ailla)
    tests/
```
- Rules (same as `langsci`): absolute imports only, no data in `.py`, no import-time side effects, no paths relative to the current directory (a `Config`/argument), pipeline like `langsci.downloads` (`sources -> store -> aggregate -> report`), extras for the heavy parts (`pandas`, `matplotlib`, `lingtypology`, `pyPreservica`, `rdflib`).
- Deleted, not migrated: `lod/*` (use `langsci.imtvault` if needed), `wikidata_ids.py`, `closure.csv`, `superclasses.json`, `webglottolog.py` (use `langsci.services`), `resolver.py`, `testing.py`, `archive_overview.py`, `parent2language.py`, `get_elasticsearch_index.py`, `archive_rdf.py` (rebuilt as `corpus/rdf.py` only if the RDF export is still wanted), `dist/`, `build/`, `*.egg-info`, `__pycache__`, the old `.bak`, `;` and lock files, the PNGs (regenerable).
- Order: 1. `langsci.elan` (needed by the web service now); 2. `store/schema.sql` (reverse-engineered from the code; the only missing piece for reproducing the reports); 3. archives + report; 4. corpus.

### 3.3 Alternative

Everything in one distribution `langsci` (`langsci.elan`, `langsci.archives`, `langsci.eldpy...`). Single place, but the press package (installed on a production server, binaries, Apache) would carry scrapers for four foreign sites, pandas/matplotlib/lingtypology/pyPreservica extras and a 90 MB data set; the layering rule "web uses only the core" would need a second core. Not recommended.

## 4. Questions

1. Agree with the split (3.1 in `langsci`, 3.2 separate), or everything in `langsci` (3.3)?
2. Is eldpy's Job B (archive survey) and C (corpus analysis) still active, or is the 2025 report the end of it? That decides how much of 3.2 is worth rebuilding.
3. `langdetect` in `populate`: keep (with a fixed seed) or give the language(s) of the translation as an explicit parameter and keep tier-type matching only?
4. `/flex2cldf`: keep 501 or call `cldflex`?
5. Which `.eaf` files may be used as test material (real ones, or synthetic only)?
6. Credentials: rotate; which of them are still valid? (needed to decide whether the files may stay in `inbox/`).
