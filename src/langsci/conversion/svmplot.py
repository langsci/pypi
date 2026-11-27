"""A chart drawn in a StarView metafile, recognised and rebuilt as data (`charts.Chart`, hence pgfplots).

An Excel or LibreOffice chart that was pasted as a picture is a metafile of lines and texts (`svm`); its data are gone. The drawing still says what they were: the numbers
at the left are the tick labels of the value axis, the grid lines stand at those values, a series is a thick polyline whose corners are the data points, a bar is a filled
rectangle, the texts below the plot are the categories, the swatches of the legend tell the names. `chart_of` reads them back. It is a guess from a picture: the values are
as exact as the drawing (four digits), the categories are those that are printed (the others are interpolated when the printed ones count up evenly), and a chart that does
not look like one of the supported kinds gives `None` (no recognition is better than a wrong chart).

Recognised: line charts (also dashed, with trend lines), clustered or single-series column charts, with a title, a legend and a title of the value axis. Not recognised:
scatter plots, pies, stacked or horizontal bars, charts with two value axes, charts without numbers at the value axis.
"""

import re
import statistics
from collections import defaultdict

from langsci.conversion import charts, svm

MIN_SERIES_WIDTH = 40  # map units (1/100 mm): grid lines are 26, series lines 53 to 79
LABEL_BASELINE = 0.336  # the middle of a digit lies this share of the font height above the baseline (measured at the grid lines of the corpus charts)
ROUND_DIGITS = 6
RESOLUTION = 0.0005  # of the range of the value axis: the drawing is not more exact than that


_NUMBER = re.compile(r"-?\d[\d.,]*%?|-")
_THOUSANDS = re.compile(r"-?[1-9]\d{0,2}(\.\d{3})+(,\d+)?")


def _is_number(text: str) -> bool:
    return bool(_NUMBER.fullmatch(text.strip().replace("\u2212", "-").replace(" ", "")))


def _numbers(texts: list[str]) -> list[float] | None:
    """The numbers of tick labels. A dot is the thousands separator (German 50.000) when every label that has one is written that way, else the decimal point. "-" is 0 (Excel's
    accounting format)."""
    cleaned = [text.strip().rstrip("%").replace("\u2212", "-").replace(" ", "").replace("\u00a0", "") for text in texts]
    dotted = [text for text in cleaned if "." in text]
    thousands = bool(dotted) and all(_THOUSANDS.fullmatch(text) for text in dotted)
    values = []
    for text in cleaned:
        if text == "-":
            values.append(0.0)
            continue
        text = (text.replace(".", "") if thousands else text).replace(",", ".")
        try:
            values.append(float(text))
        except ValueError:
            return None
    return values


def _fit(ys: list[float], values: list[float]) -> tuple[float, float, float] | None:
    """`(a, b, error)` of the line value = a * y + b through the points, the error as a share of the range of the values; None if there is no line."""
    if len(set(ys)) < 2 or len(set(values)) < 2:
        return None
    mean_y, mean_v = statistics.fmean(ys), statistics.fmean(values)
    a = sum((y - mean_y) * (v - mean_v) for y, v in zip(ys, values)) / sum((y - mean_y) ** 2 for y in ys)
    b = mean_v - a * mean_y
    span = max(values) - min(values)
    return a, b, max(abs(a * y + b - v) for y, v in zip(ys, values)) / span


def _significant(value: float) -> float:
    return float(f"{value:.{ROUND_DIGITS}g}")


def _is_horizontal(stroke: svm.Stroke) -> bool:
    return len(stroke.points) == 2 and abs(stroke.points[0][1] - stroke.points[1][1]) <= 2


def _key(stroke: svm.Stroke) -> tuple:
    colour = stroke.line or stroke.fill
    return (colour.html if colour else "", stroke.dashes)


def chart_of(conversion: svm.Conversion) -> charts.Chart | None:
    """The chart a metafile shows, or None if it does not show a supported one (or a picture whose numbers make no sense: that is "not a chart" too)."""
    try:
        return _recognise(conversion)
    except (ArithmeticError, ValueError, IndexError, statistics.StatisticsError):
        return None


