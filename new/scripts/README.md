# Secondary scripts

Plain scripts; they import the installed `langsci` package (`pip install -e new/`) and
work on files in the current directory. The central tasks are installed commands
instead: `doc2tex` and `normalizebib` (see `src/langsci/cli/`).

`textools/sanitylocal.py` needs Pillow and `textools/sanitygit.py` needs GitPython:
`pip install -e "new/[sanity,git]"`.

| Script | Purpose |
| --- | --- |
| `bibscripts/deduplicate_bib.py FILE.bib` | Print a bib file with duplicate records (same author, year, similar title) merged |
| `bibscripts/dezoterorize.py FILE.bib` | Turn Zotero keys (`name_topic_2025`) into LangSci keys (`Name2025`); writes `new.bib` and `new_FILE.bib` |
| `textools/autoindex.py` | Add `\ili{}`/`\isi{}` index markup to `chapters/*.tex` using `locallanguages.txt` and `localsubjectterms.txt`; writes `indexed/` |
| `textools/fixindex.py [TYPES [BASENAME]]` | Fix sorting of the XeLaTeX index files `main.adx/.ldx/.sdx` in place (backup: `.bak`) |
| `textools/sanitylocal.py [DIR [CODE...]]` | Check a local project directory against the LangSci guidelines |
| `textools/sanitygit.py URL [TOKEN]` | Clone/pull a GitHub or Overleaf repository and run the sanity checks (needs network, GitPython) |

Press scripts (they use `langsci.catalog` and `langsci.services`, i.e. the `web` extra: `pip install -e "new/[web]"`).
The crawler parses langsci-press.org, which currently renders incorrectly: the scripts then print
`could not retrieve citeinfo` or fail. Network is needed for all of them.

| Script | Purpose | Extra |
| --- | --- | --- |
| `omptools/getforthcoming.py` | Print title and creators of the forthcoming books (IDs 300-499) | `web` |
| `omptools/proofreadingqueue.py ID...` | Print the HTML list item of each book for the proofreading page | `web` |
| `omptools/refubium.py ID...` | Print title, series, creators, DOI and URL of each book (Refubium deposit) | `web` |
| `omptools/wikicite.py ID` | Print a Wikipedia `{{Cite book}}` reference for a book | `web` |
| `exports/generate_catalog.py [--chapters]` | Tab-separated catalog of all books, written to `catalog.csv` (`catalog_chapters.csv` with `--chapters`) | `web` |
| `exports/generate_ebsco.py` | Fill `ebsco_langsci.xlsx` from the template `EBSCO_MDSS_v19.2_Master.xlsx` (reads both from the current directory; fetches pdfs) | `exports` |
| `exports/ku_csv.py` | KU catalog as csv | `web` |
| `proofreadingtools/assignproofreaders.py GITHUBID AUTHOR` | Template e-mails for community proofreaders from `chapternames` and `assignments` | none |
| `proofreadingtools/proofreadingdensity.py ID` | PaperHive comments per page of a book: `ID.tsv` and a plot | `proofreading` |
| `proofreadingtools/proofreading_email.py` | Print the e-mail asking proofreaders to take chapters, built from the catalog entry, `localmetadata.tex`, `main.pdf` and `main.toc` | `proofreading` |
| `zenodotools/registerzenodo.py [OFFSET [COMMUNITIES]]` | Register a book and its chapters with Zenodo. Reads the token from `zenodo.token` in the current directory (never commit it) | `web` |
| `bodtools/bodxml2.py ID [EDITION]` | Book-on-demand ordering files: `bod/<ISBN>_MasteringOrder.xml` and a zip per softcover/hardcover (needs `Bookblock.pdf`, cover pdfs, optional `colorpages`) | `bod` |
| `paperhivetools/analyzepaperhive.py` | PaperHive comment statistics for book IDs 16-349; writes `paperhive.json` | `web` |
| `imtvault/integrate_entities.py` | Merge `langscijson/*.json` with `closurejson/*.json` into `fulljson/*.json` (see F30 in `notes/findings.md`) | none |

Not migrated (maintainer's priorities, 2026-11-05): the ONIX generators (`generate_proquest`, `generate_scopus`,
`onixtemplates`), `omp2yaml` (stays in `old/`), `imports/` (degruyter, OUP, CUP, INEL), and
`exports/generate_ku.py`, which imports `get_download_url`, a function that no longer exists
(F39). The library modules `langsci.imtvault.{wikidatagraph,transitiveclosure,extractgll}` run with
`python -m langsci.imtvault.<name>`.

`LaTexAccents.py` (third-party, by Hayk Aleksanyan, unmodified) is no longer a script: it moved to
`src/langsci/_vendor/LaTexAccents.py` and is used by `langsci.imtvault`.
