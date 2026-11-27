"""Charts of a docx as pgfplots code (`langsci.conversion.charts`): the data are in the chart part itself, nothing needs pandoc or LibreOffice."""

import zipfile
from pathlib import Path

import pytest

from langsci.conversion.charts import PACKAGES, REVIEW_NOTE, ChartError, chart_to_pgfplots, extract

HEAD = (
    '<?xml version="1.0"?><c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
)


def text_ref(*values):
    return "<c:strRef><c:strCache>" + "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(values)) + "</c:strCache></c:strRef>"


def num_ref(*values):
    return "<c:numRef><c:numCache>" + "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(values) if v is not None) + "</c:numCache></c:numRef>"


def rich(text):
    return f"<c:title><c:tx><c:rich><a:p><a:r><a:t>{text}</a:t></a:r></a:p></c:rich></c:tx></c:title>"


def series(name, categories, values):
    return f"<c:ser><c:tx>{text_ref(name)}</c:tx><c:cat>{text_ref(*categories)}</c:cat><c:val>{num_ref(*values)}</c:val></c:ser>"


def chart(group, axes="", title=""):
    return (HEAD + f"<c:chart>{title}<c:plotArea>{group}{axes}</c:plotArea></c:chart></c:chartSpace>").encode()


def test_a_bar_chart_has_its_data_titles_and_symbolic_coordinates():
    xml = chart(
        '<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/>' + series("2020", ["North", "South, east"], [12.5, 7]) + series("2021", ["North", "South, east"], [14, 9]) + "</c:barChart>",
        "<c:catAx>" + rich("Region") + "</c:catAx><c:valAx>" + rich("Speakers (%)") + "</c:valAx>",
        rich("Speakers per region"),
    )
    code = chart_to_pgfplots(xml)
    assert code.startswith(REVIEW_NOTE + "\n\\begin{tikzpicture}") and code.endswith("\\end{tikzpicture}")
    assert "langsci plot" in code and "ybar" in code and "title={Speakers per region}" in code
    assert "xlabel={Region}" in code and "ylabel={Speakers (\\%)}" in code
    assert "symbolic x coords={North,South{,} east}" in code  # the comma of a category would split the list
    assert "\\addplot+[] coordinates {(North,12.5) (South{,} east,7)};" in code and "\\addlegendentry{2021}" in code


def test_a_horizontal_stacked_bar_chart_swaps_the_axes():
    xml = chart('<c:barChart><c:barDir val="bar"/><c:grouping val="stacked"/>' + series("a", ["x", "y"], [1, 2]) + "</c:barChart>", "<c:catAx>" + rich("Kind") + "</c:catAx><c:valAx/>")
    code = chart_to_pgfplots(xml)
    assert "xbar stacked" in code and "ylabel={Kind}" in code and "symbolic y coords={x,y}" in code and "(1,x)" in code


def test_a_line_chart_with_a_missing_value_leaves_the_point_out():
    code = chart_to_pgfplots(chart("<c:lineChart>" + series("s", ["a", "b", "c"], [1, None, 3]) + "</c:lineChart>"))
    assert "ybar" not in code and "(a,1) (c,3)" in code and "(b," not in code


def test_a_scatter_chart_uses_numeric_x_values():
    group = (
        "<c:scatterChart><c:ser><c:tx>" + text_ref("s") + "</c:tx><c:xVal>" + num_ref(1, 2.5) + "</c:xVal><c:yVal>" + num_ref(10, 20) + "</c:yVal></c:ser></c:scatterChart>"
    )
    code = chart_to_pgfplots(chart(group, "<c:valAx>" + rich("Age") + "</c:valAx><c:valAx>" + rich("Count") + "</c:valAx>"))
    assert "only marks" in code and "(1,10) (2.5,20)" in code and "xlabel={Age}" in code and "ylabel={Count}" in code and "symbolic" not in code


def test_a_pie_chart_becomes_the_pie_macro():
    code = chart_to_pgfplots(chart("<c:pieChart>" + series("s", ["Yes", "No"], [30, 70]) + "</c:pieChart>"))
    assert code == REVIEW_NOTE + "\n\\lspPie{30/Yes, 70/No}"


@pytest.mark.parametrize("group", ["<c:areaChart>" + series("s", ["a"], [1]) + "</c:areaChart>", "<c:radarChart>" + series("s", ["a"], [1]) + "</c:radarChart>"])
def test_other_chart_types_are_refused(group):
    with pytest.raises(ChartError, match="not supported"):
        chart_to_pgfplots(chart(group))


def test_a_combined_chart_and_a_chart_without_data_are_refused():
    with pytest.raises(ChartError, match="combined"):
        chart_to_pgfplots(chart("<c:barChart>" + series("a", ["x"], [1]) + "</c:barChart><c:lineChart>" + series("b", ["x"], [2]) + "</c:lineChart>"))
    with pytest.raises(ChartError, match="no data"):
        chart_to_pgfplots(chart("<c:barChart>" + series("a", ["x"], [None]) + "</c:barChart>"))
    with pytest.raises(ChartError, match="not valid XML"):
        chart_to_pgfplots(b"<c:chartSpace")


