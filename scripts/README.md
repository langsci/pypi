# Secondary scripts

Plain scripts; they import the installed `langsci` package (`pip install -e .`) and
work on files in the current directory. The central tasks are installed commands
instead: `doc2tex` and `normalizebib` (see `src/langsci/cli/`).

`textools/sanitylocal.py` needs Pillow and `textools/sanitygit.py` needs GitPython:
`pip install -e ".[sanity,git]"`.

| Script | Purpose |
| --- | --- |
| `bibscripts/deduplicate_bib.py FILE.bib` | Print a bib file with duplicate records (same author, year, similar title) merged |
| `bibscripts/dezoterorize.py FILE.bib` | Turn Zotero keys (`name_topic_2025`) into LangSci keys (`Name2025`); writes `new.bib` and `new_FILE.bib` |
| `textools/autoindex.py` | Add `\ili{}`/`\isi{}` index markup to `chapters/*.tex` using `locallanguages.txt` and `localsubjectterms.txt`; writes `indexed/` |
| `textools/fixindex.py [TYPES [BASENAME]]` | Fix sorting of the XeLaTeX index files `main.adx/.ldx/.sdx` in place (backup: `.bak`) |
| `textools/sanitylocal.py [DIR [CODE...]]` | Check a local project directory against the LangSci guidelines |
| `textools/sanitygit.py URL [TOKEN]` | Clone/pull a GitHub or Overleaf repository and run the sanity checks (needs network, GitPython) |

Press scripts (they use `langsci.catalog` and `langsci.services`, i.e. the `online` extra: `pip install -e ".[online]"`).
The crawler reads langsci-press.org; its HTML is unstable (the "Cite as" block is to return), so these scripts depend on
the site's current layout and are not tested live. Network is needed for all of them.

| Script | Purpose | Extra |
| --- | --- | --- |
| `omptools/getforthcoming.py` | Print title and creators of the forthcoming books (IDs 300-499) | `online` |
| `omptools/proofreadingqueue.py ID...` | Print the HTML list item of each book for the proofreading page | `online` |
| `omptools/refubium.py ID...` | Print title, series, creators, DOI and URL of each book (Refubium deposit) | `online` |
| `omptools/wikicite.py ID` | Print a Wikipedia `{{Cite book}}` reference for a book | `online` |
| `exports/generate_catalog.py` | see "Distributor exports" below | |
| `proofreadingtools/assignproofreaders.py GITHUBID AUTHOR` | Template e-mails for community proofreaders from `chapternames` and `assignments` | none |
| `proofreadingtools/proofreadingdensity.py ID` | PaperHive comments per page of a book: `ID.tsv` and a plot | `proofreading` |
| `proofreadingtools/proofreading_email.py` | Print the e-mail asking proofreaders to take chapters, built from the catalog entry, `localmetadata.tex`, `main.pdf` and `main.toc` | `proofreading` |
| `zenodotools/registerzenodo.py [OFFSET [COMMUNITIES]]` | Register a book and its chapters with Zenodo. Reads the token from `zenodo.token` in the current directory (never commit it). Needs title, author, `\BackBody`, digital ISBN (`\ISBNdigital{..}` or `\renewcommand{\lsISBNdigital}{..}`) and `\BookDOI` in `localmetadata.tex`; if one is missing, empty or a placeholder it stops with a message naming it | `online` |
| `statstools/downloadstats.py [--dir DIR] [--out DIR] [--month YYYY_MM] [--no-plots] [--show BOOK ...] [--rebuild]` | Download statistics: reads the history table, the monthly OMP reports, the OAPEN exports and the Zenodo database (`downloads.db`), adds them up per book and month, writes a plot per book, plots of the books with most downloads, `langscidownloads.csv` and rankings. What was read is kept in `downloadstats_state.db`, so every report is read once. Monthly, on one local computer. Logic in `langsci.downloads`; manual: `new/docs/downloadstats.md` | `stats` |
| `bodtools/bodxml2.py ID [EDITION]` | Book-on-demand ordering files: `bod/<ISBN>_MasteringOrder.xml` and a zip per softcover/hardcover (needs `Bookblock.pdf`, cover pdfs, optional `colorpages`) | `bod` |
| `paperhivetools/analyzepaperhive.py` | PaperHive comment statistics for book IDs 16-349; writes `paperhive.json` | `online` |
| `imtvault/integrate_entities.py` | Merge `langscijson/*.json` with `closurejson/*.json` into `fulljson/*.json` (entities, `book_URL`, `language`, `label`); the result passes `langsci.imtvault.schema.validate_integrated` | none |
| `elantools/cleanse_eaf.py INPUT_DIR OUTPUT_DIR [--salt SECRET \| --empty] [--keep-metadata] [--recursive]` | Copy every `.eaf` of a directory with the text of the annotations replaced by letters from a salted hash (`--salt`: same word, same letters; recommended), or masked (default: letters to `x`, digits to `0`, punctuation kept), or removed (`--empty`); names and paths in the header and the tiers (AUTHOR, ANNOTATOR, PARTICIPANT, media paths) are emptied unless `--keep-metadata`. All elements and attributes stay. Standard library only: the one file can be copied to another computer | none |
| `elantools/eafsurvey.py DIR [--recursive] [--languages any \| en,es] [--csv FILE]` | What do the tools find in a directory of ELAN files? Counts by category (examples found, gloss tier without text, nested tiers without a recognised gloss tier, flat files without glossing, not an ELAN file) for all files and for distinct contents, examples, alignment, time; one CSV row per file. Logic: `langsci.elan.survey`; the numbers of `history/notes/eaf_investigation_and_plan.md` come from it | `elan` |

