"""Prototype: an ODF chart (`Object N/content.xml` of an odt) as pgfplots code. Bar, line and scatter charts: 100 of the 100 charts in the corpus (21 files).

    python chart2pgfplots.py FILE.odt [Object\\ 6]      # prints the TikZ/pgfplots code of the chart(s)

The data are in the chart's own table (`table:table`, the "local table"), the chart type in `chart:class`, titles and axis titles as `chart:title`. The replacement picture that
LibreOffice stores (`ObjectReplacements/Object N`) is a VCL metafile ("VCLMTF"): neither pandoc nor LaTeX can use it, so the data are the only way (and the better one: the figure
becomes vector graphics in the book's fonts). Not compiled here (no TeX Live in the container).
The code only refers to the default style `langsci plot` (`DEFAULT_STYLE`) and, for pie charts, to the macro `\\lspPie{30/A, 70/B}`; both are defined in a separate document (the press's plot style), not here. A document that has a chart loads that style.
"""
import re, sys, zipfile
from lxml import etree

DEFAULT_STYLE = "langsci plot"      # defined elsewhere (the press's plot style)

NS = {"chart": "urn:oasis:names:tc:opendocument:xmlns:chart:1.0", "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0", "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
      "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}
Q = lambda p, n: "{%s}%s" % (NS[p], n)


def tex(s: str) -> str:
    return re.sub(r"([#$%&_{}])", r"\\\1", s).replace("~", r"\textasciitilde{}")


def cell_text(cell) -> str:
    return " ".join(cell.itertext()).strip()


def table_of(chart) -> list[list[tuple[str, float | None]]]:
    rows = []
    for row in chart.xpath(".//table:table[1]//table:table-row", namespaces=NS):
        cells = []
        for cell in row.xpath("table:table-cell", namespaces=NS):
            value = cell.get(Q("office", "value"))
            try:
                number = float(value) if value is not None else None
            except ValueError:              # a label in a value cell
                number = None
            cells.append((cell_text(cell), number))
            repeat = int(cell.get(Q("table", "number-columns-repeated"), "1"))
            cells += [cells[-1]] * (repeat - 1) if repeat < 50 else []
        rows.append(cells)
    return rows


def title_of(element) -> str:
    t = element.xpath("chart:title/text:p", namespaces=NS)
    return " ".join(cell_text(p) for p in t)


def chart_to_pgfplots(chart) -> str:
    kind = chart.get(Q("chart", "class")).split(":")[-1]
    rows = table_of(chart)
    if not rows:
        raise ValueError("no data table in the chart")
    if kind == "circle":
        slices = [f"{r[1][1]:g}/{tex(r[0][0]).replace(',', '{,}')}" for r in rows[1:] if len(r) > 1 and r[1][1] is not None]
        if not slices:
            raise ValueError("a pie chart without numbers")
        return "\\lspPie{" + ", ".join(slices) + "}"
    header, body = rows[0], rows[1:]
    ncols = max(len(r) for r in rows)
    series_names = [header[i][0] if i < len(header) else f"series {i}" for i in range(1, ncols)]
    categories = [r[0][0] for r in body]
    horizontal = kind == "bar" and bool(chart.xpath("//*[@chart:vertical='true']", namespaces=NS))
    options = [DEFAULT_STYLE, "ybar" if kind == "bar" else ""] + (["legend pos=outer north east"] if len(series_names) > 1 else [])
    title = title_of(chart)
    if title:
        options.append(f"title={{{tex(title)}}}")
    for axis in chart.xpath(".//chart:axis", namespaces=NS):
        label = title_of(axis)
        if label:
            options.append(f"{axis.get(Q('chart', 'dimension'))}label={{{tex(label)}}}")
    numeric_x = all(r[0][1] is not None for r in body)
    if horizontal:                  # the category axis of ODF is the y axis of a horizontal bar chart
        options[1] = "xbar"
        options = [re.sub(r"^([xy])label=", lambda m: ("y" if m.group(1) == "x" else "x") + "label=", o) for o in options]
    if not numeric_x or kind == "bar":
        axis_name = "y" if horizontal else "x"
        options += [f"symbolic {axis_name} coords={{" + ",".join(tex(c).replace(",", "{,}") for c in categories) + "}", f"{axis_name}tick=data"]
        if not horizontal and max(map(len, categories), default=0) > 6:
            options.append("x tick label style={rotate=45,anchor=east}")
    lines = ["\\begin{tikzpicture}", "\\begin{axis}[" + ",\n  ".join(o for o in options if o) + "]"]
    for i, name in enumerate(series_names, start=1):
        points = []
        for r in body:
            if i >= len(r) or r[i][1] is None or r[i][1] != r[i][1]:      # empty cell or nan
                continue
            x = r[0][1] if (numeric_x and kind != "bar") else tex(r[0][0]).replace(",", "{,}")
            value = f"{r[i][1]:g}"
            x = f"{x:g}" if isinstance(x, float) else x
            points.append(f"({value},{x})" if horizontal else f"({x},{value})")
        if not points:
            continue
        style = "only marks" if kind == "scatter" else ""
        lines.append(f"\\addplot+[{style}] coordinates {{{' '.join(points)}}};")
        if len(series_names) > 1:
            lines.append(f"\\addlegendentry{{{tex(name)}}}")
    if not any(line.startswith("\\addplot") for line in lines):
        raise ValueError("no data in the chart")
    lines += ["\\end{axis}", "\\end{tikzpicture}"]
    return "\n".join(lines)


def charts(odt: str):
    with zipfile.ZipFile(odt) as z:
        for name in z.namelist():
            if name.startswith("Object ") and name.endswith("/content.xml"):
                root = etree.fromstring(z.read(name), parser=etree.XMLParser(recover=True, huge_tree=True, resolve_entities=False))
                found = root.xpath("//chart:chart", namespaces=NS)
                if found:
                    yield name.split("/")[0], found[0]


if __name__ == "__main__":
    for name, chart in charts(sys.argv[1]):
        if len(sys.argv) > 2 and name != sys.argv[2]:
            continue
        print(f"% {name}")
        try:
            print(chart_to_pgfplots(chart))
        except Exception as error:  # noqa: BLE001
            print(f"%% could not convert {name}: {error}")
