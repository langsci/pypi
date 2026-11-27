"""Charts of a docx or odt as pgfplots code.

pandoc's docx reader drops charts (a `w:drawing` that points to `word/charts/chartN.xml`). Before pandoc reads a docx, `extract` replaces every such drawing by
a marker word (`LSPCHART<n>`) and writes the code of the chart to `<directory>/chart-<n>.tex`; the filter (`data/langsci.lua`) puts the code where the marker is, as a
picture with the caption next to it.

Where the data come from:

* a docx made by Word has them in the chart part itself (`c:numCache`, `c:strCache`);
* LibreOffice, when it makes a docx of an odt, writes the chart parts **without the data** of charts that have no header row (the caches are empty). The odt has them
  (`Object N/content.xml`, the "local table"), so for an odt `extract` is given the odt as well, takes the charts from there, and pairs them with the drawings of the docx
  in the order of the document (they have to be as many; if they are not, the data of the docx are used).

Supported: bar and column charts (clustered, stacked), line charts, scatter charts, pie charts (also the 3D variants of bar, line and pie). Anything else (area, radar,
bubble, surface, stock, combined charts of different types) is not converted: the drawing stays a drawing and the report says so.

The code refers only to the pgfplots style `langsci plot` (`STYLE`) and, for pie charts, to the macro `\\lspPie{30/A, 70/B}`, both defined by the package `langsci-plot`
(`tex/langsci-plot.sty` of the repository, in the skeleton). `PACKAGES` is what a document with charts adds to its packages.
"""

import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

STYLE = "langsci plot"
PACKAGES = "\\usepackage{langsci-plot}\n"
REVIEW_NOTE = (
    "%% NOTE: this chart was extracted from the word-processor file by a program (data, titles and axis labels only: no colours, scales or other formatting; "
    "only plain bar, line, scatter and pie charts). It can be faulty: a person has to check it against the original."
)
MARKER, MARKER_END = "LSPCHART", "ENDLSP"  # `LSPCHART3ENDLSP`: the end marks where the number stops (a number of a caption can follow at once)
MAX_PART_BYTES = 8 * 1024 * 1024  # a chart part is a few KB; a limit keeps a hostile file from filling the memory

C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
CH = "{urn:oasis:names:tc:opendocument:xmlns:chart:1.0}"
TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
DRAW = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
XLINK = "{http://www.w3.org/1999/xlink}"
BAR, LINE, SCATTER, PIE = "bar", "line", "scatter", "pie"
_CHART_ID = re.compile(r"<c:chart\b[^>]*?\br:id=\"([^\"]+)\"")
_RELATIONSHIP = re.compile(r"<Relationship\b[^>]*>")
_ESCAPES = {"#": r"\#", "$": r"\$", "%": r"\%", "&": r"\&", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "\\": r"\textbackslash{}"}
_BARE_AMPERSAND = re.compile(rb"&(?!(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#x[0-9A-Fa-f]+);)")  # LibreOffice writes "Client & Prospection" in an attribute of an odt chart as it is


class ChartError(ValueError):
    """A chart that cannot be written as pgfplots (an unsupported type, no data)."""


@dataclass
class Series:
    name: str
    values: list[float | None]
    x: list[float | None] = field(default_factory=list)  # scatter charts


@dataclass
class Chart:
    kind: str  # BAR, LINE, SCATTER or PIE
    series: list[Series]
    categories: list[str] = field(default_factory=list)
    title: str = ""
    x_title: str = ""
    y_title: str = ""
    horizontal: bool = False
    stacked: bool = False
    extra: list[str] = field(default_factory=list)  # more axis options, as they are written (`ymin=0`)


def _tex(text: str) -> str:
    return "".join(_ESCAPES.get(character, character) for character in text)


def _coordinate(text: str) -> str:
    """A category name as a pgfplots symbolic coordinate: the comma has to be protected."""
    return _tex(text).replace(",", "{,}")


