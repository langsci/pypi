# The pandoc route of doc2tex (for developers)

How `doc2tex --converter pandoc` is built, where to change it, what protects the machine, and how it is tested. The users' side is in the
[manual](doc2tex-manual.md). The history, the decisions of the maintainer and the measurements on the corpus of 310 manuscripts are in
`history/notes/pandoc_strategy.md` (sections 4 to 14); this file describes the code as it is.

## 1. The pipeline

```mermaid
flowchart LR
    A[odt / doc] -->|soffice --convert-to docx<br/>time and memory fence| D[docx]
    B[docx] --> D
    D -->|pandoc -t json| S[styles of the document]
    S -->|classify: data/styles.csv| T[styles.tsv]
    D -->|pandoc -f docx+styles<br/>--lua-filter data/langsci.lua| R[raw LaTeX]
    T --> R
    R -->|shared layer: markup.py<br/>reference list, citations, hints| M[temp.tex, chapter.tex, zip]
```

1. **Input.** A `.docx` goes to pandoc as it is. An `.odt` or `.doc` is first made a docx by LibreOffice (`pandoc.to_docx`): pandoc's own odt reader drops
   paragraph and character styles, underline and small caps. Without LibreOffice an odt is read by pandoc itself and the report says what is lost.
2. **Styles.** `pandoc -t json` lists the custom styles that the reader found (`styles_of`: `custom-style` attributes of divs and spans) and the
   blocks (used to derive the author key). Each style is classified with `langsci.conversion.styles.classify` against `data/styles.csv`; the known ones
   are written as a tab-separated file (`kind`, `name`, `action`, `level`), the unknown ones are counted for the report.
3. **Filter.** `pandoc -f docx+styles -t latex-smart --wrap=none --track-changes=accept --lua-filter=data/langsci.lua` writes the raw LaTeX. The filter reads
   its settings from the environment (section 4).
4. **Shared layer.** `convertertools.Document` runs the steps of `markup.py` that belong to the layers of the backend (`PandocConverter.layers = ("shared",)`):
   citations, example skeleton hints, caption and reference patterns, table rules, blank-line hygiene, and `reference_list` (the reference section → BibTeX in a
   `verbatim` block). The w2l backend runs its own repairs as well (`STEPS`, in `convertertools.py`, tagged `"w2l"` or `"shared"`).
5. **Project.** `Document.ziptex` puts the chapter, the pictures (`figures/`, from `RawConversion.media`) and the LangSci skeleton into a zip.

The interface of a backend is `converter.Converter` (`convert(fn, wd, tmpdir, key) -> RawConversion`); `RawConversion.report` is the list of notes for the
person who converts, `media` the directory of the pictures, `key` the author key that the labels carry.

## 2. Where things are

| File | What |
|---|---|
| `src/langsci/conversion/pandoc.py` | the backend: routing, LibreOffice and pandoc runs with their fences, `styles_of`, `derive_key`, `run`, the report notes |
| `src/langsci/conversion/charts.py` | charts of a docx (DrawingML) or odt (ODF) as pgfplots code; `extract` puts a marker word in the place of every chart drawing before pandoc reads the docx |
| `src/langsci/conversion/svm.py`, `svmplot.py` | StarView metafiles (`.svm`, `ObjectReplacements/Object N`) of an odt as TikZ code (`svm.extract` puts a marker word in the place of the frame, as `charts` does); `svmplot` reads a chart back from the drawing as data (pgfplots) |
| `src/langsci/conversion/data/langsci.lua` | the filter: formatting, tables, captions and floats, pictures, examples, lists, sections |
| `src/langsci/conversion/data/styles.csv`, `styles.py` | the table of known word-processor styles and its reader |
| `src/langsci/conversion/markup.py` | the shared LangSci layer (text patterns), also used by w2l |
| `src/langsci/conversion/convertertools.py` | `convert`, `CONVERTERS`, `STEPS`, `Document`, `ziptex` |
| `src/langsci/cli/doc2tex.py` | the command; a file that cannot be read ends with one message and exit status 1 |
| `tests/test_pandoc_backend.py` | the backend on documents built by pandoc from markdown (about 40 tests) |
| `tests/test_conversion_styles.py`, `tests/test_convert.py` | the style table, the shared layer |
| `tests/corpus/pandoc_run.py`, `pandoc_checks.py` | the harness for the private corpus (T2 problems, T3 agreement with w2l) |

