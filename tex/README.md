# tex/: the LaTeX side of langsci

TeX files that belong to the langsci tools but are not Python. They live outside `src/langsci/` (the Python package), so that they can be developed, tested and, later, released as the LaTeX bundle on their own.

| File | What |
|---|---|
| `langsci-plot.sty` | the chart style: the pgfplots style `langsci plot` and `\lspPie`. A **token style** (minimal definitions); the press's real style replaces it. `doc2tex` writes charts that refer only to `langsci plot`, `ybar`/`xbar` and `\lspPie` |
| `tests/plot-test.tex` | one document with every kind of chart that `doc2tex` writes: vertical and horizontal bars, lines, scatter, one pie chart |

## How the files reach the package

`src/langsci/conversion/skeleton/` (the project that `ziptex` puts into the zip) contains a **symbolic link** to each file of this directory that the zip needs (`langsci-plot.sty`); `shutil.copytree` and the wheel build copy the content. Edit the file here, never the link. A document that has a chart gets `\usepackage{langsci-plot}` in `localpackages.tex` (not built yet).

## Test

`tests/test_tex_plot.py` compiles `tests/plot-test.tex` with `lualatex` (needs `pgfplots` and `pgf-pie`; skipped without them). By hand:

    cd tex/tests && TEXINPUTS=..: lualatex plot-test.tex

## Not here yet

`langscibook.cls`, `langsci-optional.sty` and the other files of the skeleton are still in `src/langsci/conversion/skeleton/`. They can move here (and be linked back) when the bundle is prepared.