def _number(text: str | None) -> float | None:
    try:
        value = float(text)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return value if value == value else None  # not nan


def render(chart: Chart) -> str:
    """The pgfplots code (or `\\lspPie`) of a chart; `ChartError` if there is no data."""
    series = [s for s in chart.series if any(v is not None for v in s.values)]
    if not series:
        raise ChartError("no data in the chart")
    categories = chart.categories
    if chart.kind == PIE:
        slices = [f"{v:g}/{_coordinate(categories[i]) if i < len(categories) else i + 1}" for i, v in enumerate(series[0].values) if v is not None]
        return REVIEW_NOTE + "\n\\lspPie{" + ", ".join(slices) + "}"
    options = [STYLE, *chart.extra]
    if chart.kind == BAR:
        options.append(("xbar" if chart.horizontal else "ybar") + (" stacked" if chart.stacked else ""))
    if len(series) > 1:
        options.append("legend pos=outer north east")
    if chart.title:
        options.append(f"title={{{_tex(chart.title)}}}")
    if chart.x_title:
        options.append(f"{'y' if chart.horizontal else 'x'}label={{{_tex(chart.x_title)}}}")
    if chart.y_title:
        options.append(f"{'x' if chart.horizontal else 'y'}label={{{_tex(chart.y_title)}}}")
    symbolic = chart.kind != SCATTER
    if symbolic:
        if not categories:
            categories = [str(i + 1) for i in range(len(series[0].values))]
        axis = "y" if chart.horizontal else "x"
        options += [f"symbolic {axis} coords={{" + ",".join(_coordinate(c) for c in categories) + "}", f"{axis}tick=data"]
        if not chart.horizontal and max(map(len, categories), default=0) > 6:
            options.append("x tick label style={rotate=45,anchor=east}")
    lines = ["\\begin{tikzpicture}", "\\begin{axis}[" + ",\n  ".join(options) + "]"]
    for item in series:
        points = []
        for i, value in enumerate(item.values):
            if value is None:
                continue
            if symbolic:
                x = _coordinate(categories[i]) if i < len(categories) else str(i + 1)
            else:
                x = f"{item.x[i]:g}" if i < len(item.x) and item.x[i] is not None else str(i + 1)
            points.append(f"({value:g},{x})" if chart.horizontal else f"({x},{value:g})")
        if points:
            lines.append(f"\\addplot+[{'only marks' if chart.kind == SCATTER else ''}] coordinates {{{' '.join(points)}}};")
            if len(series) > 1:
                lines.append(f"\\addlegendentry{{{_tex(item.name)}}}")
    lines += ["\\end{axis}", "\\end{tikzpicture}"]
    return REVIEW_NOTE + "\n" + "\n".join(lines)


# --- DrawingML charts (docx) -----------------------------------------------------------------------------------------------

_OOXML_KINDS = {"barChart": BAR, "bar3DChart": BAR, "lineChart": LINE, "line3DChart": LINE, "scatterChart": SCATTER, "pieChart": PIE, "pie3DChart": PIE}


def _points(cache) -> list[tuple[int, str]]:
    """`(index, text)` of the `c:pt` of a `c:strCache` or `c:numCache`, in the order of the index."""
    if cache is None:
        return []
    points = []
    for point in cache.findall(f"{C}pt"):
        value = point.find(f"{C}v")
        points.append((int(point.get("idx", "0")), (value.text or "") if value is not None else ""))
    return sorted(points)


def _cache(element):
    """The cache below `c:cat`, `c:val`, `c:xVal`, `c:yVal` or `c:tx` (a reference with a cache, or the literal data)."""
    if element is None:
        return None
    for path in (f"{C}strRef/{C}strCache", f"{C}numRef/{C}numCache", f"{C}strLit", f"{C}numLit", f"{C}multiLvlStrRef/{C}multiLvlStrCache"):
        found = element.find(path)
        if found is not None:
            return found
    return None