## 3. The filter (`langsci.lua`)

pandoc runs the filter in **passes**, the list at the end of the file:

| Pass | Function | What it does |
|---|---|---|
| 0 | `register` | flattens wrappers and caption paragraphs, finds numbered captions next to tables and pictures, names the pictures (`figures/KEY-N.ext`, or after a caption of up to three words) and saves them |
| 1 | `words_per_cell` | splits formatting containers in example lines at spaces (gb4e aligns word by word) |
| 2 | inline functions | `Emph` → `\textit`, `Underline` → `\uline` (not around a sub- or superscript or a note: ulem stops there; the report counts it), `Strikeout` → `\sout`, a heading that Word numbers like a list item is lifted out of its list (`lift_headings`), `SmallCaps` → `\textsc`, quotes (Unicode kept), spans by character style, notes, pictures in text |
| 3 | `build_examples` | numbered list items and runs of example paragraphs → `\ea … \gll … \glt … \z`, sub-examples, labels `ex:KEY:N` |
| 4 | block functions | styled paragraphs (`styled`: sections, abstract, quote, verbatim, comments), lists, block quotes |
| 5 | `top_level` | tables and figures into floats with their captions; loose captions |
| 6 | `Table` | tables that are not at the top level (in lists, quotes, examples): lean `tabularx`, no float |

**Floats and captions** (`caption_of`, `float`, `loose_caption`, `top_level`):

- A caption is a paragraph of the caption style, or any paragraph "Table N: text" / "Figure N. text" (`WORDS`: English, German, Spanish, French, Portuguese, Italian,
  Dutch) next to a table or a picture. The number and a separator are required, so that "Table 3 above shows …" stays text.
- A caption is a paragraph of inlines (`flatten_captions`: Word indents caption paragraphs, which pandoc reads as a block quote that the writer would
  make raw text), keeps italics, takes the footnotes out of the caption and of section titles (`without_notes`, `caption_latex`, `titled`: the guidelines do not allow them and TeX stops at one or hangs; the text follows as `%% footnote left out …`, `pandoc.FOOTNOTE_NOTE`); a footnote in a `\gll` line or its gloss line becomes `\footnotemark` with the `\footnotetext` after the example (`part_text`, `build`), and loses a wrapper `\textit{}`/`\textbf{}` that covers all of it (`unwrap_emphasis`).
- Every figure has a caption and a label: without a caption it gets `PLACEHOLDER` ("please provide a caption") and the next number that no caption uses.
  A table without a caption is **not** a float: it is a bare `tabularx` (the old route and the editors do the same; a float around a tabular in an example breaks it).
  A caption without a number has no label.
  The label is cut off with or without a number and with `.`, `:` or a dash as separator (`keyword_caption`: `Figure: text`, `Table 3 - text`); `caption_from` does this for every caption, also for the caption that a pandoc reader gives to a table (`b.caption.long`), so that every caption is written with `latex()` and its `%`, `&`, `_` are escaped.
- A numbered caption with no table or picture next to it (the picture is a drawing) becomes a float with a note (`%% drawing missing: …`,
  `%% table missing: …`) so that its label and text survive; any other caption-style paragraph is kept as a paragraph.

The filter is plain Lua; there is no pandoc-specific build step. When you change it, run `tests/test_pandoc_backend.py` and, if the output changes in a way
the tests do not cover, the corpus (section 6).

## 4. The interface with the environment

| Variable | Used by | Meaning |
|---|---|---|
| `LSP_STYLE_TSV` | the filter | the classified styles of the document |
| `LSP_KEY` | the filter | the author key (labels, picture names) |
| `LSP_FIGURES` | the filter | the directory the pictures are written to |
| `LSP_PLACEHOLDER` | the filter | the caption of a figure without one (`pandoc.PLACEHOLDER_CAPTION`; the report counts it) |
| `LSP_CHARTS` | the filter | the directory with the code of the charts (`chart-N.tex`) that `charts.extract` wrote; the filter turns the marker word `LSPCHART<N>ENDLSP` (anywhere in the text) into a picture that carries the code |
| `LSP_LONG_TABLE` | the filter | rows above which a table gets a "split by hand" comment (default 40) |
| `PANDOC`, `SOFFICE` | `pandoc.py` | full paths of the programs (default: `PATH`; the system `soffice`, not a wrapper script) |
| `SOFFICE_MAX_MB`, `PANDOC_MAX_MB` | `pandoc.py` | the memory fences (section 5) |