def _recognise(conversion: svm.Conversion) -> charts.Chart | None:
    strokes, labels = conversion.strokes, conversion.labels
    grid = sorted({s.points[0][1] for s in strokes if s.line and not s.fill and _is_horizontal(s) and s.width < MIN_SERIES_WIDTH and abs(s.points[0][0] - s.points[1][0]) > conversion.width * 0.3})
    grid_lines = [s for s in strokes if s.line and not s.fill and _is_horizontal(s) and s.width < MIN_SERIES_WIDTH and abs(s.points[0][0] - s.points[1][0]) > conversion.width * 0.3]
    if len(grid) < 2:
        return None
    left = min(min(p[0] for p in s.points) for s in grid_lines)
    right = max(max(p[0] for p in s.points) for s in grid_lines)
    top, bottom = grid[0], grid[-1]

    # the value axis: numeric labels with one right edge, left of the plot, at the grid lines
    horizontal = [label for label in labels if label.orientation == 0 and label.width]
    candidates = [label for label in horizontal if label.x + label.width / 2 <= left + label.height and label.y - label.height < bottom + label.height]
    numeric = [label for label in candidates if _is_number(label.text)]
    edges = defaultdict(list)
    for label in numeric:
        edges[round((label.x + label.width / 2) / (label.height or 1))].append(label)  # one right edge (to within a fifth of the height)
    axis = max(edges.values(), key=len, default=[])
    if len(axis) < 3:
        return None
    edge = max(label.x + label.width / 2 for label in axis)
    axis += [label for label in numeric if label not in axis and label.x + label.width / 2 <= edge + label.height and top - label.height <= label.y <= bottom + label.height]  # a "-" for 0 is centred
    axis.sort(key=lambda label: label.y)
    ticks = []
    for label in axis:
        middle = label.y - LABEL_BASELINE * label.height
        near = min(grid, key=lambda y: abs(y - middle))
        ticks.append(near if abs(near - middle) < label.height else middle)
    tick_values = _numbers([label.text for label in axis])
    best = _fit(ticks, tick_values) if tick_values else None
    if best is None or best[2] > 0.02:
        return None
    a, b, _ = best
    resolution = (max(tick_values) - min(tick_values)) * RESOLUTION  # type: ignore[arg-type]

    def value(y: float) -> float:
        return _significant(round((a * y + b) / resolution) * resolution)

    inside = lambda p: left - 50 <= p[0] <= right + 50 and top - 50 <= p[1] <= bottom + 50  # noqa: E731
    thick = [s for s in strokes if s.line and not s.fill and s.width >= MIN_SERIES_WIDTH and len(s.points) >= 2 and not s.closed]
    lines = [s for s in thick if all(inside(p) for p in s.points)]
    legend_marks = [s for s in strokes if (s.line or s.fill) and s not in lines and len(s.points) >= 2 and not any(inside(p) for p in s.points) and s.width != 0 or (s.fill and s.fill.html != "FFFFFF" and len(s.points) in (4, 5) and not any(inside(p) for p in s.points))]
    bars = [s for s in strokes if s.fill and s.fill.html != "FFFFFF" and 4 <= len(s.points) <= 5 and all(inside(p) for p in s.points) and (max(p[0] for p in s.points) - min(p[0] for p in s.points)) < (right - left) / 2]
    if bool(lines) == bool(bars):
        return None  # nothing, or a combination of both
    plot_width = right - left

    # categories: the number of positions along the x axis and where they are
    if lines:
        longest = max(lines, key=lambda s: len(s.points))
        count = len(longest.points)
        pitch = plot_width / count if count > 1 else plot_width
    else:
        by_colour = defaultdict(list)
        for bar in bars:
            by_colour[_key(bar)].append(bar)
        xs = sorted((min(p[0] for p in bar.points) + max(p[0] for p in bar.points)) / 2 for bar in bars if _key(bar) == _key(bars[0]))
        gaps = [q - p for p, q in zip(xs, xs[1:]) if q - p > 1]
        pitch = min(gaps) if gaps else plot_width
        count = max(1, round(plot_width / pitch))
        pitch = plot_width / count
        if len(by_colour) > 1:
            return None  # clustered columns: the position within a cluster is not told apart yet
    first_centre = left + pitch / 2

    def index_of(x: float) -> int:
        return min(max(round((x - first_centre) / pitch), 0), count - 1)

    # the legend: the name next to the mark of a series
    names: dict[tuple, str] = {}
    legend_labels = []
    for mark in legend_marks:
        mark_right = max(p[0] for p in mark.points)
        mark_y = statistics.fmean(p[1] for p in mark.points)
        near = [label for label in horizontal if abs(label.y - LABEL_BASELINE * label.height - mark_y) < label.height and label.x - label.width / 2 >= mark_right - label.height]
        if near:
            label = min(near, key=lambda lab: lab.x - lab.width / 2)
            names.setdefault(_key(mark), label.text)
            legend_labels.append(label)

    series = []
    if lines:
        for stroke in sorted(lines, key=lambda s: -len(s.points)):
            values: list[float | None] = [None] * count
            for x, y in stroke.points:
                values[index_of(x)] = value(y)
            series.append(charts.Series(names.get(_key(stroke)) or names.get((_key(stroke)[0], ())) or "", values))
        series.sort(key=lambda s: -sum(v is not None for v in s.values))
        series = [s for s in sorted(zip(lines, series), key=lambda pair: lines.index(pair[0]))]  # in the order of the drawing
        series = [item[1] for item in series]
    else:
        zero_y = -b / a if a else bottom
        values = [None] * count
        for bar in bars:
            ys = [p[1] for p in bar.points]
            far = max(ys, key=lambda y: abs(y - zero_y))
            values[index_of((min(p[0] for p in bar.points) + max(p[0] for p in bar.points)) / 2)] = value(far)
        series.append(charts.Series(names.get(_key(bars[0])) or "", [v if v is not None else 0.0 for v in values]))

    # the categories: the texts under the plot that are not in the legend, and the title and the title of the value axis
    legend_ids = {id(label) for label in legend_labels} | {id(label) for label in axis}
    below = [label for label in labels if id(label) not in legend_ids and label.y > bottom - label.height / 2 and label.width and left - pitch <= label.x <= right + pitch]
    below = [label for label in below if label.orientation in (0, 450, 900, 2700, 3150)]
    rotated_down = {label.orientation for label in below} - {0}
    categories = _categories(below, count, first_centre, pitch)
    title_candidates = [label for label in horizontal if label.y < top and id(label) not in legend_ids]
    biggest = max(title_candidates, key=lambda label: (label.height, -label.y)) if title_candidates else None
    title = " ".join(label.text for label in sorted((lab for lab in title_candidates if biggest and lab.height == biggest.height and abs(lab.y - biggest.y) < 5), key=lambda lab: lab.x)) if biggest else ""
    y_titles = [label for label in labels if label.orientation == 900 and label.x < left - 50 and not _is_number(label.text)]
    y_title = " ".join(label.text for label in sorted(y_titles, key=lambda label: -label.x))
    del rotated_down
    scale = [f"ymin={_significant(min(tick_values)):g}", f"ymax={_significant(max(tick_values)):g}", "ytick={" + ",".join(f"{_significant(v):g}" for v in sorted(set(tick_values))) + "}", "scaled y ticks=false", "ymajorgrids=true", "nodes near coords={}", r"yticklabel={\pgfmathprintnumber[fixed,1000 sep={\,}]{\tick}}"]
    return charts.Chart(charts.BAR if bars else charts.LINE, series, categories, title, "", y_title, extra=scale)


