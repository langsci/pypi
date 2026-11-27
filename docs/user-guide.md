# langsci user guide

Tools for Language Science Press: convert Word/OpenDocument manuscripts to LaTeX, clean and
check BibTeX files, check LaTeX sources against the LangSci guidelines. This guide covers the commands, the scripts and the
library; the other manuals: [package organisation](architecture.md), [download statistics](downloadstats.md),
[web services, installing them on a server, logs and monitoring](../web/README.md) (project `web/`). Overview: [README](../README.md).

- [Installation](#installation)
- [Commands](#commands): `doc2tex`, `normalizebib`, `eaf2cldf`, `flex2cldf`
- [Scripts](#scripts)
- [Press code](#press-code-catalog-services-imtvault)
- [Guideline checks](#guideline-checks-sanitylocal-and-sanitygit)
- [Using the library](#using-the-library)
- [What the tools never do, and what they leave to you](#rules-of-thumb)
- [Known limitations](#known-limitations)
- [Tests](#tests)

## Installation

Python 3.11 or newer (tested on 3.11, 3.12 and 3.13). From the repository root:

```sh
python -m venv .venv
.venv/bin/pip install -e ".[sanity,git]"       # in the top directory of the repository
```

| Extra | Needed for |
|---|---|
| `sanity` | Pillow: image checks in `sanitylocal` / `sanitygit` (`langsci.latex.sanity` cannot be imported without it) |
| `git` | GitPython: `sanitygit` |
| `online` | requests, beautifulsoup4: `langsci.catalog`, `langsci.services`, `langsci.imtvault`, and most press scripts |
| `wikidata` | wptools: `langsci.imtvault.wikidatagraph` |
| `exports`, `proofreading`, `bod` | extra packages of single press scripts, see `scripts/README.md` |
| `stats` | matplotlib: the plots of `downloadstats` (`langsci.downloads`), see `docs/downloadstats.md` |
| `test` | pytest and the above, to run the tests |

Without extras only the commands and the bib tools are available. After the install,
`import langsci` and the commands `doc2tex` and `normalizebib` work from any directory; there are
no symlinks and no `PYTHONPATH` to set.

External programs: **`pandoc`** (the default converter of `doc2tex`, no Java), **`w2l`** (Writer2LaTeX, Java; only with `--converter w2l`) and **`soffice`**
(LibreOffice, for `.docx`/`.doc` input with w2l; for `.odt` and `.doc` with pandoc; not needed for `.docx` with pandoc).

## Commands

All commands work on files in the **current directory**.

### `doc2tex FILE`

Converts `FILE.odt`, `.docx` or `.doc` to LaTeX.

```sh
doc2tex manuscript.docx
```

| Output | Content |
|---|---|
| `temporig.tex` | raw conversion by the converter |
| `temp.tex` | postprocessed text (what you usually edit) |
| `chapter.tex` | `temp.tex` inside a `langscibook` chapter skeleton |
| `figures/` | the pictures (`KEY-N.png`, ...), with the pandoc converter |
| `manuscript.tex`, `manuscript.odt` | intermediate files next to the input (with w2l; the `.odt` only for docx/doc) |

Two converters: `doc2tex [--key KEY] FILE` (the default, `--converter pandoc`: pandoc with the press's filter; the
styles of the document drive the markup, tables are lean `tabularx`, no Java; a docx is read directly, odt and doc files
go through LibreOffice first, because pandoc's own odt reader drops styles, underline and small caps) and `doc2tex --converter w2l FILE` (Writer2LaTeX, odt only, kept as an alternative). `--key` is the author key of labels and
picture names (`ex:KEY:1`, `figures/KEY-1.png`); without it the key is the surname in the author paragraph, else the first word of the file name.
The pandoc converter prints **notes** to standard error: the styles it did not know (a paragraph in such a style is a plain paragraph), figures without a caption
(they get the caption `please provide a caption`), pictures it could not convert (`%% drawing missing`). Unknown styles are added to `langsci/conversion/data/styles.csv`.
A damaged or password-protected file is not supported: the command ends with one message and exit status 1.
How to prepare a document, what each marker in the output means and what is left to do by hand: **[doc2tex manual](doc2tex-manual.md)**;
how the converter is built: [the pandoc route](doc2tex-pandoc-route.md).

Behaviour worth knowing:

- A `References` section at the end is turned into BibTeX entries inside a `verbatim` block, ready to be moved
  into `localbibliography.bib`. Lines that are not recognised as references are left as plain text.
- w2l writes characters it cannot represent as `[XXXX?]`. They are converted back. A character outside the
  Basic Multilingual Plane (e.g. an emoji) is written by w2l as a pair of surrogates and is restored as the
  real character. A single, unpaired surrogate cannot be stored; it is replaced by `UNICODESURROGATE`
  plus its hex code (e.g. `UNICODESURROGATED83D`). Search the output for `UNICODESURROGATE` and fix
  those places by hand.
- If IPA characters with diacritics were found, the first line of the output is a `% ATTENTION:` comment
  listing them. The diacritics may have been lost.
- w2l fails on some structures (OLE objects, indexes). It prints a Java stack trace; the conversion
  usually still produces a file. Check the result near such objects.
- There is no `--help`; the first argument is always the file name.

### `normalizebib FILE.bib [--restrict]`

Normalizes a BibTeX file and writes the result to **`sorted.bib`** in the current directory.

```sh
normalizebib localbibliography.bib
normalizebib localbibliography.bib --restrict   # only entries cited in chapters/*.tex
```

What it does: sorts the entries, sorts and lowercases field names, protects proper nouns (language, country,
city and ocean names) and capitalisation with braces, repairs page ranges (`12-14` to `12--14`),
completes some publisher addresses, rewrites keys of works with two or more authors
(`Smith2001` becomes `SmithDoe2001`; the old key is kept in `ids`, so `\cite{Smith2001}` still works), and
removes fields that are not wanted (abstract, keywords, ...). Messages about problems are printed to
standard output. Renamed keys are printed as pairs of lines.

Keys that already name the second author or say `etal` (`Cangemi.etal2015`, `Pierrehumbert.Pierrehumbert1990`) are left as they are.
A doi is written as the doi alone: `https://doi.org/10.1000/xyz` in the `url` or `doi` field becomes `doi = {10.1000/xyz}`, and an `url` is dropped
(with its `urldate`) if there is a doi. A date of access (in the note, behind the url, or in `urldate`) is written as `urldate = {YYYY-MM-DD}`
without words like "accessed" (`24.12.1999` and `3/4/2021` are read day first, `12/24/1999` month first); a text that is no date stays as it is.
Digits inside a doi or an address are never taken for a date.

Field values must be delimited by braces (`author = {Smith, John}`) or be one of two bare forms that end their
line: an integer (`year = 1999,`, `volume = 2,`; written back in braces) and, in the field `month`, one of the
macros `jan` ... `dec` (`month = jan,` becomes `month = {1}`; `month = {March}` and `{mar}` become `{3}` as well).
A value in quotation marks (`author = "Smith, John"`) is **not** interpreted: a message
`field author: value in quotation marks ("...") found` is printed and the record is copied unchanged. The same
holds for any other form (other macros, `#` concatenation, stray braces, a record without fields).
`deduplicate_bib.py` applies the same rules and prints the messages to standard error.

`--restrict` reads `chapters/*tex` for `\cite...{key}` commands and keeps only the cited records. An entry
counts as cited when its current key **or** one of the keys in its `ids` is cited.

Records are not deleted:

- an entry whose fields cannot be parsed is copied unchanged, and a message is printed;
- `@string`, `@comment`, `@preamble` are copied unchanged;
- only text without a single `=` counts as empty and is dropped;
- `--restrict` is the one deliberate exception.

Duplicate keys within the file are reported.

### `eaf2cldf FILE.eaf... [--out DIR] [--languages en,es | any] [--latex TYPE]` and `flex2cldf FILE.flextext... [--out DIR] [--latex TYPE]`

What the web service does at `/eaf2cldf` and `/flex2cldf`, on the command line: for every input file `NAME.csv` (the CLDF table `examples.csv`) and `NAME.tex` (LaTeX for `langsci-gb4e`) in DIR (default: the current directory).
`--languages any` switches the language detection off; `--gloss-tier`, `--transcription-types` and the other `--*-types` name tiers (ELAN), `--unglossed` adds the sentences that have no gloss (empty analyzed words and glosses), `--object-language` and
`--gloss-language` the FLEx languages; `--latex` is one of `examples`, `lines`, `columns`, `pages`, `translation`; `--no-primary-text`, `--standalone`, `--title`. A file that cannot be read is reported on stderr (exit status 1) and the others are converted; a file without any glossed sentence writes nothing.
Details of the readers: "ELAN files" and "FLEx text exports" below. For a whole directory of ELAN files use `eafsurvey` first.

## Scripts

Plain scripts in `scripts/`, run as `python scripts/<group>/<name>.py`. They import the installed
`langsci` and depend on the current directory.

| Script | Usage | Result |
|---|---|---|
| `bibscripts/dezoterorize.py` | `python dezoterorize.py FILE.bib` (run in the directory of `FILE.bib`) | Turns Zotero keys (`nordhoff_unicode_2025`) into LangSci keys (`Nordhoff2025`), keeping the old key in `ids`. Writes `new.bib` (step 1 only) and `new_FILE.bib` (final). |
| `bibscripts/deduplicate_bib.py` | `python deduplicate_bib.py FILE.bib > out.bib` | Prints the bib file with duplicates merged (see below). |
| `textools/autoindex.py` | run in the project directory | Reads `locallanguages.txt`, `localsubjectterms.txt` and `chapters/*tex`; wraps language names in `\ili{}` and terms in `\isi{}`; writes `indexed/`. Lines with `section{`, `caption{`, `chapter{`, `addplot{`, `subfigure{`, `node{` are not touched. Names with parentheses are refused. |
| `textools/fixindex.py` | `python fixindex.py [TYPES [BASENAME]]` | Fixes the sort keys of `main.adx`, `main.ldx`, `main.sdx` **in place** (`TYPES` is any of `a`, `l`, `s`; default `a`, basename `main`). The original is kept as `main.ldx.bak`. A line that cannot be parsed is kept and a `WARNING` is printed. |
| `textools/sanitylocal.py` | `python sanitylocal.py [DIR [CODE ...]]` | Guideline check of a local project, see next section. |
| `textools/sanitygit.py` | `python sanitygit.py URL [TOKEN]` | Clones or pulls a GitHub (`langsci/NN`) or Overleaf repository, then runs the same checks. Needs the network and the `git` extra. |
| `textools/LaTexAccents.py` | replaced | Third-party code by Hayk Aleksanyan without a license. Now `langsci.latex.accents.decode_accents`, written anew (`\i` under accents, accents of any letter, no stray characters); used by `langsci.imtvault`. |

**`deduplicate_bib.py`**: records with the same year and author whose titles are identical (apart from
braces) or one contained in the other are merged. The first record keeps its key and type; for every other
field the longer value wins, a title with more braces is preferred; the key of the dropped record (and its
`ids`) is added to `ids`. Records that cannot be compared (with `crossref`, or without year, title or
author; `@string`, ...) are printed unchanged at the end. **Only the fields `author, year, title, journal,
volume, number, pages, editor, address, publisher, url, doi, note, addendum, booktitle, edition,
howpublished, month, series, ids` are printed; other fields (isbn, keywords, ...) are dropped.** Check the
result before replacing your bib file.

## Guideline checks (`sanitylocal` and `sanitygit`)

```sh
python scripts/textools/sanitylocal.py PROJECTDIR [CODE ...]
```

Checks `main.tex`, `local*` files (`localbibliography.bib`, `localcommands.tex`, ...), `chapters/*.tex`,
and the images in `figures/`. For every finding it prints the line number (**counted from 0**: the first line of
a file is line 0), the offending text and the message:

```
./chapters/ch1.tex, 2 possible errors found.
     818734398 0: … et al.… 	Please use the citation commands \citet and \citep
     576965416 1: …\section{… 	All sections should have a \label. This is not necessary for subexamples.
```

- The long number is the **error code**: it identifies the message (the same message always has the same
  code). Pass codes after the directory to suppress a message: `sanitylocal.py . 818734398 126435714`.
- A line containing `\chk` is treated as checked and skipped.
- Comments (`%` not preceded by a backslash) are ignored.
- The dash rules (`-` instead of `--` in ranges, `---`) leave alone what is not prose: the arguments of `\cline`, `\cmidrule`, `\label`, `\ref` and its relatives (`\tabref`,
  `\REF` ...), `\includegraphics`, `\url`, `\href`, the keys of citations (`\citet{Smith1999-2000}`; a page range in `\citet[12-14]{...}` is still reported), and every line in
  a `tikzpicture`, `axis` or other pgfplots/tikz environment.
- A year is not questioned ("Please check whether this should be part of a bibliographic reference") when it follows a capitalised word that is no author: `In 1999`, `November 2000`,
  `Seit 2000`, `Windows 2000`. The list is `CAPITALISED_BEFORE_YEAR` in `langsci/latex/texpatterns.py`; it deliberately leaves out words that are also surnames
  (`May`, `March`, `Winter`, `Spring` ...), because `Winter 1999` can be a citation. The conversion of a manuscript (`doc2tex`) uses the same list: `In 1999` does not become `\citealt{In1999}`.
- Characters outside the usual range are listed once per file as "uncommon character".
- The rules are regular expressions applied **line by line** (38 for tex, 17 for bib files), for example:
  `et al.` instead of `\citet`; `-` instead of `--` in ranges; `\hline` instead of `\midrule`; manual
  `\vspace`, `\newpage`, `\small`; floats with `[h]`; sections without `\label`; unbalanced capitalisation in titles
  and examples; `\texttipa`/`\textipa`; address with more than one place, `et al.` in author fields,
  subtitles without protected capitals in bib files. See `TexFile.antipatterns`, `TexFile.posnegpatterns`
  and `BibFile.antipatterns` in `langsci/latex/sanity.py`.
- Images: width below 1500 px without dpi information is reported as an estimated resolution below
  300 dpi at full text width; if the file has dpi information, a value below 72 is reported.

Findings are hints, not verdicts: a rule matches text, not meaning.

## Using the library

```python
from langsci.bib.bibtools import normalize, Record
from langsci.latex.sanity import SanityDir, TexFile, BibFile, ImgFile
from langsci.latex.asciify import asciify
from langsci.latex.delatex import dediacriticize
from langsci.conversion.convertertools import convert, Document
```

**Normalize a bib file**

```python
text = open("localbibliography.bib", encoding="utf-8").read()
out = normalize(text)                                   # whole file
out = normalize(text, inkeysd={"Smith2001": True}, restrict=True)   # only cited keys
```

`normalize(s, inkeysd=None, restrict=False, split_preamble=True)` returns the new file content. With
`split_preamble=False` the text before the first entry is treated as an entry. Each call tracks duplicate
keys separately.

**Parse a plain-text reference**

```python
Record("Smith, John. 2001. The grammar of English. Cambridge: Cambridge University Press.").bibstring
# '@book{Smith2001,\n\taddress = {Cambridge},\n\tauthor = {Smith, John}, ...'
```

Text that is not recognised as a reference is returned unchanged (`bibstring` equals the input).

**Check a project**

```python
d = SanityDir("project", ignorecodes=[])    # codes as strings
d.check()
d.printErrors()
errors = TexFile("project/chapters/ch1.tex")
errors.check()
[(e.linenr, e.name, e.msg) for e in errors.errors]
```

**Convert a document**

```python
doc = convert("/data/ms/manuscript.docx", wd="/tmp/work")   # tmpdir defaults to the file's directory
doc.text        # raw w2l body       doc.modtext   # postprocessed
doc.papertext   # modtext in a chapter skeleton
doc.ziptex(skeletondir="/srv/skeleton", outdir="/srv/overleaf", workdir="/tmp/work")
doc.zipfn       # name (a UUID) of the zip archive that was moved to outdir
```

`convert` runs `soffice` (docx/doc) in `tmpdir` and `w2l` in `wd`; it **does not change the working directory
of your process**. `ziptex` copies the skeleton project to `workdir/skeleton`, adds the converted text and
definitions, zips it and moves the archive to `outdir`. The default skeleton is the LangSci LaTeX skeleton that comes with the package
(`langsci/conversion/skeleton`: `langscibook.cls`, `main.tex`, ..., without the fonts); the other defaults are the old server paths
(`/var/www/wlport`, `/tmp`).

Module-level state is gone; calls do not influence each other.

## Press code: `catalog`, `services`, `imtvault`

Install with `pip install -e ".[online]"` (`wikidata` adds `wptools`). None of this is needed for the commands.

- `langsci.catalog`: parses book pages of langsci-press.org (`langscipressorg_webcrawler`: citation, ISBNs,
  chapters, blurb, biosketches), book metadata tables (`catalogmetadata`), ID <-> title (`titlemapping`).
  `langsci.get_pdf(ID, directory=".")` downloads the PDF of `langsci-press.org/catalog/book/ID` from Zenodo to
  `<digital ISBN>.pdf` (e.g. `9783961105298.pdf` for book 503), checks the Zenodo checksum when it can, and returns the path;
  it raises `PdfError` for a book that does not exist, has no digital ISBN yet or has no PDF.
- `langsci.services`: Glottolog lookups (`webglottolog`: name -> glottocode -> ISO 639-3, countries, coordinates)
  and Zenodo registration (`zenodo`).
- `langsci.imtvault`: extracts all interlinear glossed examples from the books, enriches them with entities
  (Wikidata IDs from a GROBID/NERD service, ancestors from a tailored copy of the Wikidata ontology) and with
  Glottolog data, and prepares JSON for import into an external Lucene store (the store is not part of this
  project). Two routes lead into it, and a book takes only one: the tex files of the books of the press (`extractgll`) and the
  tables of examples of everything else (`cldf2imtvault`).
  - `interlinear.gll`: one example (source words, glosses, translation, citation, categories, entities).
  - `named_entities`: NERD lookup. Wikidata IDs in `misextractions` are a **blacklist**: NERD
    over-extracts sitcoms, radio stations and other pop-culture items, and these IDs are never assigned to an
    example. Reads `entitiestitles.json` and `closure.csv` from the current directory when first needed.
  - `wikidatagraph` (`python -m langsci.imtvault.wikidatagraph`, needs network and `wptools`): collects all superclasses (and,
    for the starting IDs, classes they are instances of) in `superclasses.json`. IDs in `wikidata_exclude` are not followed.
  - `transitiveclosure` (`python -m langsci.imtvault.transitiveclosure`): `superclasses.json` -> `closure.csv`.
    The ontology has loops; the known ones are skipped (`KNOWN_LOOPS`), any other loop stops with `OntologyLoopError`.
  - `extractgll` (`extractgll DIR`): see "Example JSON" below.
  - `fromcldf` (`cldf2imtvault FILE`): the examples of the other sources (INEL, Glossa, CLLD, **Open Text Collections**:
    `--otc N`) from a CLDF `examples.csv`: the second route into IMTVault, see "Examples of other sources" below.
  - `langsci.services.glottolog_tree`: the ancestors of every glottocode from the Newick tree of Glottolog, offline.

### Per-book data: metalanguage, one-language books, editions, license

`langsci/catalog/data/books.csv` (UTF-8 CSV, edit it in a spreadsheet) lists the books that differ from the defaults
(English, no single object language, not superseded, CC-BY 4.0); `metalanguages.csv` gives glottocode and name of each
metalanguage. Columns: `metalanguage` (ISO 639-3), `object_iso`/`object_glottocode`/`object_name` (**only** for books
that treat exactly one language, e.g. "A grammar of Turkish": all examples are assumed to be in that language),
`superseded` / `superseded_by` (second editions), `license`, `note`, `series` (only "Open Text Collections", for the volumes of that
series: `Book.otc`; they are not harvested by `extractgll`). Python: `langsci.catalog.books.book(ID)`.

### Example JSON for the Lucene/CLDF store

    extractgll DIR [--out langscijson] [--rightsholders FILE] [--bibs DIR] [--cache DIR] [--no-cache] [--no-entities] [--parents]

DIR holds one directory per book ID with its tex files (and optionally `abbreviations.tex`) and a file
`rightsholders.csv` (columns `id,rightsholder`; the citation of the book, e.g. "Schrock, Terrill (ed.) 2017. The Ik
language: ... Berlin: Language Science Press."). Writes `langscijson/cldfexamples<provider><ID>.json` per book.
Which books are skipped is persisted in `books.csv`, not checked on the fly: superseded books (`superseded`, `superseded_by`),
books whose `license` is not CC-BY and the volumes of **Open Text Collections** (`series`) are skipped; IMTVault gets the
examples of the latter through the OTC route only, never also from the TeX sources. `book_metalanguage` is a glottocode from the book data. The language of an
example is the `\ili{}` name looked up in Glottolog; in a book about one language every example is assumed to be in that
language unless `\ili{}` names another language that Glottolog resolves. NERD (GROBID, localhost:8090) provides the
entities. `integrate_entities.py` then adds the Wikidata ancestors from `closurejson/`. The shape of an example is
`langsci.imtvault.schema` (`validate(example)`), derived from the sample `tests/data/imtvault/cldfexampleslangsci98.json`.

### Examples of other sources: `cldf2imtvault`

    cldf2imtvault [FILE] [--out langscijson] [--otc N] [--contributions FILE] [--cache DIR] [--glottolog-tree FILE]
                  [--no-entities] [--no-parents] [--overwrite] [--sources FILE_OR_DIRECTORY]

The second route into IMTVault, for everything that is not a book of the press: INEL corpora, Glossa articles, CLLD datasets
and the **Open Text Collections** (`--otc N` for volume N; their books are skipped by `extractgll`). `FILE` (default
`examples.csv`) is a CLDF table of examples with the columns `ID`, `Contribution_ID` (`inelselkup12`, `glossa4567`, `cldf1`),
`Language_ID` (glottocode), `Analyzed_Word`, `Gloss`, `Translated_Text`, `Meta_Language_ID`, `Abbreviations` (JSON) and
`Source`; one JSON file `langscijson/cldfexamples<contribution>.json` per contribution, the same shape as `extractgll` writes
(`provider` is the source). **`doc_URL` and `licence` are per provider** in `langsci/imtvault/data/providers.csv`: `langsci` and `glossa` have a URL
per document (`{doc_ID}` in the template), the others one generic URL for all their records (INEL: the page of the corpus); a provider
that is not in the file, or whose cell is empty, stops the run with the name of the file (the URL of the Open Text Collections is
not entered yet). **`rightsholder` is the citation of the document**, the attribution that the licence asks for (not a legal person; there is no copyright
field): `langsci/imtvault/data/citations.csv` (the INEL corpora, the volumes `otc1`..`otc9`) or `--contributions` (`ID,Citation`); a contribution
without one is skipped, never written with an unknown rightsholder. `citation` is where the example comes from (`Source`). For a
new volume add `otcN`. The answers of Glottolog and NERD are kept in `countrycache.json`, `coordscache.json` and
`nercache.json` (`--cache`); the ancestors of a language come from the Newick tree of Glottolog (`--glottolog-tree`, or
`ancestors.json` made by `python -m langsci.services.glottolog_tree tree_glottolog_newick.txt ancestors.json`), else from its web
pages. Existing files are skipped (`--overwrite`). The details are in the docstring of `langsci.imtvault.fromcldf`.

**`bibstring` and the keys of the books.** `citation` is the key as it stands in the tex file (`\citep[12]{schrock:ed:17}`) or in `Source`; a key means something in
**one bibliography only** (`Smith2000` is another work in every book; within a book keys are unique). `extractgll` therefore reads the bibliography of
the book (`DIR/<ID>/localbibliography.bib`; for a book that calls its bibliography otherwise the files that its `main.tex` names, `\bibliography{...}` or
`\addbibresource{...}`; failing that `NNNN.bib` in `--bibs`) and `cldf2imtvault` the one of the dataset (`--sources sources.bib`, or a directory
with one `CONTRIBUTION.bib` per contribution): the example gets the normalised BibTeX record of the cited source as `bibstring` (the same normalisation
as `normalizebib`, so the capitals of names in titles are protected: `{English}`). **A book without bibliography, a key that is not in it and a record
that `normalizebib` does not parse (quotation marks instead of braces, a `%` comment after the key) leave the example with the raw key and without
`bibstring`**; the run reports the keys. The bibstrings of a book are kept in a JSON file (`--cache`, default `bibstringcache/<ID>.json`; `--no-cache`)
together with the SHA-256 of the bibliography and of the code that made them (`bibtools`, `bibpatterns`, `bibnouns`, `latex.accents`): the next run reads
the file (the 309 bibliographies of the press: 3 minutes the first time, 0.3 seconds the second) and makes it again only for a book whose bibliography was
edited, or after a change of the code, a noun added to `bibnouns` for instance. Every example also has `licence_spdx` (`CC-BY-4.0`, `CC-BY-NC-SA-4.0`; `langsci.imtvault.providers.spdx`)
next to the `licence` URL.

### Distributor exports (EBSCO, KU, ProQuest, Scopus, VLB, catalog table)

Built from one record per book (`langsci.catalog.record.BookRecord`), filled from langsci-press.org (`--source crawler`,
default) or from a CSV catalog (`--source csv FILE`; `--source toy FILE` is the same, used for the invented test books):
`FILE` has one book per row, `FILE_creators.csv` the authors and editors in order, optional `FILE_chapters.csv`; the columns
are listed in `langsci/catalog/recordsources.py`, an example is `tests/data/toy_catalog.csv`. Metalanguage (written as ISO 639-2/B
in the exports), license and editions come from `books.csv`.

    generate_ku                                           ku.csv: all books published this year (--year 2025 for another year)
    generate_ku --format xlsx --year 2025                 KU_Language_Science_Press.xlsx
    generate_distributors --year 2025                     scopus/, proquest_onix3/, ebsco_langsci.xlsx in one go (--only, --template)
    generate_ebsco --template EBSCO_MDSS_v19.2_Master.xlsx 16 17      ebsco_langsci.xlsx
    generate_proquest --onix 2.1 16 17                    proquest_onix2/<isbn>.xml
    generate_vlb 16 17                                    vlb_onix/<isbn>.xml

Without book IDs, `generate_ku` and `generate_distributors` take the books published in `--year` (default: this year). With
the crawler source the IDs come from the `year` column of the table that `generate_catalog` wrote (`catalog.csv`, or
`--catalog FILE`), so only those pages are fetched; run `generate_catalog` first. Without that table the IDs are tried one
after the other from `--first-id` (slow).

Books without a digital ISBN are skipped (and listed); superseded books are exported like the others. Not on the website, hence
empty with the crawler source: PDF URL, page count, ORCID, series number, funding.

#### ONIX profiles and validation

The ONIX files for ProQuest (3.0 and 2.1), Scopus (3.0) and the VLB (3.1, short tags) are made by one engine
(`langsci.catalog.export.onix`). What differs between consumers is a `Profile` (`langsci.catalog.export.onixparts`): addressee,
release (`"3.0"`, `"3.1"`, `"2.1"`), tag dialect (`REFERENCE` or `SHORT`), product form and measures, subject schemes, whether
biographies, ORCID, cover and related print editions are included, the open access text, and so on. `proquest.py`, `scopus.py`
and `vlb.py` each consist of one profile and a `write_*` function. A new consumer is a new profile:

    from langsci.catalog.export.onix import Profile, write_onix
    from langsci.catalog.export.onixtags import SHORT
    EXAMPLE = Profile(addressee="Example Library Service", release="3.1", dialect=SHORT, biographies=False, cover=False)
    write_onix(records, "example_onix", EXAMPLE)     # one <digital ISBN>.xml per book

The generators write reference tag names; the short tags come from a table (`onixtags.SHORT_TAGS`) that a test compares with the
EDItEUR schema. `validate_onix example_onix/` checks files against the official schemas: ONIX 3.0 and 3.1 with XML Schema (the files
carry the ONIX namespace), 2.1 with the DTD (needs `java`: libxml2 cannot use that DTD). The schemas are not part of this
repository: `validate_onix --fetch` downloads them once into `~/.cache/langsci/onix` (or `$LANGSCI_ONIX_SCHEMAS`); needs `lxml`
(extra `onix`). The tests that validate every generated file skip themselves when the schemas are missing. The validator checks structure,
element order and code lists, not whether the content suits the consumer.

### Standalone binaries

`python packaging/build_binaries.py --outdir dist/bin` builds one Linux binary per command and script, `--package dist/download`
collects them with `README.txt`, `SHA256SUMS` and a tar.gz for download (see `scripts/README.md`).

## ELAN files: `langsci.elan`

The glossed sentences of an ELAN file (`.eaf`) as a CLDF table and as LaTeX for `langsci-gb4e`. Extra `elan` (`lxml`, `langdetect`); the web service offers it at `/eaf2cldf` (`web/docs/webapp.md`).

```python
from langsci.elan import ElanFile
from langsci.igt import to_csv, to_tex

eaf = ElanFile("text.eaf")                    # ElanError if it is not an ELAN file
eaf.populate(major_languages=("en", "es"))    # the languages of the translations; None: no language detection
rows = eaf.examples()                         # list of Example; gloss_tier="gl@A" names the gloss tier
open("examples.csv", "w", encoding="utf-8").write(to_csv(rows))
open("examples.tex", "w", encoding="utf-8").write(to_tex(rows, output_type="examples"))
```

- **Tiers are recognised by the name of their linguistic type**, not by their position in the tier hierarchy. The names met so far are in `src/langsci/elan/data/tier_types.csv`
  (`kind,linguistic_type`: add a row for a new one); `populate(gloss_types=("mystery",))` and the other `*_types` arguments name types for one call. `eaf.tier_overview()` lists the tiers of a file with their types.
- A **translation** tier must be in one of `major_languages` (default `("en",)`; detected with `langdetect`, seeded, so the same file always gives the same answer), averaging at least 1.5 words per annotation (words are counted between
  spaces; in Chinese, Japanese and Thai, which have none, two characters make a word); a **transcription** tier in one of the languages is not taken (it is the translation) and neither is a tier of running numbers.
  `ADDITIONAL_LANGUAGES` (web form and command: `additional`) are English, Portuguese, Russian, Indonesian, Chinese (`zh-cn`, `zh-tw`) and Arabic; `langdetect` has no profile for Tok Pisin, which it takes for Tagalog, so it is not in the list.
  `languages_from_text("en,pt")` reads such a field. `major_languages=None` (in the web form: `any`) switches the detection off: the linguistic type alone decides
  (for text in which no language can be detected, and for a result that does not depend on `langdetect`). Without a gloss tier of a known type there are no examples.
- **Sentences without glosses are left out** (by decision of the maintainer). `eaf.examples(include_unglossed=True)` (web form: *also the sentences that have no gloss*; command: `--unglossed`) adds them as rows with empty
  `analyzed_word`, `gloss` and `lgr_conformance`. **The sentences are the annotations of the tier that the translation tier hangs under** (maintainer's rule; if that tier holds only numbers, or there is no translation, a transcription tier:
  one that looks like sentences (more than 1.2 words per annotation) rather than like words, then the one closest to the root, then the one with most text; `eaf.tiers_used["sentence"]`); a glossed row stands in for its sentence;
  sentences with no text give no row. In LaTeX such a row is the text and the translation without `\gll` (an empty `\gll` does not compile). On the 6,673 sample files the switch raises the number of files with rows from 1,174 to 5,552.
  Where every word has its own translation (elicitation files), the rows of the glossed examples are words: that is not corrected (maintainer's decision; the Teop files are being investigated).
- A row is `Example(id, primary_text, analyzed_word, gloss, translation, comment, lgr_conformance)`: words and glosses are tab separated, morphemes hyphen or equal-sign separated;
  `MORPHEME_ALIGNED` if every word has the hyphens and equal signs of its gloss, else `WORD_ALIGNED`; `PRIMARY TEXT NOT RETRIEVED` and `TRANSLATION NOT RETRIEVED` where nothing was found.
- The XML is read **without entities and without network access**, so that an uploaded file cannot read files or fetch URLs; broken references (loops, parents that do not exist) leave the annotation out.
- `to_tex(rows, output_type=..., orthographic_line=True, standalone=False, title="")`: output types `examples` (numbered gb4e examples, glosses in small capitals), `lines`, `columns`, `pages`, `translation`;
  special characters (`\ _ & # $ % { } ^ ~`) are escaped, a word with a space is put into braces.

Derived from the author's package `eldpy` (the ELAN part only; the archive code, the corpus analysis and the linked-data code are not part of `langsci`). On the 155 sample files the rows are identical to the original's,
for two settings of the translation languages (`tests/corpus/test_elan_corpus.py`); the differences are in `history/notes/findings.md` (F62, F63). The rows and the writers (`Example`, `to_csv`, `to_tex`) are in `langsci.igt`.

**Sharing ELAN files without the text.** `scripts/elantools/cleanse_eaf.py INPUT_DIR OUTPUT_DIR --salt SECRET` copies every `.eaf` of a directory and replaces the words of the annotations by letters from a salted
hash (the same word always gives the same letters, so repetitions, glosses and tier structure survive; length, capitalisation and punctuation are kept), empties names and paths, and numbers the participants P1, P2, ...
(per file). Without `--salt` the letters become `x`, with `--empty` the text is removed. It needs only Python 3.8 and can be copied as a single file.

### What to expect from real files

On 6,673 files from endangered-language archives (`history/notes/eaf_investigation_and_plan.md`): none made the reader fail (a file that is not an ELAN file gives `ElanError`), 17.6 % gave examples (82,712 in all), 59 % of the distinct
files have no glossing at all (a transcription and a translation, no word or morph tiers), and in 18 % of the examples a *word* is the unit instead of a sentence (the word tier is a time subdivision). If `examples()` is empty,
`tier_overview()` shows what the file has; the usual cause is a gloss tier whose linguistic type is not in `tier_types.csv`.

## FLEx text exports: `langsci.flex`

The phrases of a FLEx text export (`.flextext`) as the same rows (`langsci.igt.Example`). Extra `flex` (`lxml`); the web service offers it at `/flex2cldf`.

```python
from langsci.flex import read_examples
from langsci.igt import to_csv, to_tex

rows = read_examples("texts.flextext")        # FlexError if it is not a FLEx export; object_language="nv", gloss_language="en" if the guess is wrong
open("examples.csv", "w", encoding="utf-8").write(to_csv(rows))
```

- One row per `phrase` of every `interlinear-text`. The **ID** is the abbreviation of the title of the text (else the title) and the phrase number (`segnum`, in any language; if there is none the phrases are counted).
- **Analyzed words** and **glosses** are the morphs of a word joined as FLEx writes them (`sha-da-yiłkaah`); a gloss of an affix gets the hyphen, a clitic is attached with `=`, a morph without gloss shows `***` (so that
  form and gloss have the same hyphens). A word without morphs gives its own text and gloss; punctuation is only in the primary text, which is put together from the words and the punctuation marks of the phrase.
- The **translation** is the phrase's `gls` item (in the language of the glosses, else in any); `note` items are the comment.
- Derived from the conventions of `cldflex` (F. Matter, Apache 2.0): of 309 words of its test file 292 are identical, 16 of the 17 differences are the clitics, which `cldflex` lists as separate word forms. The problems reported
  in its issues (#1 clitics doubled, #2 phrase number in the wrong language, #3 Glottolog needed, #4 no phrase number, #5 undeclared dependencies) do not arise (`history/notes/eaf_investigation_and_plan.md`, section 5).
  Not part of it: LIFT dictionaries and word lists, links to a lexicon, the CLDF dataset writer.

## Rules of thumb

- **Records are never deleted** by `normalizebib` or `deduplicate_bib` (except `--restrict`, and empty text).
  Anything that cannot be handled is copied unchanged with a message.
- **Keys that change keep the old key in `ids`**, so existing `\cite` commands keep working with biblatex.
- Output of `doc2tex` is a **first draft**: check for `UNICODESURROGATE`, for `\biberror{...}` markers
  (missing title, volume, pages in bib records) and for the `% ATTENTION` line.
- Run the tools on a **copy** or under version control. `fixindex.py` overwrites (with `.bak`), `normalizebib` and
  `dezoterorize` write new files in the current directory.

## Known limitations

- Plain-text reference parsing is regular-expression based and deliberately strict. Unusual styles stay as text.
- `doc2tex` with w2l depends on Java and writer2latex; some Word/OpenOffice structures (OLE objects, index tables) are not converted. The pandoc converter
  does not convert drawings, shapes, charts, formulas that are pictures, or colour (see the manual, section 4).
- Sanity rules work on single lines; multi-line constructs are not understood.
- `deduplicate_bib.py` drops fields outside its list (see above).
- One conversion step ("remove marked up white space and punctuation" in `getModtext`) never matches because
  of a regex bug; fixing it would change the output (`history/notes/findings.md`, F19).
- The press modules (`catalog`, `services`, `imtvault`) are only as good as their inputs. The crawler reads
  langsci-press.org, whose HTML is unstable (the "Cite as" block is to return); it is tested on a synthetic page only.
  `omp2yaml` is not migrated (`history/notes/findings.md`).

## Tests

```sh
.venv/bin/pip install -e ".[test]"
.venv/bin/python -m pytest tests                 # default suite, a few seconds
.venv/bin/python -m pytest tests -m corpus -o addopts=""   # opt-in, needs test_input/ and .venv-old
```

- `tests/characterization`: outputs recorded from the old code (golden files; the old code is in `history/old/`). For the old code, use a
  separate venv without `langsci` (`python -m venv .venv-old`, install pytest, Pillow, GitPython) and run
  with `LANGSCI_TARGET=old`.
- `tests/test_sanity_rules.py`: one flagged and one clean line per guideline rule.
- `tests/corpus`: mass tests on a private corpus (`test_input/`, not in git), comparing old and new code.
- Tests that need `w2l`, `soffice` skip themselves when the program is missing.
- `tests/test_catalog.py`, `test_imtvault.py`: offline. The press site is not contacted; the HTML in
  `test_catalog.py` is synthetic and encodes what the crawler expects from an OMP book page.
- `tests/test_layering.py`: the subpackages may only import each other as shown in [architecture.md](architecture.md) (the core must not import the press code).
- `tests/test_docs.py`: every link in the Markdown files of the package and every `src/...`, `docs/...`, `tests/...` path named in them exists.