Distributor exports (EBSCO, KU, ProQuest, Scopus, VLB, catalog table), built from one `BookRecord` per book; they replace
the old `generate_*` scripts and `ku_csv.py`. All take book IDs and `--source crawler` (default, langsci-press.org),
`--source toy FILE` or `--source csv FILE` (a catalog CSV, see the user guide):

| Script | Purpose | Extra |
| --- | --- | --- |
| `exports/generate_ebsco.py` | EBSCO eBooks template filled from the book data (`--template`) | `exports` |
| `exports/generate_ku.py` | KU **csv of all books published this year** (`--year` for another year, `--first-id` where the crawler starts; `--format xlsx` for the sheet); book IDs select books regardless of the year | `exports` |
| `exports/generate_proquest.py` | ONIX 3.0 (default) or 2.1 per book (`--onix 2.1`) for ProQuest; schema-valid | `exports` |
| `exports/generate_scopus.py` | ONIX 3.0 per book for Scopus; schema-valid | `exports` |
| `exports/generate_vlb.py` | ONIX 3.1 (short tags) per book for the VLB, written to `vlb_onix/`; schema-valid | `exports` |
| `exports/validate_onix.py` | Check ONIX files against the official EDItEUR schemas (`--fetch` downloads them once; 2.1 needs `java`) | `onix` |
| `exports/generate_catalog.py [--chapters]` | Tab-separated catalog table; `--chapters` adds chapter rows | `exports` |
| `exports/generate_distributors.py` | Scopus, ProQuest and EBSCO in one go, for the books published in a year (`--only`, `--onix`, `--template`) | `exports` |

Not migrated: `omp2yaml` (stays in `history/old/`), `onixtemplates` (replaced by `langsci.catalog.export.onix`) and the PDF extractors of
`imports/` (degruyter, OUP, JB; first attempts, not published). `imtvault/cldf2imtvault*.py` and `glottolog_newick.py` are ported
(`cldf2imtvault`, `langsci.imtvault.fromcldf`, `langsci.services.glottolog_tree`). The library modules `langsci.imtvault.{wikidatagraph,transitiveclosure,extractgll}`
run with `python -m langsci.imtvault.<name>`.

`LaTexAccents.py` (third-party, by Hayk Aleksanyan, no license) is no longer a script: `langsci.latex.accents` replaces it (written anew, without its code,
and checked against its output); `langsci.imtvault` uses it.

**Binaries**: one single-file Linux binary per command and per script (named like the script, without `.py`):
`python packaging/build_binaries.py --list | --outdir dist/bin | --smoke` (needs `pip install -e ".[all,build]"`),
see `history/notes/binaries_strategy.md`.
