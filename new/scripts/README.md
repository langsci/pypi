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
| `textools/LaTexAccents.py` | Converts LaTeX accents to UTF-8. Third-party code by Hayk Aleksanyan, kept unmodified |
