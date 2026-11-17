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
| T6 robustness | all 310 files: no crash, a time limit (30 s), memory; empty paragraphs, damaged zips, password-protected files, `.doc` without `soffice` give a message, not a traceback | extend the corpus test |
| T7 languages | **French** (`9. Renner & Renwick`: non-breaking and narrow non-breaking spaces, guillemets), **Spanish** (`02`, `Mily Crevels`, the CGC volume), **German** (`Algorithmische Übersetzung`, `HBDT_KWalter_neu`, `Varga_2024_...`: `„...“`, `ß`, umlauts), **Italian** (3 files), **Portuguese** (3 files): characters survive, quotation marks are not turned into TeX ligatures, `\textsc` in glosses stay | picked from `odt_features.csv` by `language` |
| T8 parity gate for the switch | T2 clean on 310; T3 within the allow list on >= 95% of the files with a w2l result; T4 recall not worse; T5 clean on the sample; speed (pandoc route <= the w2l route per file) | then `converter` defaults to `pandoc` and w2l is removed |

## 10. Milestones

| | Step | Result |
|---|---|---|
| M0 (done) | mapping, features, option comparison, prototype, this note | `tests/corpus/*.csv`, `notes/pandoc_experiments/` |
| M1 (done 2026-11-17) | the converter-independent text post-processing is in `langsci/conversion/markup.py`, the w2l repairs and the w2l backend in `w2l.py`, the interface in `converter.py`; `convertertools.STEPS` runs them in the former order (each step tagged "w2l" or "shared"); `convert(..., converter="w2l")` | no behaviour change: the output of the old `getModtext` and the new `postprocess` is identical on the 1804 tex files of the corpus and on two synthetic w2l-like texts; every step but two changes some of them. Two steps never do (findings below) |
| M2 (done 2026-11-17) | pandoc backend: routing (docx/doc/odt), `langsci.lua` v1: text, notes, lists, headings, lean tables, `\textit`; T2 and T3 harnesses; `--converter` option | the corpus runs end to end |
| M3 | examples from styles and lists (gb4e rules), captions, labels, graphics names, style table + report | T4 on the pairs with examples |
| M4 | colour and underline pre-pass, fields -> references, OLE/WMF/EMF conversion, shapes, tracked changes | T7, T5 |
| M5 | web: converter choice and key option, report on the result page, installer (`pandoc`, `soffice` stay, Java and `writer2latex` become optional), docs | |
| M6 | parity gate (T8), default switch, delete w2l code and the Java dependency | |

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

**To resume:** the runner has `--store DIR` (keeps `NAME.new.tex` and `NAME.old.tex`, so the metric can be changed without converting again); a stored run was started and stopped (57 of 310 files). Run it again with `soffice` installed in the system (no shim), `--jobs 3`, then: compute recall/precision with the new `words()` from the stored texts, list what is still below 0.9, and for each of those look at the missing spans (`/tmp/diag.py` idea: old 5-grams not in the new set, merged into spans) to sort them into: w2l artefact, title/author block, example paragraphs (to look at), real loss.
