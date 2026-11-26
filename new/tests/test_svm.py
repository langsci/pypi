"""StarView metafiles (`langsci.conversion.svm`): the parser and the TikZ code, on metafiles built here and on one chart saved by LibreOffice (`data/svm/line-chart.svm`)."""

import struct
import zipfile
from pathlib import Path

import pytest

from langsci.conversion import charts, svm, svmplot

CHART = Path(__file__).parent / "data" / "svm" / "line-chart.svm"


def action(kind: int, body: bytes = b"") -> bytes:
    return struct.pack("<HHI", kind, 1, len(body)) + body


def color(red: int, green: int, blue: int, is_set: bool | None = None) -> bytes:
    return bytes([blue, green, red, 0]) + (b"" if is_set is None else bytes([is_set]))


def polygon(*points: tuple[int, int]) -> bytes:
    return struct.pack("<H", len(points)) + b"".join(struct.pack("<ii", *p) for p in points)


def line_info(width: int, style: int = 1) -> bytes:
    body = struct.pack("<Hi", style, width)
    return struct.pack("<HI", 1, len(body)) + body


def font(name: str, height: int, orientation: int = 0, weight: int = 5) -> bytes:
    body = struct.pack("<H", len(name)) + name.encode() + struct.pack("<H", 0) + struct.pack("<ii", 0, height) + struct.pack("<HHHHHHHHHh", 0, 0, 2, weight, 0, 0, 0, 0, 0, orientation) + bytes(8)
    return struct.pack("<HI", 5, len(body)) + body


def text_array(x: int, y: int, text: str, advances: list[int], wide_string: bool = True) -> bytes:
    first = struct.pack("<I", len(text)) + text.encode("utf-16-le") if wide_string else struct.pack("<H", len(text)) + text.encode("cp1252")
    return struct.pack("<ii", x, y) + first + struct.pack("<HHI", 0, len(text), len(advances)) + struct.pack(f"<{len(advances)}i", *advances)


def metafile(*actions: bytes, width: int = 10000, height: int = 5000) -> bytes:
    map_mode = struct.pack("<HiiiiiiB", 0, 0, 0, 1, 1, 1, 1, 0)
    compat_map = struct.pack("<HI", 1, len(map_mode)) + map_mode
    inner = struct.pack("<I", 0) + compat_map + struct.pack("<iiI", width, height, len(actions))
    return b"VCLMTF" + struct.pack("<HI", 1, len(inner)) + inner + b"".join(actions)


def test_a_line_is_drawn_with_its_colour_and_width_and_y_points_up():
    data = metafile(action(svm.LINECOLOR, color(255, 0, 0, True)), action(svm.POLYLINE, polygon((0, 0), (4000, 1000)) + line_info(79)))
    code = svm.to_tikz(data).code
    assert r"\definecolor{svmFF0000}{HTML}{FF0000}" in code
    assert "draw=svmFF0000" in code and "line width=0.79mm" in code
    assert "(0,5000) -- (4000,4000)" in code  # the metafile counts from the top, TikZ from the bottom
    assert r"\useasboundingbox (0,0) rectangle (10000,5000)" in code


def test_a_filled_polygon_without_a_line_is_only_filled():
    data = metafile(action(svm.FILLCOLOR, color(0, 0, 255, True)), action(svm.LINECOLOR, color(0, 0, 0, False)), action(svm.POLYGON, polygon((0, 0), (100, 0), (100, 100))))
    code = svm.to_tikz(data).code
    assert r"\fill[fill=svm0000FF]" in code and "draw=" not in code and "-- cycle" in code


def test_the_state_is_restored_by_pop():
    data = metafile(
        action(svm.LINECOLOR, color(255, 0, 0, True)),
        action(svm.PUSH, b"\xff\xff"),
        action(svm.LINECOLOR, color(0, 255, 0, True)),
        action(svm.POP),
        action(svm.POLYLINE, polygon((0, 0), (1, 1)) + line_info(10)),
    )
    code = svm.to_tikz(data).code
    assert "draw=svmFF0000" in code and "00FF00" not in code


