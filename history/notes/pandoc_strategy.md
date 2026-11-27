# doc2tex without w2l: a pandoc route (strategy, 2026-11-17)

Status: **strategy and first evidence**; no production code changed. Experiments: `notes/pandoc_experiments/` (README there). Corpus facts: `new/tests/corpus/odt_features.csv`; odt/tex pairs: `new/tests/corpus/odt_tex_mapping.csv`
(both made by scripts next to them). Pandoc 3.1.11.1 (Debian trixie), run from a user-space unpack; on a server `apt install pandoc`.

## 1. What the user asked for (the constraints)

- Replace the Java program w2l by pandoc in `doc2tex`. The output need not be byte-identical; **post-processing is needed for both**; white space may differ.
- **Lean tables**: no nesting, no column definitions beyond `tabularx` (`X`), no calc, no fiddling with spaces.
- Keep **underline and colour**; font selection and spacing may go. Prefer **semantic markup (word-processor styles)** to hard-coded values and tie the post-processing to it.
- OLE objects, WMF/EMF: catch them if possible (not a deal breaker). Short mnemonic **graphics names**; labels `fig:author:usefulname` or `fig:author:number`, with cross-references where they can be found.
- English is the basic language; try French, Spanish, Italian, Portuguese, German.
- Develop against the w2l result; some corpus tex files are raw w2l output (much cruft, ignore), others have the old doc2tex post-processing (and some were edited afterwards).

## 2. What the corpus looks like (310 odt files; `odt_features.csv`)

| Fact | Files | Count |
|---|---|---|
| language of the text (`fo:language`) | en 251, es 20, de 18, nl 5, fr 5, it 3, pt 3, others 5 | |
| tables | 185 | 1933 (nested: 4 files, 5 tables) |
| footnotes | 248 | 5180 |
| images (`draw:image`) | 143 | 1288 |
| OLE objects (`draw:object`) | 28 | 121 (only 14 are formulas in 7 files: most are pictures of other programs) |
| WMF/EMF files inside | 15 | 111 |
| underlined text (direct formatting or character style, links excluded) | 126 | 4543 spans |
| coloured text (same) | 151 | 4270 spans |
| cross-reference fields (`bookmark-ref`, `sequence-ref`) | 42 | 3622 |
| numbered captions (`text:sequence`) | 60 | 2058 |
| drawings that are not pictures (shapes, text boxes) | 52 | 1703 |
| comments / tracked changes | 23 / 15 | 302 / 1778 |

**The press's styles are used**: paragraph styles after resolving automatic styles to their named parent (documents using them): `ls_Section1` 136, `ls_Section2` 108, `ls_Abstract` 89, `ls_Table` 56, `ls_TableHeading` 50,
`ls_Langinfo` 47, `ls_Sourceline` 44, `ls_IMT` 34, `ls_BulletList` 29, `ls_Translation` 27, `ls_Enumerated` 26, `ls_Translation_Subexample` 21, `ls_Section3` 34, `ls_Section4` 16; Word's `Heading 1-4` in 80, `Footnote` 212,
`caption`/`Caption` 85, `Quote` 48, `Bibliography` 43, `List Paragraph` 97. So a semantic, style-driven conversion has something to work with in about half of the corpus; the other half has only Word/LibreOffice defaults.

The tex side: 123 book directories, 1804 `.tex` files. `odt_tex_mapping.csv` (script: `new/tests/corpus/map_odt_tex.py`; word 5-gram sample, both directions): **216 odt files have a tex file of the same text** (`strong`),
25 a tex file that is a chapter of the odt or the other way round (`part`), 3 `weak`, 66 none (front matter, whole books, abstracts). Of the matched tex files 226 show the old post-processing (`\lsptoprule`, `\citep`, `\ea`), 4 are
raw w2l, 14 plain (short). The typeset chapters were edited afterwards (labels `ex:gregersen:1`, `sec:gregersen:1`, `\textit` for object language, `\textsc` in glosses, Unicode quotes), so they are a target for *content and constructs*, not for text.

## 3. Pandoc as a reader: what it keeps (measured)