## 5. What protects the machine

Both programs can use a lot of memory. One manuscript of the test corpus makes LibreOffice grow by 30 MB per second; a 7 MB odt needs 1 GB in pandoc. On a
machine with little memory a conversion that is not fenced can kill the whole process, and with it other users' jobs. The fences are in `pandoc.py`:

- **LibreOffice** (`_run_soffice`): started in its own session with a profile of its own (`-env:UserInstallation=…`, a fresh directory per conversion); a loop
  looks every 0.2 s at the resident memory of all processes whose command line contains that profile (`soffice`, `oosplash`, `soffice.bin`; `/proc`, Linux)
  and **kills them all** above `SOFFICE_MAX_MB` (default 1500) or after `TIMEOUT` (180 s). `subprocess.run(timeout=…)` is not enough: it only kills the
  launcher and leaves `soffice.bin` running and growing.
- **pandoc** (`_run`): `GHCRTS=-M<PANDOC_MAX_MB>m` limits the heap (default 4000; the web application uses 2000). Over the limit pandoc exits with status 251
  and "Heap exhausted"; the call raises `RuntimeError`.
- Both raise instead of returning a partial result; `doc2tex` and the web worker turn the exceptions into messages. **Damaged and password-protected files are
  not supported, by choice**: the failure is reported, nothing is repaired.
- Zombie processes: LibreOffice starts helper processes (`gpgconf`, `gpg`, `gpgsm`) that are orphaned. A process that never reaps its children (for example a
  container whose pid 1 does not) collects them; in a container with a process limit they can fill it. Long runs are therefore started through
  `test_input/reaper.py` (a subreaper), see the notes.

## 6. Tests and the corpus

- `tests/test_pandoc_backend.py` builds small documents with pandoc from markdown (custom styles as `::: {custom-style="…"}`) and checks LaTeX fragments. It
  needs `pandoc` and is skipped without it; the soffice tests (`test_convert.py`) need `UserInstallation=file:///tmp/lo_profile` in the environment when
  soffice is run without a home directory.
- The **corpus** (310 manuscripts, private, not in git) is under `test_input/`. `tests/corpus/pandoc_run.py` converts it in batches with both routes and writes one
  JSON row per file and the converted texts; `pandoc_checks.py` has the checks: `problems()` (T2, markup that must never appear), `words()` and `agreement()`
  (T3, word 5-grams against the w2l text; the reference list, comments, commands and bookmark keys are not words). The scripts that read the results
  (`analyze_run.py`, `pandoc_t4.py` against the edited chapters of the press, `shape_text.py` for shapes and text boxes, `check_run.py`) are in `test_input/`.
  `history/notes/RESUME.md` has the commands, the memory and process watchdog, and the file-mode recipe.
- Numbers, measured on the whole corpus (2026-11-17): recall against w2l median 0.99, 2 files of 304 below 0.9; against the edited chapters 195 of 210 pairs within
  0.02 of the old route; median 2.3 s per file.

## 7. How to change things

- **A style is unknown.** Add a row to `data/styles.csv` (a name, or `re:` and a regular expression on the compared form: lower case, without spaces, `_`, `-`, `.`, `ß`
  as `ss`); the action vocabulary is in the header of the file. Add the name to `tests/test_conversion_styles.py`.
- **A caption word in another language.** `WORDS` in `langsci.lua`.
- **A new example style.** `styles.csv` with one of the `example-…` actions; the filter's `EXAMPLE` table maps the actions to the lines of an example.
- **A new construct.** Prefer the style route (a `Div` or `Span` with a `custom-style` and an action) to a text pattern. Text patterns belong in
  `markup.py` only if both converters need them.
- **A new note for the report.** `pandoc._text_notes` (counts in the finished text) or `UnknownStyles` (styles).
- **A new limit.** `pandoc.py` constants (`TIMEOUT`, `SOFFICE_MAX_MB`, `PANDOC_MAX_MB`) and, for the web application, `web/src/langsci_web/config.py`.

## 8. Charts

pandoc's docx reader drops charts. `charts.extract(docx, directory, odt)` replaces every `w:drawing` that points to a chart part by the text `LSPCHART<n>ENDLSP` and writes the pgfplots
code of the chart to `directory/chart-<n>.tex`; the filter (`marker_inlines` in `register`, `top_level`) turns the marker, wherever it stands, into a picture, so that the caption next to it is found and the chart
becomes a `figure` with its caption and label. The code only refers to the style `langsci plot` and the macro `\lspPie` of the package `langsci-plot` (`tex/langsci-plot.sty`, in the
skeleton); `RawConversion.packages` adds `\usepackage{langsci-plot}` to a document that has charts.