def test_a_text_is_centred_on_its_middle_so_that_another_font_does_not_move_it():
    data = metafile(action(svm.FONT, font("Calibri", 360)), action(svm.TEXTCOLOR, color(0, 0, 0)), action(svm.TEXTARRAY, text_array(1000, 2000, "Title", [100, 200, 300, 400, 600])))
    code = svm.to_tikz(data).code
    assert r"{Title}" in code and "anchor=base]" in code
    assert "(1300,3000)" in code  # the middle of the advance (600 / 2) from the start; baseline at y = 2000 from the top
    assert r"\fontsize{10.24}{12.29}" in code  # 3.6 mm = 10.24 pt
    assert r"\sffamily" in code


def test_a_rotated_text_moves_its_middle_along_the_rotated_baseline():
    data = metafile(action(svm.FONT, font("Arial", 300, orientation=900)), action(svm.TEXTARRAY, text_array(500, 4000, "ab", [100, 200])))
    code = svm.to_tikz(data).code
    assert "rotate=90" in code and "(500,1100)" in code  # 90 degrees: the middle (100) lies above the start


def test_a_run_of_spaces_separates_pieces_that_are_placed_on_their_own():
    # the labels of a tree drawn in a text box: spaces move the words
    data = metafile(action(svm.FONT, font("Times", 300)), action(svm.TEXTARRAY, text_array(0, 1000, "A    B", [100, 200, 300, 400, 500, 600])))
    code = svm.to_tikz(data).code
    assert code.count(r"\node") == 2 and "{A}" in code and "{B}" in code
    assert "(50,4000)" in code and "(550,4000)" in code


@pytest.mark.parametrize("wide", [True, False])
def test_both_forms_of_the_string_of_a_text_action_are_read(wide):
    data = metafile(action(svm.FONT, font("Calibri", 300)), action(svm.TEXTARRAY, text_array(0, 1000, "Größe", [10, 20, 30, 40, 50], wide_string=wide)))
    assert "{Größe}" in svm.to_tikz(data).code


def test_special_characters_of_a_text_are_escaped():
    data = metafile(action(svm.FONT, font("Calibri", 300)), action(svm.TEXTARRAY, text_array(0, 1000, "50% & x_1", [1] * 9)))
    assert r"{50\% \& x\_1}" in svm.to_tikz(data).code


def test_what_cannot_be_drawn_is_named_and_the_rest_is_still_drawn():
    data = metafile(action(svm.BMPSCALE, b"\0" * 8), action(svm.POLYLINE, polygon((0, 0), (1, 1)) + line_info(10)))
    conversion = svm.to_tikz(data)
    assert conversion.unsupported == {"bitmap": 1}
    assert "% not converted: bitmap (1)" in conversion.code and r"\draw" in conversion.code


def test_an_action_of_a_kind_we_do_not_know_is_skipped_by_its_length():
    data = metafile(action(999, b"\1\2\3"), action(svm.POLYLINE, polygon((0, 0), (1, 1)) + line_info(10)))
    assert r"\draw" in svm.to_tikz(data).code


def test_the_picture_is_never_wider_than_the_line():
    code = svm.to_tikz(metafile(width=16000, height=100)).code
    assert code.startswith(r"\resizebox{\ifdim\linewidth<160mm\linewidth\else 160mm\fi}{!}{%")
    assert svm.to_tikz(metafile(width=16000, height=100), width_mm=50).code.startswith(r"\resizebox{\ifdim\linewidth<50mm\linewidth\else 50mm\fi}")


@pytest.mark.parametrize("data", [b"", b"not a metafile", b"VCLMTF\x01\x00"])
def test_data_that_is_not_a_metafile_is_refused(data):
    with pytest.raises(svm.SvmError):
        svm.to_tikz(data)


def test_a_truncated_metafile_gives_what_was_read():
    data = metafile(action(svm.POLYLINE, polygon((0, 0), (1, 1)) + line_info(10)), action(svm.POLYLINE, polygon((2, 2), (3, 3)) + line_info(10)))
    assert svm.to_tikz(data[:-10]).code.count(r"\draw") == 1


def test_a_chart_saved_by_libreoffice_is_drawn_completely():
    conversion = svm.to_tikz(CHART.read_bytes())
    assert not conversion.unsupported
    assert (conversion.width_mm, conversion.height_mm) == (160, 90)
    code = conversion.code
    assert code.count("{") == code.count("}")
    assert r"{Classics}" in code and r"{2024-5}" in code and r"{6000}" in code
    assert "line width=0.79mm" in code and "line cap=round" in code  # the blue line of the series
    assert code.count("(2108,2633) -- (4196,3097)") == 1


# --- the odt -----------------------------------------------------------------------------------------------------------------