def test_special_characters_of_titles_and_names_are_escaped():
    code = chart_to_pgfplots(chart("<c:barChart>" + series("a_b", ["x&amp;y"], [1]) + "</c:barChart>", title=rich("50% of #1 {x}")))
    assert "title={50\\% of \\#1 \\{x\\}}" in code and "x\\&y" in code and "a\\_b" not in code.split("\\addlegendentry")[0]


# --- the docx: charts are replaced by markers ------------------------------------------------------------------------------


def make_docx(path: Path, charts: dict[str, bytes], body: str) -> Path:
    relationships = "".join(f'<Relationship Id="rId{i}" Type="x" Target="charts/{name}"/>' for i, name in enumerate(charts, start=1))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", f'<w:document xmlns:w="w" xmlns:c="c" xmlns:r="r"><w:body>{body}</w:body></w:document>')
        archive.writestr("word/_rels/document.xml.rels", f"<Relationships>{relationships}</Relationships>")
        for name, data in charts.items():
            archive.writestr(f"word/charts/{name}", data)
    return path


def drawing(number):
    return f'<w:p><w:r><w:drawing><wp:inline><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="rId{number}"/></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'


def test_extract_replaces_the_chart_drawings_by_markers_and_writes_the_code(tmp_path):
    good = chart("<c:barChart>" + series("a", ["x", "y"], [1, 2]) + "</c:barChart>")
    unsupported = chart("<c:areaChart>" + series("a", ["x"], [1]) + "</c:areaChart>")
    docx = make_docx(tmp_path / "in.docx", {"chart1.xml": good, "chart2.xml": unsupported, "chart3.xml": good}, "<w:p><w:r><w:t>Text</w:t></w:r></w:p>" + drawing(1) + drawing(2) + drawing(3))
    result, count, problems = extract(docx, tmp_path / "out")
    assert count == 2 and result == tmp_path / "out" / "with-markers.docx"
    text = zipfile.ZipFile(result).read("word/document.xml").decode()
    assert "<w:t>LSPCHART1ENDLSP</w:t>" in text and "<w:t>LSPCHART2ENDLSP</w:t>" in text and text.count("<w:drawing>") == 1  # the unsupported one stays
    assert (tmp_path / "out" / "chart-1.tex").read_text().startswith(REVIEW_NOTE + "\n\\begin{tikzpicture}") and (tmp_path / "out" / "chart-2.tex").is_file()
    assert len(problems) == 1 and "chart2.xml" in problems[0] and "not supported" in problems[0]
    assert "word/charts/chart1.xml" in zipfile.ZipFile(result).namelist()  # the rest of the file is as it was


def test_a_docx_without_charts_is_not_touched(tmp_path):
    docx = make_docx(tmp_path / "in.docx", {}, "<w:p><w:r><w:t>Text</w:t></w:r></w:p>")
    assert extract(docx, tmp_path / "out") == (docx, 0, [])
    assert not (tmp_path / "out").exists()


def test_a_chart_inside_a_text_box_is_replaced_without_breaking_the_xml(tmp_path):
    # a text box is a drawing and can hold a drawing: the first </w:drawing> is the end of the chart's drawing, not of the text box (this made pandoc fail on a real dissertation)
    import xml.dom.minidom

    good = chart("<c:barChart>" + series("a", ["x", "y"], [1, 2]) + "</c:barChart>")
    inner = drawing(1)[len("<w:p><w:r>"): -len("</w:r></w:p>")]
    box = f'<w:p><w:r><w:drawing><wp:anchor><a:graphic><a:graphicData uri="wps"><wps:wsp><wps:txbx><w:txbxContent><w:p><w:r>{inner}</w:r></w:p></w:txbxContent></wps:txbx></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing></w:r></w:p>'
    docx = make_docx(tmp_path / "in.docx", {"chart1.xml": good}, "<w:p><w:r><w:t>Text</w:t></w:r></w:p>" + box)
    result, count, problems = extract(docx, tmp_path / "out")
    text = zipfile.ZipFile(result).read("word/document.xml").decode()
    assert count == 1 and problems == [] and "LSPCHART1ENDLSP" in text
    assert "<wps:txbx>" in text and text.count("<w:drawing>") == 1  # the text box stays, the chart is replaced
    xml.dom.minidom.parseString(text.replace("<w:document ", '<w:document xmlns:wp="wp" xmlns:a="a" xmlns:wps="wps" ', 1))  # still well-formed


def test_every_chart_carries_a_comment_that_a_person_has_to_check_it():
    bar = chart_to_pgfplots(chart("<c:barChart>" + series("a", ["x"], [1]) + "</c:barChart>"))
    pie = chart_to_pgfplots(chart("<c:pieChart>" + series("a", ["x"], [1]) + "</c:pieChart>"))
    for code in (bar, pie):
        first = code.splitlines()[0]
        assert first.startswith("%% NOTE:") and "faulty" in first and "check it against the original" in first
        assert "\n" not in REVIEW_NOTE  # one comment line: a pie chart is also put into a line of text


def test_the_packages_a_document_with_charts_needs():
    assert PACKAGES == "\\usepackage{langsci-plot}\n"