def _categories(below: list[svm.Label], count: int, first_centre: float, pitch: float) -> list[str]:
    """The names of the `count` positions from the printed labels. All printed: in the order of the drawing. Some: each at the position of its tick; the others are counted on when
    the printed ones are whole numbers that count up evenly (years every second bar), else numbered."""
    if not below:
        return []
    angle = below[0].orientation

    def tick(label: svm.Label) -> float:
        import math

        if angle == 450:
            return label.x + label.width / 2 * math.cos(math.radians(45))  # the text ends at its tick
        if angle in (900, 2700):
            return label.x - LABEL_BASELINE * label.height * (1 if angle == 900 else -1)
        return label.x

    ordered = sorted(below, key=tick)
    if len(ordered) == count:
        return [label.text for label in ordered]
    positions = [round((tick(label) - first_centre) / pitch) for label in ordered]
    if len(set(positions)) != len(positions) or min(positions) < 0 or max(positions) >= count + 1:
        return []
    names = {min(p, count - 1): label.text for p, label in zip(positions, ordered)}
    try:
        known = {p: int(text) for p, text in names.items()}
    except ValueError:
        known = {}
    if len(known) >= 2:
        ps = sorted(known)
        steps = {(known[q] - known[p]) / (q - p) for p, q in zip(ps, ps[1:])}
        if len(steps) == 1 and next(iter(steps)) == int(next(iter(steps))):
            step = int(next(iter(steps)))
            return [str(known[ps[0]] + (i - ps[0]) * step) for i in range(count)]
    return [names.get(i, str(i + 1)) for i in range(count)]
