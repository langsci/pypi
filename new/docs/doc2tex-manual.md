# doc2tex manual: from a Word or LibreOffice file to LaTeX

For authors and for the office. It describes the **pandoc converter** of `doc2tex`, the default since 2026-11-18. The former converter, Writer2LaTeX (`w2l`, `--converter w2l`, odt only, kept as an alternative), is
described in the [user guide](user-guide.md#doc2tex-file); where the two differ this manual says so. For the code behind it see
[the pandoc route](doc2tex-pandoc-route.md).

**What it is for.** `doc2tex` turns a manuscript into a first LaTeX draft in the form Language Science Press uses: sections, notes, tables, figures,
numbered examples with glosses, citations, and the reference list as BibTeX. It is a *first draft*: you check it and finish it by hand. The better the
document is prepared (styles, see below), the less there is to finish.

## 1. Using it

### In the web application

Open the service (the address of your installation; for the office it is `https://langsci.press/services/`; `…/doc2tex/` works too), choose the file (`.docx` or `.odt`), optionally pick the converter and write an
author key, and press **Convert**. The result page shows

- **Notes on the conversion**: what the converter could not decide or convert (section 5 explains each note);
- four texts in tabs: **book** (for a monograph), **chapter** (for a chapter in an edited volume), **preamble** (packages and commands to copy into
  `localcommands.tex`), **expert** (the raw output of the converter, rarely useful);
- **Open the project in Overleaf** and **Download the project as a zip**: the LangSci skeleton with your chapter in `chapters/` and the pictures in `figures/`.

Results are kept for a day. Your file itself is not kept.

### On the command line

```sh
doc2tex [--key smith] manuscript.docx
```

writes into the current directory `temporig.tex` (raw conversion), `temp.tex` (the text to edit), `chapter.tex` (`temp.tex` in a chapter skeleton) and
`figures/` (the pictures). The notes of the converter go to standard error. A file that cannot be read ends the command with one message and exit status 1.

### The author key

The key is part of every label and picture name: `\label{ex:smith:1}`, `\label{fig:smith:2}`, `figures/smith-2.png`. Use the surname in lower case, letters and
digits only (web: `a-z`, `0-9`, at most 30 characters, first a letter). Without a key it is taken from the author paragraph of the document, else
from the first word of the file name.

## 2. Preparing the document

The converter reads the **styles** of the document, not its appearance. Text that is only *formatted* to look like a heading is plain text for it. Use
paragraph styles, from the list below. The press styles are in the LangSci Word and LibreOffice templates; the names are compared without case, spaces,
underscores and hyphens (`ls_Section1` = `LangSci Section1` = `lsSection1`).

### Paragraph styles

| Style | Result |
|---|---|
| `ls_Section1` … `ls_Section5`, also `ls_Heading1` … `ls_Heading5` | `\section`, `\subsection`, `\subsubsection`, `\paragraph`, `\subparagraph`. A number at the start of the text (`2.1 Method`) is removed from the title and becomes the label `\label{sec:smith:2.1}` |
| Word's `Heading 1` … `Heading 6` | the same (Heading 1 is `\section`) |
| `ls_UnnumberedSection` | an unnumbered section |
| `ls_Abstract` | `abstract` environment |
| `ls_Author`, `ls_Subtitle`, titles (`Title`, `Titel`, …) | a comment line `%% author: …` (the skeleton, not the chapter, carries them) |
| `ls_BulletList`, `ls_Enumerated`, and Word's own lists | `itemize`, `enumerate` |
| `ls_Table`, `ls_TableHeading` | table cells |
| `ls_TableCaption`, `Caption`, `Legend`, `Bildunterschrift` … | the caption of the table or figure next to it |
| `ls_ConversationTranscript` | `verbatim` |
| `Quote` | `quote` environment |
| `ls_Langinfo`, `ls_Sourceline`, `ls_IMT`, `ls_Translation`, `ls_TranslationSubexample` | the lines of a numbered example, see below |
| `Normal`, `Standard`, `Body Text`, `Text body`, `ls_TextNoIndent` and the like | ordinary paragraphs (known, nothing is reported) |
| table of contents, index (`Contents 1`, `TOC 1`, `Index 1` …) | left out |

A style that the converter does not know is **reported** and its paragraphs are converted as ordinary paragraphs. The list of known styles is the file
`langsci/conversion/data/styles.csv`; if the office finds styles that come up again and again, they are added there.

### Character styles and direct formatting

- *Italic* → `\textit{}`, **bold** → `\textbf{}`, <u>underline</u> → `\uline{}`, small caps → `\textsc{}`, ~~strike-through~~ → `\sout{}`. The guidelines allow underlining only in very exceptional cases: the report counts the underlined passages, and the sanity check flags `\uline`.
- Character styles are read by name: `ls_Category` (and grammatical glosses) → small caps; `Emphasis`, `Italic` → italic; `Strong` → bold.
  Technical styles that only carry fonts or links are ignored.
- Font, size, colour, spacing, alignment and margins are **not** kept. (Colour is lowest priority; it is not converted yet.)
- In glossed example lines formatting is applied word by word (a command around several words would break the alignment); italics are left out of them.

### Footnotes, quotation marks, hyphens

Footnotes become `\footnote{}` in place. **The guidelines do not allow footnotes in captions or in section titles.** A footnote in a caption or in a section title is left out (TeX would stop at it, or hang); its text follows the figure, table or title as a comment `%% footnote left out …`, and the report counts these. The sanity check flags footnotes in captions and titles that are typed by hand. A footnote in a line of a gloss example (`\gll`) becomes `\footnotemark` there and `\footnotetext{}` after the example, as the editors do it. Typographic quotation marks stay as typed (`“yes”`, `‘no’`, `l’homme`); they are not turned into TeX ligatures.
Greek and Cyrillic letters stay Unicode (no `\textgreek`, no maths mode), polytonic Greek included.

### Numbered examples (glosses)

An example is a **numbered list item** in Word or LibreOffice whose paragraphs have the example styles:

| Style | Line in the example |
|---|---|
| `ls_Langinfo` | the language line, `Language (Family; source)` → the line as typed, `{Language (Family; source)}\\` (the macro `\langinfo` is deprecated and is not written any more); a one-line example is just this paragraph |
| `ls_Sourceline` | the text line → `\gll` |
| `ls_IMT` | the gloss line |
| `ls_Translation` | the free translation → `\glt` |

The number of the Word list becomes the label (`ex:smith:7`), an inner list gives sub-examples (`\ea … \ex … \z`). Older documents use other names
(`Example`, `Gloss`, `Beispiel`, …); those the table knows are treated alike. **Examples inside table cells are not converted**; they stay plain text. Do
not put a table inside an example if you can avoid it; if you do, the table stays a plain `tabularx`, no float is put around it.

### Tables

Every table becomes a lean `tabularx` with equal `X` columns, `\lsptoprule`, `\midrule` after a header row, `\lspbottomrule`. Widths, borders and shading
are not kept. Merged columns (`\multicolumn`) are; **merged rows are not** (the table gets a comment `%% NOTE: row spans were not converted: please check.`).
A table of more than 40 rows gets a comment that it must be split by hand. A table inside a table cell becomes lines separated by `\newline`.

**Captions.** A paragraph that starts with `Table 3:`, `Table 3.` or `Table 3` followed by the text, directly above or below the table, is its caption
(also `Tabelle`, `Tabla`, `Tableau`, `Tabela`, `Tabella`, `Tabel`, `Tab.`). The caption goes *inside* the float, the number becomes the label
(`\label{tab:smith:3}`), and a reference such as `Table 3` in the text becomes `\tabref{tab:smith:3}`. A caption wholly in italics or bold is made plain. The label is cut off in all its forms: `Table 3:`, `Table 3 -`, `Table 3 –`, and `Table:` without a number (such a caption gets no label). Percent signs and other TeX characters in captions are escaped (`50\%`).
A **table without a caption is a bare `tabularx`, not a float** (many tables are only layout; a float around a table that sits in an example would break it).

### Figures

A picture alone in its paragraph is a `figure`. It is named after its caption if that has at most three words (`figures/smith-map-of-norway.png`),
otherwise by its number (`figures/smith-3.png`). A picture inside a table cell, a list or a line of text is an `\includegraphics` in place.
**Captions of figures** work like those of tables (`Figure 2:`, `Abbildung`, `Figura`, `Figuur`, `Fig.`, `Abb.`).
A **figure without a caption** gets the caption `please provide a caption` and a numeric label that no other caption in the document uses: write the caption.
Pictures that LaTeX cannot include (EMF, WMF, drawings of the word processor) are marked `%% drawing missing: …`; see section 4.

### The reference list

A section called `References` (also `Bibliography`, `Works cited`, `Literature`, `Referencias`, `Références`, `Literatur`, …) in the last 40% of the
text, as a heading, a numbered heading or a line, is cut off and turned into BibTeX entries inside a `verbatim` block at the end, ready to be moved to
`localbibliography.bib`. Entries that cannot be parsed are copied as they are. Citations in the text (`Smith 2000`, `Smith (2000: 5)`, `Smith & Jones 2001`)
become `\citet`, `\citep`, `\citealt` … with keys that match those entries. This part is the same for both converters.

### Comments and changes

Tracked changes are **accepted** (the text as it would be after accepting all). Comments are not carried over.

## 3. What you get

| File or tab | Content |
|---|---|
| `temp.tex` / **book** | the text with LangSci macros, the bib block at the end; the document title and authors are comments |
| `chapter.tex` / **chapter** | the same in a `langscibook` chapter (for an edited volume). If the text needs `langsci-optional` (tables, `\REF`, underline), `langsci-gb4e` (examples), `langsci-plot` (charts) or another LangSci package, the matching `%\usepackage{…}` lines follow the document class, commented out: remove the `%` when the chapter is compiled alone (the project's `localpackages.tex` loads them otherwise) |
| **preamble** | the packages and commands to copy into `localcommands.tex` |
| `temporig.tex` / **expert** | the converter's output before the shared repairs |
| `figures/` | the pictures, named `KEY-N.png` or `KEY-words.png` |

Labels: `ex:KEY:N` (examples), `tab:KEY:N`, `fig:KEY:N`, `sec:KEY:N.N` (sections with an explicit number). References in the text to `Table N`,
`Figure N`, `Section N` and `(N)` (examples) become `\tabref`, `\figref`, `\sectref` and `\REF`. They are found by their *text*: a reference that only
exists as a Word cross-reference field is read as the text it shows, which works in the same way.

## 4. What is left to do by hand

After converting, search the text for these markers:

| Marker | Meaning | What to do |
|---|---|---|
| `\caption{please provide a caption}` | a figure that had no caption | write the caption |
| `%% drawing missing: media/image3.emf` | a picture LaTeX cannot include: an EMF/WMF, a drawing, a formula picture | redraw it, or convert the picture and include it; the file is in `figures/` where it could be saved |
| `%% drawing missing: there is no picture next to this caption`, `%% table missing: …` | a numbered caption whose picture or table the converter could not find (a drawing or text box) | put the figure or table there; the label already exists |
| `%% NOTE: this table has N rows …` | a long table | split it |
| `%% NOTE: this chart was extracted from the word-processor file by a program …` | a chart (plain bar, line, scatter or pie chart) that the converter rebuilt as pgfplots code from the data of the document, with title and axis labels, no colours or scales | **check every chart against the original**: the extraction can be faulty. The code uses the style `langsci plot` of the package `langsci-plot`, which the converter adds to the preamble |
| `%% Two versions of this picture follow: …a … and …b`, `%% NOTE: this picture was drawn by a program …` / `… this chart was rebuilt by a program …` | a drawing or chart pasted into an odt that the converter redrew (a: lines and text as TikZ) and, for charts, rebuilt as data (b: pgfplots, numbers read off the drawing) | compare both with the original, keep one, delete the other and its comment |
| `%% NOTE: row spans were not converted: please check.` | merged rows | rebuild them |
| `%%please move \begin{table} …` | a caption was found without its table | move the float |
| `%% author:`, `%% title:`, `%% subtitle:`, `%% affiliation:` | front matter | use it in the skeleton |
| the `verbatim` block at the end | the reference list | move it into `localbibliography.bib` and check the entries (`\biberror{…}` marks a missing title, volume or pages) |
| `UNICODESURROGATE…` | a character that cannot be stored (w2l only) | fix by hand |

**Not converted.** Drawings, shapes, text boxes as *drawings* (the *text* of a text box is kept, as a paragraph), charts of other kinds than plain bar, line, scatter and pie charts (area, radar, bubble and combined charts are left out; the notes name each of them), other embedded objects,
formulas that are pictures, index entries, headers and footers, comments. A table of contents is left out.

## 5. The notes of the converter

The notes appear on the result page and, on the command line, on standard error:

| Note | Meaning and what to do |
|---|---|
| `unknown paragraph style 'X': N times, converted as a plain paragraph` | the style is not in the table. If it should be a heading, an example line or a quote, use a style from section 2, or tell the office |
| `unknown character style 'X': N times, ignored` | the formatting of that style was dropped. Often harmless (a web page's `span` class); check if the style meant italics or small caps |
| `N figures without a caption: the caption is 'please provide a caption' …` | write the captions |
| `N pictures could not be converted (drawings and formulas of the word processor) …` | see section 4 |
| `N charts were extracted from the document by a program … it can be faulty` | check each chart against the original (section 4) |
| `LibreOffice is not available …` | only pandoc's own odt reader was used: underline, small caps and styles are lost; install LibreOffice |

## 6. Limits and messages

- **Supported input:** `.docx` and `.odt` (and `.doc` on the command line, with LibreOffice installed). A `.docx` is read directly; an `.odt` is first made a `.docx`
  by LibreOffice (about a second more), because pandoc's own odt reader drops styles, underline and small caps.
- **Not supported, by choice: password-protected and damaged files.** Open the file in Word or LibreOffice, save an unprotected copy as `.docx` or `.odt`,
  and convert that. The web page says: *"The file could not be read. Damaged and password-protected files are not supported …"*.
- **Size.** The web service accepts files up to 25 MB; a document that needs more memory than a job may use is stopped (*"too large or too complicated for the
  converter"*): split it into chapters and remove large graphics. A job may run for five minutes.
- A conversion takes about 2 seconds for a typical chapter (median in a corpus of 310 manuscripts), up to about 40 seconds for the largest monographs.

## 7. Differences from the former converter (w2l)

| | w2l | pandoc |
|---|---|---|
| input | odt directly; docx and doc through LibreOffice | docx directly; odt and doc through LibreOffice |
| needs | Java and writer2latex | pandoc (and LibreOffice for odt, doc) |
| the markup comes from | patterns on the output (text), repaired afterwards | the styles of the document, then the same shared repairs |
| tables | `tabular` with the widths of the document | lean `tabularx` |
| captions | the text patterns | caption styles and patterns; floats only for tables with captions and for figures |
| Greek and Cyrillic | `\textgreek`, `\textcyrillic`, maths letters | Unicode as typed |
| unknown styles | invisible | listed in the notes |
| speed | about 1 s | about 2 s (odt) or 1 s (docx) |

## 8. If something looks wrong

1. Read the notes (section 5). Most surprises are a style the converter did not know.
2. Look at the document in Word or LibreOffice with the **style list** open: is the paragraph really in the style you think? A heading made by hand
   (bold, big) is a plain paragraph.
3. Convert with the other converter and compare (`--converter w2l`).
4. Send the office the file and the note: `doc2tex` is developed on 310 real manuscripts, and each new case improves it.