- **Nesting.** A text box is a drawing and can hold a chart: `charts._chart_drawings` matches the `w:drawing` tags with a stack and replaces the innermost drawing that holds the chart (a regex up to the first `</w:drawing>` cut the XML and pandoc refused the file). A chart anchored inside its caption paragraph (`Fig. <chart> 25: text`) is lifted out by `split_picture_captions` (`lift_pictures`) into a picture and its caption. The number of the marker ends with `ENDLSP` because a caption number can follow at once.
- **Data.** A docx made by Word has the data in the chart part (`c:numCache`, `c:strCache`). LibreOffice, when it makes a docx of an odt, writes the chart parts **without the data** of charts without a
  header row; the odt has them (`Object N/content.xml`, the local table). So for an odt `extract` takes the charts from the odt and pairs them with the drawings in the order of the document; if the numbers
  differ the data of the docx are used. LibreOffice also writes a bare `&` into an attribute of an odt chart (`Client & Prospection`): `charts.py` repairs that before it parses.
- **Only plain charts.** Bar and column (clustered, stacked), line, scatter and pie charts, 3D variants included, are converted: data, title, axis titles. Colours, scales, number formats, error bars,
  secondary axes and combined charts are not. A chart of another kind (area, radar, bubble ...) stays out, and the report says so.
- **Every chart carries a comment** (`charts.REVIEW_NOTE`, `%% NOTE: this chart was extracted ... It can be faulty: a person has to check it against the original.`) and the report counts them: the extraction is
  a convenience, not a conversion that can be trusted blindly. (Decision of the maintainer: it is fine if only plain charts work, as long as the note is there.)
- **Tests.** `tests/test_charts.py` (synthetic chart parts and docx) and `test_a_chart_of_a_docx_is_a_figure_with_pgfplots_code_and_its_caption` in `tests/test_pandoc_backend.py`. The generated code was compiled
  with lualatex and `langsci-plot.sty` on two real charts of the corpus (2026-11-18).

## 8b. Metafiles (svm) of an odt

LibreOffice keeps the drawing of shapes (`Pictures/*.svm`; pandoc does not read such a drawing from the docx at all) and the replacement picture of an embedded object (`ObjectReplacements/Object N`) as a VCL metafile: a list of lines, polygons and texts. `svm.extract(odt, directory)` replaces every frame that shows one by `LSPCHART<n>ENDLSP` (n from 1001, the charts of the docx from 1) and writes `chart-<n>.tex`; the filter does the rest as for a chart. Charts and formulas (own routes) are left alone; so is a metafile with bitmaps, gradients, hatches or arcs (named in the report; the picture of the docx stays).

- **Version a, the drawing:** TikZ, `x=0.01mm` (the unit of the metafile), colours, widths, dashes and fonts as in the file, every text centred on its middle (the metafile stores the advance of each character) so that another font does not move it, scaled by `\resizebox` to the width of the frame but never beyond `\linewidth`.
- **Version b, the chart as data:** if the picture is a line or a single-series column chart, `svmplot.chart_of` reads the axis labels, grid lines, series, legend and categories back and `charts.render` writes pgfplots (`langsci plot`, with the original axis range and ticks). Values are as exact as the drawing; names of categories that were not printed (every second year) are counted on; other categories are numbered. Scatter, pie, stacked, clustered and horizontal charts are not recognised: they get version a only.
- Both come in one file, named `<metafile>a` and `<metafile>b` in comments (`svm1a` when LibreOffice has replaced the name by a hash), each with a `%% NOTE:`; the person who finishes the text keeps one and deletes the other (`%% Two versions of this picture`).
- Tests: `tests/test_svm.py` with three charts saved by LibreOffice (`tests/data/svm/`). Compared with LibreOffice's own rendering of the same nine charts, the TikZ is near-identical, the data of b agree with the drawing to four digits.

## 9. Not done yet (milestone M4 of the plan)

Cross-reference *fields* as links (references are found by their text), EMF/WMF conversion, colour, the compile tests of a sample (T5) and the language tests (T7). The default converter of the package is still `w2l`; the switch and the
removal of the w2l code are milestone M6.