Ten matched pairs (`compare_routes.py`; text recall = share of the edited tex's word 5-grams found in the pandoc text; counts: edited tex / route A / route B):

| odt | recall A / B | seconds A / B | footnotes | tables | images | underline A / B | small caps B |
|---|---|---|---|---|---|---|---|
| 02 | 0.83 / 0.83 | 0.3 / 7.5 | 3 / 3 / 3 | 5 / 5 / 5 | 3 / 3 / 3 | 0 / 15 | 0 |
| 5-Cuchet, Dury | 0.90 / 0.90 | 0.7 / 7.9 | 12 / 17 / 17 | 10 / 10 / 10 | 0 / 0 / 0 | 0 / 3 | 0 |
| 6-Giampieri_rev | 0.90 / 0.90 | 0.4 / 6.0 | 2 / 2 / 2 | 10 / 10 / 10 | 0 / 0 / 0 | 0 / 9 | 0 |
| 9. Renner & Renwick | 0.78 / 0.78 | 0.3 / 7.7 | 4 / 4 / 4 | 3 / 1 / 1 | 0 / **4 / 0** | 0 / 18 | 0 |
| Algorithmische Übersetzung | 0.78 / 0.78 | 0.3 / 5.8 | 9 / 9 / 9 | 0 / 0 / 0 | **5 / 0 / 0** | 0 / 6 | 0 |
| Bhattacharya | 0.83 / 0.84 | 0.4 / 7.8 | 9 / 9 / 9 | 2 / 1 / 1 | 0 / 0 / 0 | 0 / 8 | 0 |
| Mily Crevels | 0.85 / 0.85 | 0.4 / 2.1 | 2 / 2 / 2 | 8 / 7 / 7 | 0 / 0 / 0 | 0 / 1 | 131 |
| Mithun | 0.88 / 0.88 | 0.6 / 7.7 | 0 / 0 / 0 | 0 / 0 / 0 | 14 / 14 / 14 | 0 / 17 | 162 |
| gregersen | 0.80 / 0.80 | 0.2 / 1.8 | 4 / 4 / 4 | 2 / 0 / 0 | 0 / 0 / 0 | 0 / 0 | 72 |
| nesset | 0.85 / 0.85 | 0.3 / 6.3 | 4 / 4 / 4 | 7 / 7 / 7 | 1 / 1 / 1 | 0 / 0 | 0 |

Route A = `pandoc -f odt` straight. Route B = LibreOffice `odt -> docx`, then `pandoc -f docx+styles` (in a busy container with a fresh LibreOffice profile: 2-8 s, about 2 s warm). w2l needs about 1 s for the same file here; pandoc itself 0.07-0.2 s.

Findings:

1. **Text and structure are the same in both routes** (and as good as the old route can be: the recall against the edited tex is bounded by the editing; footnote, table and figure counts agree with the edited tex wherever the document has them as such).
2. **The ODT reader of pandoc drops everything semantic**: paragraph and character style names, underline, small caps, colour, and the *names* of bookmarks (they become `anchor-N`); cross-reference fields come out as their cached text (`(1)`), so `\REF`/`\sectref` targets are gone.
   Two further defects: footnotes come out as `\textsuperscript{\footnote{...}}`, and OLE replacement images (`ObjectReplacements/Object 2`, no extension) cannot be fetched ("Could not fetch resource").
3. **The DOCX reader with `+styles` keeps** the style names (`ls_Langinfo`, `ls_Table`, `ls_TableHeading`, `ls_Abstract`, `example_gloss`, `caption`, `Emphasis`, ...) as `custom-style` attributes, underline, small caps, links and
   images. It does not keep colour, and not cross-reference fields as links (Bhattacharya: 0 links). OLE: the replacement images were lost in route B (Renner: 4 -> 0).
4. Neither route finds the 5 pictures of "Algorithmische Übersetzung" that the edited tex has (drawings/text boxes, no `draw:image`): shapes need separate handling (1703 in 52 files).
5. Pandoc's own LaTeX is not what we want: `longtable` with `\real{}` column widths (calc), `\tightlist`, `\texorpdfstring`, `\hypertarget`, `\emph`, `{[}` and `\textless{}` escapes, smart quotes turned into TeX ligatures. Everything of that is controllable by a Lua filter and two writer options (below).

## 4. Decision proposal: one pipeline, two backends, one shared LangSci layer

```
odt / docx / doc ──► reader backend ──► neutral LaTeX body ──► LangSci layer (shared, converter-independent) ──► Document (modtext, papertext, zip)
  w2l (today)         w2l + A-cleanup                          citations, cross-references, example numbers, captions, bibliography, paper preamble
  pandoc (new)        pandoc + Lua filters                     (the B-text part of today's `getModtext`)
```

- `langsci.conversion.convert(fn, converter="w2l"|"pandoc")` returns the same `Document`; the web form and the command get the option; **w2l stays the default until the parity criteria of section 9 hold**, then it is deleted together with the Java dependency of the installer.
- **Input routing:** `.docx` -> pandoc directly (`-f docx+styles`, no LibreOffice); `.doc` -> `soffice --convert-to docx` -> pandoc; `.odt` -> (B) `soffice --convert-to docx` -> pandoc when `soffice` is there (styles, underline, small caps), else (A) `pandoc -f odt` with the loss list above.
  Today's `.docx`/`.doc` path already needs `soffice` (to make an odt); the new route needs it only for the two inputs that pandoc cannot read with styles.
- **A small XML pre-pass** (Python, lxml, on the docx that goes into pandoc) for what the readers drop: (a) colour (low priority): runs with `w:color` get a character style `lscolor-NAME` (the nearest standard LangSci colour), which `+styles` hands to the filter as a span class -> `\textcolor{NAME}{...}`;
  (b) cross-reference fields (`REF _Ref...`) and bookmark names -> internal links to named anchors, so that a reference to a table/figure/example/section becomes `\tabref`/`\figref`/`\REF`/`\sectref` with the label of its target;
  (c) OLE replacement images and WMF/EMF -> files with extensions, converted to PDF (`soffice --convert-to pdf`, vector) or PNG, `includegraphics` of the result, a `%` comment naming the original; ODF charts -> pgfplots (section 12); (d) tracked changes: accepted without a trace, comments removed (pandoc's `--track-changes=accept`; no code).
- **Writer options** (weighed in section 5) and **one Lua filter file** `langsci.lua` (prototype in `notes/pandoc_experiments/`) do the rest; nothing in the output is produced by regular expressions that a filter can do on the tree.

## 5. Pandoc options, weighed

| Option | Choice | Why |
|---|---|---|
| reader | `docx+styles` (route B) as the primary; `odt` (A) as the fallback | styles, underline, small caps; see section 3 |
| `-t latex-smart` | yes | the edited tex has Unicode quotes (`‘say, tell’`); with `+smart` pandoc writes TeX ligatures (`` `...' ``) that the old route also turned back into Unicode |
| `--wrap=none` | yes | one paragraph, one line (same as `-wrap_lines_after=0`) |
| fragment (no `--standalone`) | yes | the LangSci preamble comes from `paper()` / the skeleton, not from pandoc's template |
| `--top-level-division` | default (`section`); levels from the style, not the option | `ls_Section1` is `\section`; the old table maps Word's `Heading 1` to `\chapter` and `Heading 2-4` to `\section`/`\subsubsection` (a chapter file has no `\chapter`: decide which of the two tables is right, question 3) |
| `--no-highlight`, `--extract-media` | no highlight; media extracted by our code | names and formats are ours (section 8) |
| `--track-changes=accept` | yes | 15 files have tracked changes (1778 of them) |
| `-f ...-auto_identifiers` | yes | labels are made by the filter (`sec:key:N`), not from the text of a heading |
| writer extensions `raw_tex`, `latex_macros` | off | nothing of the documents' own TeX should survive |
| tables | **filter, not the writer** | the writer's `longtable` + `\real{}` is exactly the calc fiddling that is not wanted |
| `\tightlist`, `\texorpdfstring`, `\hypertarget` | filter returns raw LaTeX for headings, lists | they need preamble definitions that a `langscibook` chapter does not have |

## 6. The post-processing of the w2l route, classified

Source: `convertertools.py` (`convert` options, `Document.getModtext`) and `converter_helpers.py` (`yanks`, `explicitreplacements`, `bogus_styles`).

### a) Repairs of w2l shortcomings (go away with the pandoc route; each gets a "never appears in the output" test)

| Code | What it repairs | Pandoc route |
|---|---|---|
| `unescape_w2l_unicode`, the IPA warning | w2l writes `[XXXX?]` for characters it cannot represent, loses diacritics on some phonetic characters, surrogates | UTF-8 throughout; test: combining marks and non-BMP characters survive |
| `explicitreplacements`: `\'{a}` ... `\v{S}`, `\={\i}` (about 100 accent macros), `$\alpha $` ... | w2l writes TeX accent macros and math Greek | Unicode text, nothing to replace (`langsci.latex.accents` is for *pasted* TeX, see txt2bib) |
| `{\textquoteleft}`, `\textquotedbl`, `\par}`, `\clearpage`, `\newline`, `\ ` -> space, `\~{}` | w2l escapes | none of them produced |
| `yanks` (flushleft, `\centering`, `\par `, `\tablehead{}`, `\textstylepagenumber`, `\pagestyle{Standard}`, `\hline`, `\maketitle`, `\setcounter`, `[Warning: Image ignored]` ...) | cruft around every paragraph and table | not produced |
| `bogus_styles` environments (`styleStandard`, `styleTextbody`, `styleBodyText...`) and `\begin{styleNormal}` | w2l wraps each paragraph in an environment named after its style | styles arrive as attributes; unknown ones are passed through as plain text and *listed in a report* (never silently dropped) |
| table widths: `m{1.5cm}` -> `X`, `X\|`, `\fontsize..\selectfont`, `\multicolumn{1}{l}{}`, `\hhline`, `\tablefirsthead`, `supertabular`, `\tabletail` | w2l tables with explicit widths, borders, fonts | tables are built by the filter (section 7) |
| `listWWNum..level..`, `listLFO..`, `listL..level` -> `itemize`, `\setcounter{...}{0}`, `\newcounter{itemize}` | w2l list environments per Word numbering definition | `itemize`/`enumerate` from the list nodes |
| `\newcommand`/`\newenvironment`/`\usepackage`/`\newcounter` harvested from the w2l preamble into `commands`/`environments`/`packages`/`counters` | w2l's preamble for its own macros | nothing to harvest; `Document` keeps the fields empty (the zip/Overleaf code stays) |
| merge `\textbf{a}\textbf{b}`, empty `\textit{ }`, spaces inside the braces of a formatting command, `\footnote{ ` | one run per formatting change | pandoc merges runs; a tree filter strips space at the edges |
| `\section[short]{long}`, `(chapter\|section\|paragraph)\[...\]` | w2l's optional arguments | not produced |
| `\begin{minipage}`, `[Warning: Draw object ignored]` | frames and drawings | text boxes and shapes: see section 8 |

### b) Improvements that connect to `langscibook.cls` and `langsci-gb4e.sty` (stay; they move)

| Code | What it gives | Where it goes |
|---|---|---|
| `styleLangSciSectioni..iv`, `stylelsSectioni..iv`, `styleHeadingi..iv` -> `\section ... \subsubsubsection`; explicit number moved to the end and commented (`section{1.2 T %1.2 /`) | the section hierarchy from the styles | **filter** (`ls_Section1-4`, `Heading 1-4`); keep the number as a comment *and* make `\label{sec:key:1.2}` from it |
| `styleLangSciLanginfo`/`Sourceline`/`IMT`/`Translation`/`Translation_Subexample` (+ `ls` variants, `example`, `example_gloss`, `example_translation`) with their list wrappers -> `\ea\label{ex:key:} \langinfo{}{}{..}\\ \gll .. \\ .. \glt .. \z`, subexamples `\ea ... \ex ... \z\z` | the examples | **filter**: detect examples from the styles *and* from the list structure that wraps them (nesset: `ls_Langinfo` inside a two-level numbered list: the inner `a.`, `b.` items are subexamples); one `\ea` per top-level item |
| the empty skeleton for `(n)` / `()` / `\label{bkm:Ref..}()` | an example without styles | text-level (shared layer); fixed on 2026-11-17 (`tests/test_example_skeleton.py`) |
| sub-examples `a.`, `b.`, ... commented out | | shared layer, until the filter handles real lists |
| `\textit` removed from `\gll` lines; `\textbf`/`\textsc` split so that each word is wrapped separately | **gb4e alignment**: a command around several words breaks the columns | **filter**, on the tree of the example paragraph (much easier than the regex loop) |
| `textstyleLangSciCategory`/`lsCategory` -> `\textsc`; `{styleQuote}` -> `quote`; `{styleAbstract}` -> `abstract`; `ConversationTranscript` -> `lstlisting` | semantic character and paragraph styles | **filter** (a table style -> LaTeX in one place, `data/styles.csv`, editable like the other data files) |
| `Table N. caption` -> `\begin{table}\caption..\label{tab:key:N}`; `Figure N.` -> `figure`; `Table N` -> `\tabref{tab:key:N}`, `Figure N` -> `\figref{fig:key:N}`, `Section N`, `§ N` -> `\sectref{sec:key:N}`, ` (n)` -> `\REF{ex:key:n}` | cross-references and float captions | captions from the `caption` style and the table/figure nodes (**filter**); the text patterns stay as the **shared layer** for documents without fields |
| tables -> `tabularx{\textwidth}`, `\lsptoprule`, `\midrule`, `\lspbottomrule` | the class's table look | **filter** (section 7) |
| citations: `(Smith 2000)`, `Smith (2000: 5)`, `Smith 2000`, `Smith et al.`, genitive/apostrophe forms, chains, `&`/`and` merge -> `\citep \citet \citealt \citegen \citeapo` | biblatex macros of the class | **shared layer**, unchanged and moved to its own module (`langsci/conversion/markup.py`) with its tests; **new**: Zotero/Mendeley fields in docx (`+citations`) give the keys directly |
| `References` section -> `bibtools.Record(line).bibstring` in a `verbatim` block; `\textbf{References}` etc. dropped | the bibliography | shared layer (txt2bib now also reads TeX escapes) |
| `paper()`: `\documentclass[output=paper]{langscibook}`, `\addbibresource`, `\printbibliography`, `\IfFileExists{../localcommands.tex}` | the chapter wrapper | unchanged |
| `\includegraphics[...]` -> comment + `figures/` path; `figure[h]` -> `figure`; `minipage` removed | figure placement | **filter** (names: section 8) |
| `\z` comment "you might need an extra `\z`", `\n\n\ea` spacing, `XX}` line | hygiene for the human editor | shared layer, whitespace only |

The point of the split: **set (a) disappears and is replaced by tests that it stays away; set (b) is re-implemented on the tree where a style exists, and kept as text patterns only where the document has no style to read.** The text patterns do not depend on
w2l, so they are moved first (milestone M1) and run behind both backends, with the existing tests.

## 7. Lean tables (the filter's contract)

- Output: `\begin{tabularx}{\textwidth}{XXX}` (one `X` per column), `\lsptoprule`, header rows, `\midrule`, body, `\lspbottomrule`. A header exists if the style says so (`ls_TableHeading`, pandoc's head row); otherwise no `\midrule`.
- No widths, no borders, no `\fontsize`, no `p{}`/`m{}`/`>{...}`, no `\hline`, no calc. Colour is fine in cells (nearest LangSci colour).
- Several paragraphs in a cell: `\newline` (a `\\` would end the row). Column spans: `\multicolumn{n}{c}{..}` (the old "centre multicolumns" rule). Row spans: no `multirow`; the text stays in the first row and a `%% row spans: please check` comment is put above.
- **Nested tables** (5 in the corpus): a one-cell inner table with `\\` becomes `abc\newline def` in the outer cell; any other inner table is flattened to the outer cell's text plus a `%% nested table: please flatten` comment. **Lists in cells**: items joined with `\newline` and a bullet character, never an `itemize` (the old route commented them out).
- Caption and label: `\begin{table}\caption{..}\label{tab:key:N}` around the tabular, the caption always inside the float (the old route left a "please move" comment); `N` from the caption's number, `tab:key:` plus an index if there is none.
- Very long tables (`tabularx` cannot break across pages): only a comment that the table is too long (over 60 rows); no `xltabular` suggestion and no automatic split: it is solved manually.
- Prototype result (`02.docx`, `langsci.lua`): the tables come out as above, with `\underline`, `\textit` and `\multicolumn{3}{c}{..}`; the first version used `\\` between paragraphs of a cell, which would break the rows: fixed to `\newline`.

## 8. Semantic styles, direct formatting, graphics, labels

- **Style table** (`styles.csv`: style name -> action) for paragraph styles, character styles and list styles; the names of the press (`ls_*`, with the older `LangSci*` and `example*` variants) and Word's defaults. Known useless styles (`drop`) are silent; **unknown styles are printed** in a conversion report
  ("styles that were not known: ...", with counts) by the command and the web page, so that an author or the office sees what was lost. The old `yanks` list becomes the list of known-harmless styles.
- **Direct formatting**: keep italic, bold, small caps (`\textsc`), underline (`\ul`, package `ulem`), colour (mapped to the nearest LangSci colour of `langscibook.cls`; low priority); drop font family, size, line spacing, alignment, margins, language switches. A property that a *style* already
  carries is not repeated (`Emphasis` is `\textit` once). Italic in the object-language lines of an example is dropped (gb4e), bold and small caps are applied per word.
- **Graphics**: `figures/KEY-N.ext` (`KEY` = the author key, see section 11, item 2; `N` in document order), or `figures/KEY-slug.ext` when the caption gives a slug of at most three words (`figures/gregersen-map.png`); labels `fig:KEY:slug` or `fig:KEY:N`
  (the same rule for `tab:`, `ex:`, `sec:`). `\includegraphics[width=\textwidth]` inside `figure` with the caption from the `caption` paragraph below/above. The original name is kept in a `%` comment. The key is an option of the command and the web form.
- **OLE/WMF/EMF** (decided 2026-11-17): an approximate picture is enough, as long as it gives an idea, because most pictures are redrawn by hand and that is easier with the original visible in the PDF next to the text. Charts: pgfplots with the style `langsci plot` (section 12). Stand-alone EMF/WMF: converted to PDF/PNG when a converter is available, in a `figure` with a `%` comment naming the original. Drawings that only annotate text or tables (arrows, lines): `%% drawing missing`. Formulas (7 files): the formula in the file, else `%% drawing missing`. Shapes/text boxes (1703 in 52 files): their text is kept as a paragraph (a LibreOffice export to docx keeps text boxes as frames; the filter flattens them), the drawing is not converted.
- **Cross-references**: with a pre-pass that turns `REF _Ref...` fields into links, a link to a caption bookmark becomes `\tabref`/`\figref`/`\REF`/`\sectref{label}`, with the label of the target; without fields the text patterns of the shared layer run as before.

## 9. How to test it (nothing is compared byte for byte)

Assets: the pair table, the feature table, the old route (`.venv-old`, `tests/corpus/runner.py`), the new route, and `xelatex` on the server.

| Layer | What | How |
|---|---|---|
| T1 filter unit tests | every construct on a **hand-built docx/odt** (the `write_odt` helper of `conftest.py` and a small docx builder): table with spans, nested table, example with subexamples, example in a numbered list, underline, colour, small caps, footnote, image with caption, OLE replacement, unknown style | assert LaTeX *fragments* (the way `tests/test_example_skeleton.py` does), not files |
| T2 "never appears" | on the whole corpus: no `\textstyle`, `\begin{style`, `[XXXX?]`, `\tightlist`, `\texorpdfstring`, `\hypertarget`, `\real{`, `longtable`, `\hline`, `m{`, `\\begin{minipage}`; no `\\` inside a table cell; every `\begin` has its `\end`; braces balance | one regex list, one test per document class of problem |
| T3 normalised comparison with w2l | whitespace-normalised word sequence of the new body against the old (`difflib` ratio >= 0.98 on words; the old routes' known defects are on an allow list); **construct counts** (sections, footnotes, tables with rows x columns, figures, examples, citations, `\textit`/`\textsc`) equal or explained | the existing runner, a new `construct_counts()`; result stored as a JSON per file |
| T4 against the edited tex | for the 216 `strong` pairs with a post-processed tex: word 5-gram recall >= the old route's recall minus 0.02 (both against the same tex); construct counts within the tolerance of editing (e.g. footnotes exactly, tables +-1) | `odt_tex_mapping.csv` selects the pairs |
| T5 compile | wrap in the skeleton and run `xelatex`/`latexmk` for a stratified sample (about 25 files: each language, each feature); the log must have no error (overfull boxes are fine); `\label`s unique | on the server only, skipped without TeX (like the web PDF tests) |
| T6 robustness | all 310 files: no crash, a time limit, memory (the fences of `pandoc.py`); empty paragraphs and `.doc` without `soffice` give a message, not a traceback. **Damaged zips and password-protected files are not supported, by choice (maintainer, 2026-11-17)**: they end with one clear message and a non-zero exit status, no repair, no test beyond that | extend the corpus test |
| T7 languages | **French** (`9. Renner & Renwick`: non-breaking and narrow non-breaking spaces, guillemets), **Spanish** (`02`, `Mily Crevels`, the CGC volume), **German** (`Algorithmische Übersetzung`, `HBDT_KWalter_neu`, `Varga_2024_...`: `„...“`, `ß`, umlauts), **Italian** (3 files), **Portuguese** (3 files): characters survive, quotation marks are not turned into TeX ligatures, `\textsc` in glosses stay | picked from `odt_features.csv` by `language` |
| T8 parity gate for the switch | T2 clean on 310 (accepted defects aside); T3 within the allow list on >= 95% of the files with a w2l result; T4 recall not worse; T5 clean on the sample. **Speed is no criterion** (maintainer, 2026-11-17): one file is converted at a time, two seconds more are fine (measured: median 2.3 s against 0.8 s, mostly the LibreOffice step for odt), and docx input needs no LibreOffice at all | then `converter` defaults to `pandoc` and w2l is removed |

## 10. Milestones

| | Step | Result |
|---|---|---|
| M0 (done) | mapping, features, option comparison, prototype, this note | `tests/corpus/*.csv`, `notes/pandoc_experiments/` |
| M1 (done 2026-11-17) | the converter-independent text post-processing is in `langsci/conversion/markup.py`, the w2l repairs and the w2l backend in `w2l.py`, the interface in `converter.py`; `convertertools.STEPS` runs them in the former order (each step tagged "w2l" or "shared"); `convert(..., converter="w2l")` | no behaviour change: the output of the old `getModtext` and the new `postprocess` is identical on the 1804 tex files of the corpus and on two synthetic w2l-like texts; every step but two changes some of them. Two steps never do (findings below) |
| M2 (done 2026-11-17) | pandoc backend: routing (docx/doc/odt), `langsci.lua` v1: text, notes, lists, headings, lean tables, `\textit`; T2 and T3 harnesses; `--converter` option | the corpus runs end to end |
| M3 (done 2026-11-17) | examples from styles and lists (gb4e rules), captions, labels, graphics names, style table + report | T4 on the pairs with examples: 195 of 210 pairs within 0.02 of the old route (section 14, "M3 closed", numbers after the caption fix) |
| M4 (mostly done 2026-11-18) | done: captions (also loose ones, footnotes out of captions), charts as pgfplots with a review note, shapes and text boxes (provisional), underline (reported), T7 (58 non-English files: met), T5 (292 of 306 compile). Open, by decision: colour, fields -> references (low value), OLE/WMF/EMF (Inkscape postponed) | T7, T5 |
| M5 (done 2026-11-18) | web: converter radio buttons (pandoc default, w2l for odt only), key option, report on the result page, installer (pandoc, soffice; Java and writer2latex optional; exim4 for the cron mails), manual and developer docs; **installed on langsci.press** (https, no login) | `notes/RESUME.md`, "the server langsci.press" |
| M6 (default switched 2026-11-18) | parity gate (T8), **default switch: done at the maintainer's request** (library, `doc2tex`, web; pandoc is the default, `--converter w2l` and the w2l code stay as an alternative, odt only), delete w2l code and the Java dependency: **not done, by decision** | |

## 11. Decisions of the maintainer (2026-11-17; answers to the earlier questions)

1. **LibreOffice for odt input** (route B): accepted, the 2 s warm-up is fine; route A stays the fallback without `soffice`.
2. **Author key** (`fig:KEY:usefulname`): `KEY` is, in this order, the option `key` (command, web form), else derived from the author block of the document (surname of the first author), else derived from the file name, else `key`.
3. **Styles**: unknown styles are **printed** (conversion report: command and web page). A list of known useless styles (`textBody`, `standardParagraph`, `textNoIndent`, `Standard`, ...) is dropped silently; it is data: `new/src/langsci/conversion/data/styles.csv` (`drop`), loaded by `langsci.conversion.styles` (tests: `test_conversion_styles.py`).
4. **Colour**: not important. Where colour is kept (also in table cells), a colour is mapped to the nearest **standard LangSci colour** (`\definecolor{lsLightBlue}...` in `langscibook.cls`), not to a hex value. It is the lowest priority of the pre-pass (M4).
5. **Small caps and underline**: important; both are kept. Underline with `\ul` (package `ulem`) rather than `\underline`, so that it breaks across lines; `\textsc` for small caps (the filter applies it per word in example lines).
6. **Cruft**: obvious cruft (`textBody`, `standardParagraph`, `textNoIndent`) is dropped; **tracked changes are accepted and leave no trace; all comments are removed** (`--track-changes=accept` and the comment removal are options, no code).
7. **Captions** always end up inside a float (`table`, `figure`): a caption paragraph without a float creates one around its neighbour.
8. **Tables**: colour is fine in cells; an inner one-cell nested table with `\\` becomes `abc\newline def`; **no `xltabular` suggestion**: a table that is too long gets a comment ("table of N rows does not fit on one page") and is split manually.
9. **Pictures**: charts become pgfplots code that refers to the default style `langsci plot` (defined in a separate document) or to `\lspPie`; a stand-alone WMF/EMF becomes an approximate picture if it can be converted; hand-drawn arrows and the like become `%% drawing missing` (sections 8 and 12).
10. **Inkscape is postponed**: no converter is added to the installer for EMF/WMF for now; `%% drawing missing` is the result for what `soffice` cannot convert.
11. **Text of drawings and text boxes** goes into the body, provisionally (as paragraphs; the drawing itself is not converted).
12. **One pie chart** is enough as a functional test of the plot style (`new/tex/tests/plot-test.tex`).
13. **The input is not curated** (2026-11-17): the files come from many authors who often ignore the guidelines. **Garbage in, garbage out is an accepted conclusion**: a defect that comes from misuse of styles in the source (a reference list or captions in the `Quote` style, examples typed inside table cells, literal `` ` `` characters) is recorded in the findings and **not** repaired by the filter. Heuristics are added only where the same pattern is frequent and the repair is cheap and safe.
14. **Examples inside table cells are left untouched** (2026-11-17): authors are told never to do this and the result is a mess. The filter does not convert example styles in a cell (the paragraph stays plain text, joined with `\\newline`), and the T2 check ignores a `\\` in a row that holds `\\ea`/`\\gll`.

## 12. TikZ/pgfplots for OLE objects and WMF/EMF (investigated 2026-11-17)

Survey (`notes/pandoc_experiments/survey_vector.py`, 144 odt files, 1332 media entries): 832 png, 163 jpeg, 101 OLE replacement images (`ObjectReplacements/`, VCLMTF, not EMF), 115 EMF (67 with bitmap+vector+text, 28 vector+text, 8 vector, 4 bitmap, 8 unclassified), 2 WMF (one of 14 MB), 14 formula objects.

- **Charts** (the OLE objects of 21 files; decided 2026-11-17: **always pgfplots**): 100 of the 101 non-formula OLE objects are ODF charts with their data in `Object N/content.xml`: 69 bar (1 horizontal), 24 line, 7 scatter, **0 pie** (median 2 series x 11 rows, 62 with a title). The maintainer expects mostly bar and pie charts and few line charts in the documents to come, so the pie chart (`chart:circle`) is supported although the corpus has none (tested on a hand-made chart only). `notes/pandoc_experiments/chart2pgfplots.py` writes the code for all 100 charts. **Compiled** (TeX Live 2026 from `install-tl` in `/home/agent/texlive/2026`, lualatex, `pgfplots`, `pgf-pie`): all 100 charts and one pie in one document, no error, no empty plot; the output was not looked at (no PDF renderer here). The compile found and fixed three generator bugs: scatter charts with text in the x column (`None` coordinates), `nan` values, empty series.
  The code is data only and refers to **one default style, `langsci plot`** (`axis` option), plus `ybar`/`xbar` for bars, and for pie charts to a macro `\lspPie{30/A, 70/B}`. **The real style is defined in a separate document** (the press's plot style, to be part of the langsci bundle). Until then `new/tex/langsci-plot.sty` (the TeX directory outside the Python package, see `new/tex/README.md`; linked into the skeleton) is a **token style** with minimal definitions (axes left, no grids, values at the data points, sans-serif labels, `\lspPie`; no colours): it only has to be replaced by the real one. `new/tex/tests/plot-test.tex` (compiled by `tests/test_tex_plot.py`) is the functional test: bars, horizontal bars, lines, scatter and **one pie chart** (the corpus has none; pie charts are rare, and pictures are often png rather than emf, but the style covers them). `\usepackage{langsci-plot}` goes into `localpackages.tex` only for a document that has a chart, so that other documents do not load pgfplots. The VCLMTF replacement image is not used.
- **EMF/WMF** (115 EMF, 2 WMF): many are hand-drawn arrows across tables or over words in a paragraph; those are not useful without the thing they point at. So **`%% drawing missing` (with the original name and size) is an accepted result**, not an error; no picture is made for a WMF/EMF that sits inside text, in a table cell, or has no caption. A stand-alone EMF/WMF in a figure with a caption is converted to PDF/PNG if a converter is there (approximate is enough), else the same comment and an empty figure. `soffice` does not load a bare `.emf` here ("source file could not be loaded"); it does when the file is placed in a document (a wrapper odt), but the wrapped conversion of a vector-only EMF did not finish within 120 s, so every call has a time limit. Not usable for EMF (from their format lists, not run here): Ghostscript and `ps2pdf` (PostScript/PDF input only), ImageMagick (reads WMF only through the `libwmf` delegate; no EMF on Linux). Left to the maintainer, only if the corpus run shows too many failures: `inkscape` (111 MB; reads both), `libwmf-bin` (WMF only, 2 files).
- **Formulas** (14 objects in 7 files): MathML inside the object; pandoc reads it when the docx keeps it as OMML, else `%% drawing missing`.

## 13. Findings of M1 (the code of the old post-processing, moved as it was)

- **Two steps never do anything**, so the former behaviour is "not done": `w2l.drop_empty_formatting` (the pattern `"\\text(it|bf|sc)..."` is not a raw string, so `\t` is a tab: it never matches, and its replacement `"\2"` would be a control character) and `markup.subexamples` (`"\n *a. "` is used with `str.replace`, so the `*` is literal: sub-examples `a.`, `b.` are never commented out). Both were kept as they were (no behaviour change in M1). Decide in M3: remove, or make them do what they were meant to (the filter handles real lists).
- **Order matters**: the w2l repairs and the shared steps are interleaved in `convertertools.STEPS`; a w2l step after a shared one (`list_footnote_and_spacing_cleanup` after `citations_and_examples`, for instance) may depend on it. A backend that runs only the shared layer (`layers=("shared",)`) must be tested for the order of the shared steps alone (M2: T2/T3).
- **How it was checked**: the old `Document.getModtext` (git `b4ea039`) and the new `postprocess` give the same text for the 1804 corpus tex files and two synthetic w2l-like texts; the suite is unchanged (the import of `SURROGATE_MARKER`/`unescape_w2l_unicode` in `test_surrogates.py` moved to `langsci.conversion.w2l`).

## 14. Findings of M2 (the pandoc backend, `langsci/conversion/pandoc.py` and `data/langsci.lua`)

Corpus run (`new/tests/corpus/pandoc_run.py`, 310 odt files, 4 jobs, `SOFFICE=~/.local/bin/soffice-raw`): no crash; **3 errors** (`Loporcaro`: the `soffice` time limit; `DISS`, `Fooni`: `pandoc` killed (-9) under four parallel jobs, both convert alone in 22 s and 37 s: memory, not the files); **6 files with T2 defects**; recall of the word 5-grams against the w2l route, median 0.945, precision 0.953, 77 files below 0.9 (not yet looked at: T3 is a first number, the w2l route is not the truth); time per file, median 7.1 s (pandoc route, includes the odt -> docx step of LibreOffice) against 2.5 s (w2l).

- **Filter behaviour worth knowing:** Word's `Captioned Figure` wrapper and empty paragraphs are removed first; a paragraph `Table 4.1: text` / `Figure 5: text` (number and separator required, so "Table 3 above shows" stays text) next to a table or a picture is its caption, whatever the style (quote, body, the press's table styles used by mistake), before or after it, also when the picture is anchored in the caption paragraph; the caption goes inside the float. Tables inside lists and quotes are lean `tabularx` too; a line break in a cell is `\newline`.
- **Remaining T2 defects are accepted** (decision 13: the input is not curated, garbage in, garbage out): the reference list or the captions in the `Quote` style (`reference_list` of the shared layer cuts the text after a line `References` and leaves a `\begin{quote}` open: 2 files), a literal backtick pair in the source (`I_Bidese_Weiss`, flagged as ligature quotes), and **examples typed inside table cells** (`\ea ... \\` in a cell: 3 files; the example rules are M3).
- **The shared layer depends on blank lines**: `markup.captions_and_references` consumes the newline before a line `Table N:` and so glues the replacement to the previous line when that line is not blank (inside `\begin{quote}`, for instance); the filter writes a blank line after `\begin{quote}`. The w2l route has the same weakness.
- **Parallel runs and the `soffice` shim**: the shim `~/.local/bin/soffice` adds its own fixed `-env:UserInstallation`, which defeats the private profile of `to_docx`; parallel jobs then disturb each other and the results vary from run to run. Use the system `/usr/bin/soffice` (installed 2026-11-17, no shim on the `PATH`; `soffice-raw` was the workaround before). In production `to_docx` has its own profile per call, so no `UserInstallation` is needed; only a bare `soffice` call (`tests/test_convert.py`) needs `export UserInstallation=file:///tmp/lo_profile` in a container without a passwd entry (see `handover.md` 5.9).

### Low agreement with w2l (looked at 2026-11-17; paused before the final numbers)

The first T3 number (median recall 0.945, 77 files below 0.9) is mostly the **metric**, not lost text. On the files looked at (`falkum`, `Lodrup`, `3.3 Chen`, `kraemer`, `kolb`) the old route's word list had **w2l artefacts** that the pandoc route does not have: environment names (`styleparagraph`, `stylelsabstract`, `stylelistparagraph`: `words()` now drops `\begin{...}`/`\end{...}`), words split inside (`l earner s`, `ch é ngyǔ`), the reference list left in the text (889 words in `Lodrup`; `words()` now cuts both routes at a line `References`/`Bibliography`). With the new `words()` `falkum` goes from 6160 old words / 1392 missing 5-grams to 4834 / 42, `3.3 Chen` 204, `kraemer` 90, `kolb` 193 (the examples: `ex key` labels and the "main clause with a" paradigm lines, to look at). The title/author block is a `%% title:` comment in the pandoc route (by design, so not in the words).

### Final T3 numbers (full corpus run, 310 odt, finished 2026-11-17 17:47; `test_input/analyze_run.py`)

310 files, 0 errors (an earlier run lost 46 files to the pid limit of the container, see `notes/RESUME.md`; not a pandoc fault). With the current `words()`, from `pandoc_store`: **recall against w2l: median 0.985, mean 0.965, 31 files below 0.9; precision: median 0.984, 34 below 0.9** (after the `annotation text` fix below; before it 0.964 and 32). Details per file with the missing spans: `test_input/pandoc_below.txt` (private, not committed).

**Metric change (2026-11-17, `tests/corpus/pandoc_checks.py` `words()`):** accent commands are turned into characters with `langsci.latex.accents.latex_to_unicode` (then NFC), the keys of `\label`, `\ref`, `\REF`, `\sectref`, ... are no words, and Greek command names (`$\mu$`) become the Greek letter. Same 310 stored pairs: recall median 0.985 -> **0.991**, mean 0.965 -> **0.978**, files below 0.9: 31 -> **11**; precision median 0.993, 14 below 0.9. Attribution of the 31 -> 11: accents alone 19, ref/label keys alone 19, both 11. The 11 left: `0.0 Table of Contents` and `CGC-front-matter` (table of contents field: correct), `Marques-Modalidade` (name index in the old text), `roehrs` (old 159 566 words, new 135 576: a 1250-word span "d and the cng feature bundle ... ein", to look at), `Chapter 4 Ezeizabarrena` (478-word span of a table/figure part), `2.5 Vacalopolou` (word list in a table, `\textgreek`/polytonic differences), `Loporcaro` (paradigm tables), both `Heiszenberger Pustka` (290-word span, the text is in both texts: probably a metric cut by a `References` line), `crossriver`, `Hengeveld & Fischer` (interlinear examples). The numbers in the rest of this section were computed with the old `words()`.

First sorting of the 32 files below 0.9 with the old `words()` (by the longest missing spans; **not yet verified one by one**):

| class | files | what it is |
|---|---|---|
| ~~real loss: paragraph style `annotation text` dropped~~ **fixed 2026-11-17** | `Fillers_refined_typology_final` (recall 0.853 -> 0.983: the sections under "Emerging topics" were empty), `CollVolOthering_Ch7` (0.994), `narr` (0.984), `wrembel` (0.968), `CGC-ch06` (0.873 -> 0.886), `CGC-ch03` (0.827 -> 0.829; both CGC are limited by the other causes below) | the rule `annotationtext\|commenttext -> comment` in `data/styles.csv` dropped every paragraph of that Word comment style, but the authors used it for body text (the files have no `office:annotation`). Decision of the maintainer: the rule is **deleted**; the style is now unknown and converted as a plain paragraph, with a line in the report (`unknown paragraph style 'annotation text': N times`). Open: real Word comments are not tested (no corpus file has `office:annotation`); check later whether pandoc lets comment text through |
| w2l artefact / front matter | `0.0 Table of Contents` (recall 0.086: the table of contents is a field, the new route does not keep its text, which is right), `CGC-front-matter` (same, 1227 words of the table of contents) | not a loss |
| back matter | `Marques-Modalidade` (name index 74 305-74 848), `2.2 Zumstein-Duchet` (bibliography tail) | the old route keeps the index and the reference tail as text; check that the new route moves/drops them on purpose |
| examples and tables (words differ, text probably present) | the `CGC-ch02/03/04/06/07/08/09/10/11` chapters, `crossriver`, `alienability_contrast_mande4`, `kießling`, `06`, `Aboh_Foko Mokam`, `fabregas`, `fedden`, `Ravnanger`, `Hengeveld & Fischer`, `04_Hernandez`, `Vacalopolou`, `Loporcaro` | **Metric noise, two causes (checked in the stores, 2026-11-17):** (a) *bkm words*: w2l writes every cross-reference as `\ref{bkm:Ref445900201}` (a LibreOffice bookmark name). `words()` drops the command `\ref` but keeps its braced argument, so every reference adds the two words `bkm` and `ref445900201`. Old route: 42 files, 2421 `\ref{bkm:...}`, 1461 `\label{bkm:...}` that have a reference, 635 labels without any, 0 references without a label. The new route has no `bkm` key at all (it writes `\sectref{sec:key:10.2}`, `\tabref`, `\figref`). (b) *accent commands*: w2l writes `ba\c{l}ay`; `words()` removes `\c` and leaves `ba l ay` (three words), which never matches the new text. Fix for the metric: drop the argument of `\ref`, `\label`, `\sectref`, `\tabref`, `\figref`, and resolve accent commands (`\c{l}`) before splitting. **Not metric noise**: see "example references" below |
| unclear, to look at | `roehrs` (recall 0.849 and precision 0.995: 25 000 words fewer in the new text, spans of 1300 words), `Chapter 4 Ezeizabarrena` (491-word span), `Final_Heiszenberger-Pustka_schwa` and `Heiszenberger Pustka` (290-word span, but the text IS in both: a metric cut), `Teko-fillers` (text in both: metric cut at a `References` line) | verify with the text of the span in both stores |

**Example references (corrected):** my first reading, "references to numbered examples are plain text in the new route", was too strong. The new route writes `\REF{ex:key:6b}` for example references (13 392 `\REF` in the new texts, 11 682 in the old ones). What does come out as plain text is a Word *cross-reference field* to a list number: w2l writes it as `\ref{bkm:Ref499813634}` (`CGC-ch09`: "Consider the sentences in `\ref{bkm:...}`", new: "in 21"). The maintainer says bkm references are rarely used in the real books, so this is **not worked on**. Of the old `\ref{bkm:...}` (2421 in 42 files, 0 without a label) the new route has none.

**Greek and Cyrillic (maintainer, 2026-11-17):** they stay Unicode; no math mode, no `\textgreek`, no `\textcyrillic`. Corpus: the new route has none of these commands and keeps the characters (Greek in 76 files, Cyrillic in 30; polytonic Greek (U+1F00-1FFF) in 8 files, 44 characters); w2l writes 1091 `\textcyrillic`, 59 `\textgreek`, and for polytonic words math letters like `\alpha \lambda o\gamma \text{\textgreek{'i}}`. So the new route is already as wanted. Polytonic Greek must be kept in tests of the pandoc backend (not yet a test).

### Deeper look at the files below 0.9 (2026-11-17, evening)

**Second real loss: the omit rule for `header`, `footer`, `marginalia`.** `data/styles.csv` omitted these paragraph styles (page header/footer text and margin notes). Header and footer of a page are not part of the document body (pandoc ignores them in a docx), so a body paragraph in such a style is body text. Corpus (w2l texts, `\begin{styleFooter}` etc.): `Footer` 27 481 words in 3 files (`roehrs` 27 250: 932 paragraphs, 94% of that text absent from the new route; `04_Hernandez` 155, `DISS` 76), `Header` 414 words in 4 files (`06Anderson` 319, `Aboh_Foko` 55, `sekerina`, `Fooni`), `Marginalia` 1401 words in 3 files (`Chapter 4 Ezeizabarrena` 1306: its abstract; `Gotthard`, `13_Muchembled`). The three names are **removed from the omit rule** (the contents, toc and index styles stay omitted: they are generated lists). The 11 files were converted again: `roehrs` 0.849 -> 0.997, `Chapter 4 Ezeizabarrena` 0.860 -> 0.970, `06Anderson` 0.981, `04_Hernandez` 0.982. The report now lists the style (`unknown paragraph style 'footer': 932 times, converted as a plain paragraph`). Test: `test_body_text_in_the_styles_of_page_headers_footers_margins_and_comments_is_kept`.

**`bka` labels:** none. The only key of a `\ref` in the w2l texts is `bkm:` (2421, each with a label); `bka` occurs once, as the text "bka." in `mitrofanovaminor`.

**`latex_to_unicode` is part of the w2l conversion now.** `w2l.replace_w2l_macros` (the first w2l step) applies `langsci.latex.accents.latex_to_unicode`; the hand-written table of about 95 accent pairs in `converter_helpers.explicitreplacements` is removed (the Greek `$\alpha $` entries stay). The w2l texts had 2283 accent escapes in 64 files that the table did not cover (`\c{l}` 1497, `\^c` 362, `\H{a}` 47, `\=\c`, `\~\i`, `\.e`, `\.g`; the bulk is Kagayanen and Nivaclé); the pandoc route has none, it writes Unicode. The table had a bug as well: `\v{Y}` gave Ž. The pandoc route needs no such step (it never writes an accent command); the shared layer is not touched. Not changed, to be decided: the table also maps `$\Beta $` to lower case `β` and `$\Epsilon $`, `$\Lambda $`, `$\Tau $` ... to lower case (capital letters are lost). Test: `test_w2l_accent_commands_become_characters_and_greek_math_letters_unicode`.

**Metric, second round** (`words()`): the formatting commands `\textit`, `\uline`, ... are removed without a space and braces are dropped (`t\uline{e}nnis` is one word, as in `Heiszenberger Pustka`), column specs and `\multicolumn{2}{c}` are no words (`Loporcaro`: "2 c 3 c").

**Result of the full corpus (310 files, stored texts):** recall median **0.988**, mean 0.974, **6 files below 0.9**; precision median 0.988, 17 below 0.9. (The metric of the second round is stricter than that of the first, so the mean is a little lower than 0.978 although files were repaired.) The 6, looked at with `test_input/diag_span.py`:

| file | recall | cause |
|---|---|---|
| `0.0 Table of Contents`, `CGC-front-matter` | 0.08, 0.38 | the table of contents is a field; omitting it is right |
| `2.5 Vacalopolou` | 0.80 | w2l writes Greek words as Latin transliteration (`bloghm enoc`) and Symbol-font characters as `[F0FC?]`; the new route has the Greek characters. Not a loss (the new route is better) |
| `CGC-ch08` | 0.885 | interlinear examples: 92-100% of the words of the missing spans are in the new text, a few dozen words further on (order of words or glosses differs); probably not lost, not checked line by line |
| `Final_Heiszenberger-Pustka_schwa` | 0.897 | the paragraph is in both texts (checked with a search for four phrases of it) but at another place relative to the figures with captions; same text, other position |
| `Marques-Modalidade` | 0.899 | the name index at the end: 66-73% of the words of the missing spans are in the new text at the same place; layout of the index differs, not checked further |

### Third round (2026-11-17, night)

**bka:** no `bka` anywhere. The bookmark names of the 310 odt files start with `_Toc` (6589), `_Ref` (4645), `_Hlk` (3635), `_CTVL` (698), `ex` (530), `__RefHeading` (316), `_heading`, `_ENREF_`, `OLE_LINK`, `__RefNum`, `_GoBack`; the reference names with `_Ref` (2741), `ex` (728), `__RefNum`; w2l writes `_Ref...` as `bkm:Ref...`. The string `bka` occurs only inside the surname Korobka.

**Greek letters keep their case** (`w2l.GREEK_MATH`, built from w2l's own table `writer2latex/latex/i18n/symbols.xml` in `writer2latex.jar`): the old hand-written table turned `$\Beta $`, `$\Epsilon $`, `$\Lambda $`, `$\Tau $`, `$\Phi $` ... into lower case, mapped `\epsilon` to ε although w2l writes U+03F5 (ϵ) for it and ε (U+03B5) as `\varepsilon`, and had no `\varphi`, `\varepsilon`, `\vartheta`, `\varsigma`, `\varrho`, `\varpi` (the corpus has `\varphi` 108 times, `\varepsilon` 8). w2l has commands only for the capitals without a Latin look-alike (Γ Δ Θ Λ Ξ Π Σ Φ Ψ Ω), so the others reach us as characters already. One math group with several letters (`$\mu \mu $`) becomes several letters. Two characters share a command in w2l (`\varphi` = U+03C6 or U+03D5, `\varsigma` = U+03C2 or U+03DB): the first is taken (not recoverable). Tested.

**Reporting:** the two table-of-contents files (`0.0 Table of Contents`, `CGC-front-matter-2023-01-21`) are no longer reported (`TOC_FILES` in `test_input/analyze_run.py`); the statistics are over 308 files.

**Metric, third round** (found by looking at the 16 files with precision below 0.9): w2l's character styles `\textstyleX` are inline formatting (`\textstyleGrammaticalGloss{d}2\textstyleGrammaticalGloss{abs}` is the word `d2abs`, as in the new text); the pattern that dropped the keys of `\ref` also dropped the text of `\textstylereferencetext{...}` (name contains `ref`): now only names that end in `ref`/`REF`; combining marks are removed before the comparison, because w2l loses diacritics on IPA letters (its own warning "Diacritics on the following phonetic characters might have been lost", e.g. `gʊ́n` becomes `gʊn`): the new route is the better one there.

**Result (308 files):** recall median 0.990, mean 0.983, **2 files below 0.9**; precision median 0.990, mean 0.980, **10 files below 0.9**.

**The 10 files with precision below 0.9 (text that only the new route has):**

| files | what it is |
|---|---|
| `Afterword_Piller`, `Grollemund-et-al-Bantoid-NC18`, `dahl`, `Wiemann in LSP template` (2 files) | **the reference list stays in the text** (1000 to 12 000 words; the bib block is empty). The heading and the first entry are glued: `\section{}` then `ReferencesAhonen, A. K. (2021) ...`. Looked at in the docx of `Afterword_Piller` only: the heading is a numbered list item (`lsSection1`, `numPr`) followed by an `EndNoteBibliography` paragraph that opens a complex field `ADDIN EN.REFLIST`; the pandoc output suggests that its docx reader puts the heading text into the next paragraph (not tested separately). `Piller` and `Grollemund` have EndNote markers; the other three were not checked |
| `P2_Chapter 4_Bowker`, `P2_Chapter 6_Moorkens-Dogru`, `P3_Chapter 8 _Zimina-Poirot` | the heading is a list item: `\item References` in an `enumerate` (numbered heading); the entries follow as plain paragraphs and stay in the text |
| `04_HernandezGreen` | heading `\section{Referencias}` (Spanish) |
| `2.5 Vacalopolou` | w2l writes Greek words as Latin transliteration, the new text has the Greek (new route correct) |

Cause of the first three rows: the shared `markup.reference_list` converts the list only after a line that is exactly `References`; the pandoc route writes that line only for a paragraph in a reference-heading style. Over the whole corpus 152 files have bib entries in both routes, 14 only in the new one, 10 only in the old one; and **about 70 new texts have a References-like heading that is not a bare line** (`\subsection{References}` 32, `\item References` 7, `\subsubsection{...}` 5, `\paragraph{...}` 2, `\section{Literatur}`, `\section{\textbf{References}}`, ...) and no converted entries. Under decision 13 a heuristic is allowed where the pattern is frequent and the repair cheap and safe: this is frequent (about a fifth of the corpus). **Proposal, not done** (a change of the shared layer, so of w2l output too, only where it converts nothing now): let `reference_list` also split at `\section{References}` and its relatives (`\(sub)*section*`, `\paragraph`, `\item`), and let the Lua filter put the heading text and the first entry of an EndNote list into separate paragraphs.

**The 2 files below 0.9 in recall:** `2.5 Vacalopolou` (w2l transliterates Greek) and `Final_Heiszenberger-Pustka_schwa` (a paragraph at another place relative to the figures with captions; same text).

**Polytonic Greek (looked at briefly):** the 8 odt files with Greek Extended characters (U+1F00-1FFF, 44 characters) arrive complete in the new text: the counts per file are equal and all Greek words (4 to 156 per file) are identical after NFC; a word typed with a combining mark (`ι` + U+0301) stays as typed. w2l has none of these characters (it writes math letters). `Aboh_Foko Mokam` has 27 times U+1F72 (`ὲ`, Greek epsilon with varia) inside Latin Gungbe words (`jὲ`): almost certainly a font/typing accident of the author, kept as typed. Test `test_polytonic_greek_stays_unicode_as_typed`. Not tested: a compile with a polytonic-capable font.

### Fourth round: the full rerun with all changes of the day (2026-11-17, finished 19:49; 310 odt, `test_input/analyze_run.py`)

**Rows:** 310, **4 error rows**: `4. Loporcaro revised version` (skipped by decision: `soffice` grows without limit on it, about 30 MB/s; it killed a session; not looked at further), `Fooni` (pandoc: "Heap exhausted" at the 500 MB heap limit of the run), `Wiemann in LSP template` and `Wiemann in LSP template_Final_December_2025` (soffice above the 900 MB fence, 932 and 934 MB). The last three are limits of the 2 GB container with the run's fences (`SOFFICE_MAX_MB=900`, `PANDOC_MAX_MB=500`), not defects of the route; `DISS` (7 MB) and `8 Dictionary` (34 MB) converted. The library has the same fences with higher defaults (soffice 1500 MB and the time limit, with all its processes killed; pandoc heap 4000 MB).

**Result (304 files: 310 minus 2 tables of contents minus the 4 error rows):** recall median 0.990, mean 0.983, **2 files below 0.9** (`2.5 Vacalopolou`, `Final_Heiszenberger-Pustka_schwa`, both as before); precision median 0.991, mean 0.984, **3 files below 0.9**: `2.5 Vacalopolou` (Greek, new route correct) and two reference lists left in the text, `12. Köhlich revised version` (`\section{Bibliography}\label{...}`) and `21_Guerrero_Relativas_proofed` (`\section{Referencias}\label{...}`): **the heading regex of `markup.reference_list` did not allow the `\label` that the converter puts behind the heading; fixed** (`_REFERENCE_HEADING`, test case in `test_convert.py`). Applied to the 66 stored texts without entries it finds the list in exactly these two and no other; the figures above are of the run (before the fix), so they change only after a new conversion.

**Metric (`pandoc_checks.words()`):** the reference list that the *old* route leaves in the text is cut with the rule of `markup.reference_list` (last heading in the last 40%), plus w2l's own heading forms (`{References}` in a style environment, `\section{\bfseries References}`, `\textsf{\textbf{Referencias}}`, `Referencias`). Before this, 4 files (`Eide`, `CHAPTER_1_Massey`, `03_Mora&Ortiz`, `15_Bertet&Creissels`) showed a recall of 0.72 to 0.85 only because the new route had moved the list into the bib block and the old one had not: no text was lost.

**Decided earlier today and no longer open:** the reference-list heading is looked for liberally (section commands, list items, EndNote glue, other languages), the last one in the last 40% of the text (RESUME.md, 20:30 (a)).

### M3 closed: T4 against the edited tex and the style table (2026-11-17, evening)

**T4** (`test_input/pandoc_t4.py`, output `test_input/pandoc_t4.txt`): 210 pairs (the `strong` rows of `odt_tex_mapping.csv` with a post-processed tex, the best candidate per odt, stored texts of both routes). Recall = share of the word 5-grams of the edited tex that the converted text has (same `words()` as T3).

| | new (pandoc) | old (w2l) |
|---|---|---|
| recall against the edited tex, median | 0.927 | 0.930 |
| recall, mean | 0.902 | 0.908 |
| footnote count equal to the edited tex | 140 pairs | 147 |
| tables within +-1 | 179 | 178 |
| examples (`\ea`) closer to the edited tex | in 38 pairs | in 33 |
| figures closer to the edited tex | in 44 pairs | in 18 |
| sections (any level) fewer than in the edited tex | 92 pairs | 93 |

**Criterion "new >= old - 0.02": 195 of 210 pass (93%), 15 fail** (192 before the caption fix of M4, below). The new route is slightly worse on average (mean 0.902 against 0.908), not worse in the median by more than 0.003. The gate T8 asks "T4 recall not worse": this is *almost*, not yet met. The failures, read from the longest lost spans only (edited text that the old route has and the new one lacks; **causes not verified per file**): the order of text and figures (`Heiszenberger`, two files: 220 and 137 words are in the new text but in other 5-grams; the edited tex has 10 figures, neither route writes a `figure` there); spans of 15-30 words inside glossed examples and language tables (`06Anderson`, `Doleschal`, `Ravnanger`, `Bhattacharya`, `Corbett`, `HernandezGreen`). **My first reading, "text boxes and shapes" for `Pakendorf`, `Hartmann-Nichols` and `Kaislaniemi`, was wrong** for `Hartmann-Nichols` (a caption with a footnote, fixed in M4) and has no evidence for the others (their docx has no text boxes). The section counts of both routes are lower than the edited tex in the same number of pairs (the editors add levels), so they say nothing about the route.

**Two metric bugs found by T4** (both in `pandoc_checks.words()`, they cost the new route recall): `{\textasciigrave}speak` and `\textquotesingle{}hab` lost the word, because the braces went first and `\textasciigravespeak` was read as one unknown command. Fixed; T3 then gives recall median 0.990 mean 0.985, precision median 0.992 mean 0.987 (2 files below 0.9 in recall, 1 in precision).

**Style table** (`data/styles.csv`, 70 -> 74 rows) and report: the corpus run reported 176 distinct unknown styles in 99 files, most of them in one or two files (they stay in the report: that is what the report is for). Some of the frequent ones were *bugs of the table*, not unknown styles: patterns with `ß` (`fußnote`, `fußnotemaster1`, `fußnotentextzchn`) never matched because the compared form is case-folded (`ß` -> `ss`): the patterns are now case-folded too (`styles.py`); `fotnotetekstteg` was a typo of `fotnoteteksttegn`; `Italiques Caractère Article` and `PetitesMaj Article` (French Word: italic, small caps) and Word's `X + Italic` / `html-italic` are character styles that mean italic / small caps; `footnote text1`, `Body Text Indent1`, `Footnote Characters1` are numbered duplicates of known styles. Test `test_style_names_of_the_corpus_that_were_reported_as_unknown`. Left unknown on purpose: `annotation text` (10 files; user decision of today: no rule), `footer` (5 files, 946 paragraphs; what these paragraphs are was not looked at), the one-off character styles of web pages (`ng-binding`, `whitespace-normal`, ...). The CLI prints the report (`doc2tex`, `doc.report`); the web page is M5. The stored corpus run still has the old report lines (it was made before the table fix).

**M3 is closed** as far as measured: gb4e examples from styles and numbered lists, captions, figure names, style table and report, T4 measured (91% within tolerance, see above). **Next: M4** (colour and underline pre-pass, fields -> references, OLE/WMF/EMF, shapes and text boxes, tracked changes; T7 languages, T5 compile).

### M4, first step: captions, and what the shapes need (2026-11-17, evening)

**Shapes and text boxes** (`test_input/shape_text.py`): 21 of the 310 files have shapes or text boxes with 3 or more words of text, 86 shapes in all. The first 6 words of 63 are in the new text, of 12 in the old one. So the pandoc docx reader already carries most shape text; **23 shapes in 13 files are lost**, mostly captions of drawn figures (`Dissertation Sorak`: 7 of 8) and text boxes that hold an example or a table (`Manuscript_revised`, `15_Bertet&Creissels`, `DISS`). Not yet looked at why.

**Caption bug** (found through `Hartmann-Nichols`, whose T4 recall against the edited tex was 0.732 for the new route and 0.755 for the old one): Word's caption style is indented, pandoc reads such a paragraph as a block quote inside the style's div, and the filter turned the block quote into raw LaTeX before the float was built, so the caption was empty (`\caption{}\label{fig:key:}`), and a footnote in it (76 words) vanished. Fixed in `data/langsci.lua` (`flatten_captions`, `caption_of`): the caption is one paragraph of inlines, keeps italics and footnotes (the label "Figure 1:" is cut off at the inline level), and **a caption wholly in italics or bold is plain** (this also repaired `**Figure 1: A map**`, which would have left an unbalanced brace).

**Floats without a caption** (maintainer, 2026-11-17): authors do write them. A **figure** without a caption, or `Figure 3:` alone, gets `\caption{please provide a caption}` and a numeric label that no caption of the document has (the next free number). A **table** without a caption stays a **bare tabularx**, no float: 874 of 1336 tables had none (concentrated in files with many small tables: `Manuscript_revised` 235, `DISS` 90), the edited chapters have 32% bare tabulars and almost no captionless floats (16 of 642 table floats, 3 of 457 figure floats), and a float around a tabular inside an example environment breaks it. (`\ea`...`\z` spans cannot be found reliably, so there is no check on them: the rule is structural.) A caption without a number has no label. Result on the corpus after this: 1690 captions, 166 of them the placeholder (165 figures, 1 table, the one being `Table N:` alone), no label without a number.

**Numbers after the caption fix** (304 files): T3 recall median 0.991 mean 0.985 (2 below 0.9, as before), precision median 0.992 mean 0.987 (1 below 0.9); T4 195 of 210 pairs within tolerance.

**Robustness** (T6, maintainer): damaged and password-protected files are not supported by choice; `doc2tex` ends with one line ("cannot convert FILE: pandoc failed (63): couldn't unpack docx container ... damaged and password-protected files are not supported") and exit status 1, no traceback (test added). Speed is no criterion of the parity gate.

### M4, second step, and M5 (2026-11-17 night, 2026-11-18)

**Captions with no table or picture next to them.** 343 captions in the corpus had no neighbouring table or picture; the filter wrote them as a TeX comment (`%% NOTE: caption without a table or figure: ...`), so **their text was lost**. 280 of them were paragraphs in the caption style that are no captions at all (headings and the like written in the style `Caption`), 44 were `Table N:` captions, 19 `Figure N:`. Now a numbered figure or table caption is a float with the note `%% drawing missing: there is no picture next to this caption` (139 in the corpus) or `%% table missing: there is no table next to this caption` (106, 91 of them in two files whose tables are text), so that its label exists for `\figref`/`\tabref`; any other caption-style paragraph stays a paragraph. The shape test (`test_input/shape_text.py`) strips the label of a caption before it looks for it: 67 of 86 shapes and text boxes of 3 or more words are found in the new text (15 in the old one); the 19 that are not are drawings and text boxes with tables or examples (`Dissertation Sorak`, `DISS`, `Manuscript_revised`, `TENETEHARA`).

**Numbers after it** (304 files, 310 rows, the same 4 error rows): T3 recall median 0.991 mean 0.986, **1 file below 0.9** (`2.5 Vacalopolou`, Greek: the new route is right), precision median 0.992 mean 0.987, 1 below 0.9; T4 **199 of 210 pairs** within 0.02 of the old route (mean recall 0.904 against 0.908 for w2l).

**Web application (M5, `web/`).** `doc2tex` takes `.docx` and `.odt` (`.doc` is possible but off), offers the converter (`DOC2TEX_CONVERTERS`, default `w2l` until the switch) and an author key, shows the converter's notes (unknown styles, figures without a caption, pictures that were not converted) on the result page, runs LibreOffice and pandoc with memory limits (`SOFFICE_MAX_MB`, `PANDOC_MAX_MB`), checks docx and refuses protected odt, and says in one message what is wrong with a file that cannot be read. `install.sh` installs pandoc; `--no-w2l` leaves Java out. Design and limits: `web/docs/webapp.md`, "The converters of doc2tex". Not tried inside `bwrap` (not allowed in the development container).

**Documentation.** `new/docs/doc2tex-manual.md` (authors and office), `new/docs/doc2tex-pandoc-route.md` (developers).

**Sanity check and citations** (maintainer request): the dash rules skip labels, `\cline`, `\cmidrule`, references, file names, citation keys and tikz/pgfplots code; a year after a capitalised word that is no author (`In 1999`, `November 2000`) is neither questioned by the sanity check nor made a `\citealt{In1999}` by the converter (`texpatterns.CAPITALISED_BEFORE_YEAR`, without words that are also surnames).

**Charts (done 2026-11-18).** pandoc drops charts. `langsci/conversion/charts.py` rebuilds plain bar, line, scatter and pie charts as pgfplots code (style `langsci plot`, macro `\lspPie`, package `langsci-plot` added to the preamble) at the place of a marker that it puts into the docx; the filter makes a figure of it with the caption next to it. **Every chart carries the comment `%% NOTE: this chart was extracted ... It can be faulty: a person has to check it against the original`, and the report counts the charts** (maintainer: it is fine if only plain charts work, as long as that note is there). Data: Word's docx has them in the chart part; **LibreOffice writes the chart parts of an odt without the data** (charts without a header row), so for an odt the charts are read from the odt itself and paired with the drawings in document order. Tried on the two charts of `CHAPTER_4_Loock_Vicente_Lopez` (the code compiles with lualatex; one real bug found on the way: LibreOffice writes a bare `&` into an attribute of an odt chart) and on synthetic charts. **Corpus run with charts (2026-11-18, 310 rows):** 74 charts in 15+ files (e.g. `soesman`, `narr`, `Kaislaniemi`, `Dissertation Sorak`), 4 error rows as before (Loporcaro skipped; Fooni heap; 2 Wiemann soffice > 900 MB). The first run with charts exposed two bugs that the synthetic tests did not: (1) in `Dissertation Sorak` charts sit inside text boxes (a drawing in a drawing): the regex cut the XML and pandoc refused the file; (2) marker words stayed in the text when a chart is anchored in a caption paragraph (`Fig. <chart> 25: text`), and a caption number glued to the marker (`LSPCHART625`). Fixed (stack matching, `ENDLSP` terminator, markers become pictures anywhere, pictures lifted out of caption paragraphs); the second run also gave the pictures of 5 more files their captions (`2.3 McLelland`, `vihmanetal`, `Hartmann-Nichols`, …). T3 recall median 0.991 (1 file below 0.9), precision median 0.991 (3 below 0.9: `narr` and `Kaislaniemi` because the chart data are words and numbers the old text does not have, `Vacalopolou` as before); T4 199 of 210 pairs within 0.02, unchanged.

**T7 (languages other than English; `test_input/pandoc_t7.py`):** of 58 non-English manuscripts, 3 lose one letter each (`Ø` and `å`/`à`, all inside tree diagrams and text boxes), 1 has a TeX quote ligature, 4 lose some non-breaking spaces (`soesman` 39 to 17, `DíazMontenegro` 10 to 1; the others have one). No file loses a script or an accent systematically: T7 is met. Another bug found with it, in the shared citation step: `ISO 17100` became `\citealt{SO1710}0` (an author name started in the middle of a word and a year in the middle of a number): fixed in `markup.py`.

**Open in M4:** cross-reference fields (low value: the text patterns give `\REF` 5090 against 4551 in the edited chapters, `\figref` 705/666, `\tabref` 866/905, `\sectref` 1283/1753), EMF/WMF, colour, T7, T5 (`new/tests/corpus/pandoc_t5.py` is written; this container has no xelatex).

**T5 (compile test, 2026-11-18, xelatex installed with tlmgr).** First sample (23 files): 17 compiled without error, 6 failed. Findings and fixes: (1) pandoc writes strike-through as `\st{}` (soul), the skeleton has ulem: now `\sout{}`. (2) `\uline{\textsubscript{..}}` stops ulem (also around `\footnote`): the underline goes inside the sub/superscript. (3) A heading that Word numbers like a list item arrives as a list with one heading (`\item \section{..}`): `lift_headings`. (4) A footnote in a caption stops TeX. **Maintainer's rule: the guidelines forbid footnotes in captions and section titles, and underlining except in very exceptional cases.** So no machinery to make footnotes in captions work: the note is left out of the caption, its text follows the float as a comment `%% footnote left out of the caption ...`, the report counts them; the sanity check has a rule for footnotes in captions and section titles; the report counts underlined passages (the sanity check already flags `\uline`). (5) Two files (`Mackenzie`, `new_sketch_gram_Beja`) took more than 120 s in xelatex: see the timing note in RESUME.md.

**T5 result (2026-11-18, `new/tests/corpus/pandoc_t5.py` over the 306 convertible manuscripts, xelatex, one run, 120 s limit): 292 compile without a LaTeX error, 14 do not.** Maintainer: all tex files get post-processing anyway, so compile problems in some are fine; no code for edge cases. Accepted, not fixed: `Bertet` (extra alignment tab), `Krasovitsky` (a footnote inside a caption of a table that the class cannot handle), `Afro-Mexican`, `CGC-ch03`, `CGC-ch09`, `Dissertation Sorak` (`\newline` before a list in a table cell / a line break in a cell), `Manuscript_revised` and `Mily Crevels` (indented text in a place that does not allow a paragraph), `Marques` (a subject index after the reference list), `crossriver` (an 8-column table that tabularx cannot fit), `roehrs` (footnote text), `Varga` (false positive: a text line that starts with `!`), `TENETEHARA` and `DISS_AHL` (an image that is used as a figure and again inline keeps the path `media/...`).