def _drawingml_title(element) -> str:
    """The text of a `c:title` (a chart or an axis), empty if there is none."""
    if element is None:
        return ""
    return " ".join("".join(t.text or "" for t in paragraph.iter(f"{A}t")) for paragraph in element.iter(f"{A}p")).strip()


def parse_drawingml(xml: bytes) -> Chart:
    """The chart of a chart part of a docx; `ChartError` if it is of a kind that is not supported."""
    if len(xml) > MAX_PART_BYTES:
        raise ChartError("the chart part is too large")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as error:
        raise ChartError(f"the chart part is not valid XML: {error}") from None
    chart = root.find(f"{C}chart")
    plot = chart.find(f"{C}plotArea") if chart is not None else None
    if plot is None:
        raise ChartError("no plot area")
    groups = [g for g in plot if g.tag.startswith(C) and g.tag[len(C):].endswith(("Chart", "3DChart"))]
    if len(groups) != 1:
        raise ChartError("a combined chart" if groups else "no chart in the plot area")
    group = groups[0]
    name = group.tag[len(C):]
    if name not in _OOXML_KINDS:
        raise ChartError(f"a {name} is not supported")
    kind = _OOXML_KINDS[name]
    series, categories = [], []
    for position, ser in enumerate(group.findall(f"{C}ser"), start=1):
        label = " ".join(text for _, text in _points(_cache(ser.find(f"{C}tx")))) or f"series {position}"
        if not categories:
            categories = [text for _, text in _points(_cache(ser.find(f"{C}cat")))]
        y_element = ser.find(f"{C}yVal") if ser.find(f"{C}yVal") is not None else ser.find(f"{C}val")
        y_points, x_points = _points(_cache(y_element)), _points(_cache(ser.find(f"{C}xVal")))
        size = max([i for i, _ in y_points] + [i for i, _ in x_points] + [-1]) + 1
        values: list[float | None] = [None] * size
        for i, text in y_points:
            values[i] = _number(text)
        xs: list[float | None] = [None] * size
        for i, text in x_points:
            xs[i] = _number(text)
        series.append(Series(label, values, xs))
    deleted = chart.find(f"{C}autoTitleDeleted")
    title = "" if deleted is not None and deleted.get("val") in ("1", "true") else _drawingml_title(chart.find(f"{C}title"))
    category_axis, value_axes = plot.find(f"{C}catAx"), plot.findall(f"{C}valAx")
    if kind == SCATTER:
        x_title = _drawingml_title(value_axes[0].find(f"{C}title")) if value_axes else ""
        y_title = _drawingml_title(value_axes[1].find(f"{C}title")) if len(value_axes) > 1 else ""
    else:
        x_title = _drawingml_title(category_axis.find(f"{C}title")) if category_axis is not None else ""
        y_title = _drawingml_title(value_axes[0].find(f"{C}title")) if value_axes else ""
    bar_dir, grouping = group.find(f"{C}barDir"), group.find(f"{C}grouping")
    return Chart(
        kind, series, categories, title, x_title, y_title,
        horizontal=kind == BAR and bar_dir is not None and bar_dir.get("val") == "bar",
        stacked=grouping is not None and grouping.get("val") in ("stacked", "percentStacked"),
    )  # fmt: skip


def chart_to_pgfplots(xml: bytes) -> str:
    """The pgfplots (or `\\lspPie`) code of the chart part `xml` of a docx."""
    return render(parse_drawingml(xml))


# --- OpenDocument charts (odt) ----------------------------------------------------------------------------------------------

_ODF_KINDS = {"bar": BAR, "line": LINE, "scatter": SCATTER, "circle": PIE}


def _odf_title(element) -> str:
    found = element.find(f"{CH}title") if element is not None else None
    return " ".join("".join(p.itertext()).strip() for p in found.findall(f"{TEXT}p")).strip() if found is not None else ""