CONTENT = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" xmlns:xlink="http://www.w3.org/1999/xlink">'
    "<office:body><office:text>{body}</office:text></office:body></office:document-content>"
)


def frame(href: str, object_href: str | None = None, width: str = "10cm") -> str:
    inner = f'<draw:object xlink:href="./{object_href}"/>' if object_href else ""
    return f'<draw:frame svg:width="{width}" svg:height="5cm">{inner}<draw:image xlink:href="{href}"/></draw:frame>'


def make_odt(path: Path, body: str, parts: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        archive.writestr("content.xml", CONTENT.replace("{body}", body))
        for name, data in parts.items():
            archive.writestr(name, data)
    return path


GOOD = metafile(action(svm.POLYLINE, polygon((0, 0), (1, 1)) + line_info(10)))


def test_a_frame_with_a_metafile_is_replaced_by_a_marker_and_the_code_is_written(tmp_path):
    odt = make_odt(tmp_path / "in.odt", "<text:p>before " + frame("Pictures/a.svm") + " after</text:p>", {"Pictures/a.svm": GOOD})
    result, count, plots, problems = svm.extract(odt, tmp_path / "out")
    assert (count, plots, problems) == (1, 0, []) and result == tmp_path / "out" / "in.odt"
    content = zipfile.ZipFile(result).read("content.xml").decode()
    assert "LSPCHART1001ENDLSP" in content and "draw:frame" not in content and "after" in content
    code = (tmp_path / "out" / "chart-1001.tex").read_text()
    assert code.startswith(svm.NOTE + "\n") and r"\resizebox{\ifdim\linewidth<100mm" in code  # shown as wide as the frame
    assert "Pictures/a.svm" in zipfile.ZipFile(result).namelist()


def test_a_group_that_holds_only_the_frame_goes_with_it_and_other_pictures_stay(tmp_path):
    body = (
        '<text:p><draw:g draw:name="Shape1">' + frame("Pictures/a.svm") + "</draw:g></text:p>"
        "<text:p>" + frame("Pictures/b.png") + "</text:p>"
    )
    odt = make_odt(tmp_path / "in.odt", body, {"Pictures/a.svm": GOOD, "Pictures/b.png": b"\x89PNG"})
    result, count, _, _ = svm.extract(odt, tmp_path / "out")
    content = zipfile.ZipFile(result).read("content.xml").decode()
    assert count == 1 and "draw:g" not in content and content.count("draw:frame") == 2 and "Pictures/b.png" in content  # the png frame is still there


def test_charts_and_formulas_are_left_to_their_own_routes(tmp_path):
    body = "<text:p>" + frame("ObjectReplacements/Object 1", "Object 1") + frame("ObjectReplacements/Object 2", "Object 2") + "</text:p>"
    odt = make_odt(
        tmp_path / "in.odt",
        body,
        {"ObjectReplacements/Object 1": GOOD, "ObjectReplacements/Object 2": GOOD, "Object 1/content.xml": b"<office:document-content><chart:chart/></office:document-content>",
         "Object 2/content.xml": b"<math:math/>"},
    )
    assert svm.extract(odt, tmp_path / "out") == (odt, 0, 0, [])


def test_the_replacement_picture_of_another_object_is_drawn(tmp_path):
    body = "<text:p>" + frame("./ObjectReplacements/Object 1", "Object 1") + "</text:p>"
    odt = make_odt(tmp_path / "in.odt", body, {"ObjectReplacements/Object 1": GOOD, "Object 1/content.xml": b"<office:document-content><office:body><office:text/></office:body></office:document-content>"})
    _, count, _, _ = svm.extract(odt, tmp_path / "out")
    assert count == 1


def test_a_metafile_that_cannot_be_drawn_stays_and_is_reported(tmp_path):
    bitmap = metafile(action(svm.BMPSCALE, b"\0" * 8), action(svm.POLYLINE, polygon((0, 0), (1, 1)) + line_info(10)))
    odt = make_odt(tmp_path / "in.odt", "<text:p>" + frame("Pictures/a.svm") + "</text:p>", {"Pictures/a.svm": bitmap})
    result, count, plots, problems = svm.extract(odt, tmp_path / "out")
    assert (result, count) == (odt, 0)
    assert len(problems) == 1 and "Pictures/a.svm" in problems[0] and "bitmap" in problems[0]


def test_an_odt_without_metafiles_is_not_touched(tmp_path):
    odt = make_odt(tmp_path / "in.odt", "<text:p>" + frame("Pictures/b.png") + "</text:p>", {"Pictures/b.png": b"\x89PNG"})
    assert svm.extract(odt, tmp_path / "out") == (odt, 0, 0, [])


# --- charts read back from the drawing -----------------------------------------------------------------------------------------


def chart(name: str) -> charts.Chart:
    found = svmplot.chart_of(svm.to_tikz((CHART.parent / name).read_bytes()))
    assert found is not None
    return found


def test_a_line_chart_gives_back_its_title_categories_and_values():
    found = chart("line-chart.svm")
    assert (found.kind, found.title) == (charts.LINE, "Classics")
    assert found.categories == ["1994-5", "1999-00", "2004-5", "2009-10", "2014-15", "2019-20", "2024-5"]
    assert [s.values for s in found.series] == [[1758, 2169, 3324, 3855, 5484, 4410, 4929]]  # read off the drawing: the data were 1758, 2170, 3325, ...
    assert "ymax=6000" in found.extra and "ymin=0" in found.extra


def test_series_are_named_by_the_legend_also_when_they_differ_only_by_their_dashes():
    found = chart("line-chart-dashed.svm")
    assert [s.name for s in found.series] == ["French", "German", "Spanish", "FGS"]
    assert found.series[0].values[0] == pytest.approx(25600, abs=50) and found.series[3].values[-1] == pytest.approx(19800, abs=50)


def test_a_column_chart_with_labels_on_every_second_column_counts_the_others_on():
    found = chart("column-chart.svm")
    assert found.kind == charts.BAR and len(found.series[0].values) == 30
    assert found.categories[:4] == ["1571", "1581", "1591", "1601"] and found.categories[-1] == "1861"  # printed: every second
    assert found.series[0].values[:4] == [0, 1, 2, 0] and found.series[0].values[-2:] == [80, 61]  # a column that is not drawn is 0


def test_german_thousands_separators_and_the_accounting_dash_are_read():
    assert svmplot._numbers(["50.000", "-", "5.000"]) == [50000, 0, 5000]
    assert svmplot._numbers(["0.5", "1.0", "1,5"]) == [0.5, 1.0, 1.5]
    assert svmplot._numbers(["12%", "a"]) is None


def test_a_drawing_that_is_not_a_chart_is_not_one():
    data = metafile(action(svm.LINECOLOR, color(0, 0, 0, True)), action(svm.POLYLINE, polygon((0, 0), (4000, 1000)) + line_info(79)))
    assert svmplot.chart_of(svm.to_tikz(data)) is None


def test_a_chart_in_an_odt_comes_in_two_versions_named_after_the_file(tmp_path):
    odt = make_odt(tmp_path / "in.odt", "<text:p>" + frame("Pictures/G4E-img008.svm") + "</text:p>", {"Pictures/G4E-img008.svm": CHART.read_bytes()})
    _, count, plots, problems = svm.extract(odt, tmp_path / "out")
    assert (count, plots, problems) == (1, 1, [])
    code = (tmp_path / "out" / "chart-1001.tex").read_text()
    assert "%% G4E-img008a" in code and "%% G4E-img008b" in code and "Keep the one you want and delete the other" in code
    assert code.index(svm.NOTE) < code.index("%% G4E-img008b") < code.index(svm.PLOT_NOTE) < code.index(r"\begin{axis}")
    assert charts.REVIEW_NOTE not in code and r"\begin{tikzpicture}[x=0.01mm" in code


def test_a_picture_that_is_not_a_chart_has_one_version_only(tmp_path):
    odt = make_odt(tmp_path / "in.odt", "<text:p>" + frame("Pictures/a.svm") + "</text:p>", {"Pictures/a.svm": GOOD})
    svm.extract(odt, tmp_path / "out")
    code = (tmp_path / "out" / "chart-1001.tex").read_text()
    assert "Keep the one" not in code and "axis" not in code


@pytest.mark.parametrize(("href", "name"), [("Pictures/G4E-img007.svm", "G4E-img007"), ("Pictures/2000039D00002267.svm", "svm1"), ("./ObjectReplacements/Object 1", "svm1")])
def test_a_drawing_is_named_after_its_file_unless_that_is_a_hash_or_an_object_number(href, name):
    assert svm.drawing_name(href, svm.FIRST_NUMBER) == name