def _odf_rows(chart) -> list[list[tuple[str, float | None]]]:
    """The rows of the local table of the chart as `(text, number)` cells; the first row is the header (collapsed and empty when the chart has no header)."""
    table = next(chart.iter(f"{TABLE}table"), None)
    if table is None:
        return []
    rows = []
    for row in table.iter(f"{TABLE}table-row"):
        cells: list[tuple[str, float | None]] = []
        for cell in row.findall(f"{TABLE}table-cell"):
            text = " ".join("".join(p.itertext()) for p in cell.findall(f"{TEXT}p")).strip()
            entry = (text, _number(cell.get(f"{OFFICE}value")))  # a label in a "float" cell has a text for a value: no number
            repeat = int(cell.get(f"{TABLE}number-columns-repeated", "1"))
            cells += [entry] * (repeat if repeat < 50 else 1)
        rows.append(cells)
    return rows


def parse_odf(xml: bytes) -> Chart:
    """The chart of the `content.xml` of an object of an odt; `ChartError` if it is of a kind that is not supported."""
    if len(xml) > MAX_PART_BYTES:
        raise ChartError("the chart part is too large")
    try:
        root = ET.fromstring(_BARE_AMPERSAND.sub(b"&amp;", xml))
    except ET.ParseError as error:
        raise ChartError(f"the chart part is not valid XML: {error}") from None
    chart = next(root.iter(f"{CH}chart"), None)
    if chart is None:
        raise ChartError("no chart")
    name = (chart.get(f"{CH}class") or "").split(":")[-1]
    if name not in _ODF_KINDS:
        raise ChartError(f"a {name or 'chart of unknown type'} is not supported")
    kind = _ODF_KINDS[name]
    rows = _odf_rows(chart)
    if len(rows) < 2:
        raise ChartError("no data table in the chart")
    header, body = rows[0], rows[1:]
    columns = max(len(r) for r in rows)
    series = []
    for i in range(1, columns):
        label = header[i][0] if i < len(header) and header[i][0] else f"series {i}"
        x = [r[0][1] if r else None for r in body] if kind == SCATTER else []
        series.append(Series(label, [r[i][1] if i < len(r) else None for r in body], x))
    axes = {axis.get(f"{CH}dimension"): _odf_title(axis) for axis in chart.iter(f"{CH}axis")}
    vertical = any(element.get(f"{CH}vertical") == "true" for element in root.iter())
    stacked = any(element.get(f"{CH}stacked") == "true" for element in root.iter())
    horizontal = kind == BAR and vertical  # the category axis of ODF is the y axis of a horizontal bar chart
    x_title, y_title = axes.get("x", ""), axes.get("y", "")
    if horizontal:
        x_title, y_title = y_title, x_title
    return Chart(kind, series, [r[0][0] if r else "" for r in body], _odf_title(chart), x_title, y_title, horizontal, stacked)


def odf_charts(odt: Path) -> list[bytes]:
    """The `content.xml` of the chart objects of an odt, in the order of their frames in the text (formulas and other objects are left out)."""
    with zipfile.ZipFile(odt) as archive:
        names = set(archive.namelist())
        if "content.xml" not in names or archive.getinfo("content.xml").file_size > 256 * 1024 * 1024:
            return []
        root = ET.fromstring(_BARE_AMPERSAND.sub(b"&amp;", archive.read("content.xml")))
        found = []
        for element in root.iter(f"{DRAW}object"):
            href = (element.get(f"{XLINK}href") or "").removeprefix("./").strip("/")
            part = f"{href}/content.xml"
            if href.startswith("Object") and part in names and archive.getinfo(part).file_size <= MAX_PART_BYTES:
                data = archive.read(part)
                if b"chart:chart" in data:
                    found.append(data)
        return found


# --- the docx for pandoc ----------------------------------------------------------------------------------------------------


_DRAWING_TAG = re.compile(r"<w:drawing\b[^>]*?(?<!/)>|</w:drawing>")


def _chart_drawings(document: str, targets: dict[str, str], names: set[str]) -> list[tuple[int, int, str]]:
    """`(start, end, part)` of the drawings of charts in the text of `document.xml`, in document order. Drawings nest (a text box is a drawing and can hold a drawing), so
    the tags are matched with a stack and the drawing that holds the chart itself is taken, not one around it."""
    stack, spans = [], []
    for match in _DRAWING_TAG.finditer(document):
        if match.group(0).startswith("</"):
            if stack:
                spans.append((stack.pop(), match.end()))
        else:
            stack.append(match.start())
    candidates = []
    for start, end in sorted(spans):
        found = _CHART_ID.search(document, start, end)
        if found and targets.get(found.group(1)) in names:
            candidates.append((start, end, targets[found.group(1)]))
    return [c for c in candidates if not any(o is not c and c[0] <= o[0] and o[1] <= c[1] for o in candidates)]


def extract(docx: Path, directory: Path, odt: Path | None = None) -> tuple[Path, int, list[str]]:
    """See `_extract`. A docx that is not a zip is returned as it is: pandoc says what is wrong with it."""
    try:
        return _extract(docx, directory, odt)
    except zipfile.BadZipFile:
        return docx, 0, []


def _extract(docx: Path, directory: Path, odt: Path | None = None) -> tuple[Path, int, list[str]]:
    """`(docx, number of charts, problems)`: the docx for pandoc, the charts of which are replaced by markers, and the code files `directory/chart-<n>.tex`.

    A docx without charts is returned as it is (`number` 0). A chart that cannot be converted keeps its drawing (pandoc then drops it) and is named in `problems`.
    `odt`: the odt the docx was made of; its charts have the data that LibreOffice leaves out of the docx (see the top of this file)."""
    with zipfile.ZipFile(docx) as archive:
        names = archive.namelist()
        if not any(name.startswith("word/charts/chart") for name in names) or "word/document.xml" not in names:
            return docx, 0, []
        if archive.getinfo("word/document.xml").file_size > 256 * 1024 * 1024:
            return docx, 0, ["the document part is too large to look for charts"]
        document = archive.read("word/document.xml").decode("utf-8")
        relationships = archive.read("word/_rels/document.xml.rels").decode("utf-8") if "word/_rels/document.xml.rels" in names else ""
        targets = {}
        for relationship in _RELATIONSHIP.findall(relationships):
            ident, target = re.search(r'\bId="([^"]+)"', relationship), re.search(r'\bTarget="([^"]+)"', relationship)
            if ident and target:
                targets[ident.group(1)] = "word/" + target.group(1).lstrip("/").removeprefix("word/")
        chart_drawings = _chart_drawings(document, targets, set(names))
        from_odt: list[bytes] = []
        if odt is not None:
            try:
                from_odt = odf_charts(odt)
            except (ET.ParseError, zipfile.BadZipFile, KeyError):
                from_odt = []
        pair = len(from_odt) == len(chart_drawings)  # the charts of the odt belong to the drawings of the docx, in the order of the document
        count, problems = 0, []
        pieces, position = [], 0
        for index, (start, end, part) in enumerate(chart_drawings):
            try:
                code = render(parse_odf(from_odt[index])) if pair and from_odt else chart_to_pgfplots(archive.read(part))
            except ChartError as error:
                problems.append(f"a chart ({part}) was not converted: {error}")
                continue
            count += 1
            directory.mkdir(parents=True, exist_ok=True)
            (directory / f"chart-{count}.tex").write_text(code + "\n", encoding="utf-8")
            pieces += [document[position:start], f"<w:t>{MARKER}{count}{MARKER_END}</w:t>"]  # the drawing is inside a run (`w:r`): a text in its place
            position = end
        replaced = "".join(pieces) + document[position:]
        if not count:
            return docx, 0, problems
        target = directory / "with-markers.docx"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
            for info in archive.infolist():
                data = replaced.encode("utf-8") if info.filename == "word/document.xml" else archive.read(info.filename)
                out.writestr(info.filename, data)
    return target, count, problems
