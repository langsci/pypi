"""StarView metafiles (`.svm`, magic `VCLMTF`) as TikZ code.

LibreOffice keeps a picture of every OLE object it cannot show itself (the Excel chart pasted into a Word or Writer document, a drawing of another program) as a
*VCL metafile*: a list of drawing actions (lines, polygons, text at a position, colours, fonts, push/pop of the drawing state). A docx or odt of such a document holds
them as `.svm` files (or, in an odt, as the extension-less `ObjectReplacements/Object N`). Neither pandoc nor LaTeX can read them, `soffice` cannot open a bare `.svm`
(only inside a document), and `includegraphics` has no driver for them. The format is plain binary, so `to_tikz` reads it directly and writes native TikZ code:

    \\resizebox{\\ifdim\\linewidth<153.7mm\\linewidth\\else 153.7mm\\fi}{!}{%
    \\begin{tikzpicture}[x=0.01mm,y=0.01mm]  % unit of the metafile (here 1/100 mm), y upwards
    ...

What is converted (the actions Excel and LibreOffice charts consist of): line, polyline (width, dashes, round/square/butt ends and joins), polygon, polypolygon (filled with
the fill colour, outlined with the line colour; Bezier segments), rectangle, rounded rectangle, ellipse, text and text array (colour, size, bold, italic, rotation,
alignment). Line and fill colours, push/pop of the state and fonts are tracked. Text keeps the position **of its middle**, so that a centred title stays centred, and a
label that ends at an axis ends there, when the font of the press is wider or narrower than the one of the picture (the metafile stores the advance of every character).

Not converted (`Conversion.unsupported` names them, and the code says so in a `%` comment): bitmaps, gradients, hatches, arcs and pies, transparency groups, clip regions
(a picture is drawn whole), embedded EPS. Their presence means the picture is incomplete.

The parser follows the layout of `vcl/source/gdi/gdimtf.cxx` and `metaact.cxx` of LibreOffice; every action carries its own length, so an action that is not known is
skipped, never misread.
"""

import io
import math
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from langsci.conversion.charts import _BARE_AMPERSAND  # LibreOffice writes a bare & in some attributes

MAGIC = b"VCLMTF"
MAX_ACTIONS = 2_000_000  # a hostile count in the header must not make the loop run for hours

# MetaActionType
PIXEL, POINT, LINE, RECT, ROUNDRECT, ELLIPSE, ARC, PIE, CHORD, POLYLINE, POLYGON, POLYPOLYGON, TEXT, TEXTARRAY, STRETCHTEXT, TEXTRECT = range(100, 116)
BMP, BMPSCALE, BMPSCALEPART, BMPEX, BMPEXSCALE, BMPEXSCALEPART, MASK, MASKSCALE, MASKSCALEPART, GRADIENT, HATCH, WALLPAPER = range(116, 128)
CLIPREGION, ISECTRECTCLIPREGION, ISECTREGIONCLIPREGION, MOVECLIPREGION, LINECOLOR, FILLCOLOR, TEXTCOLOR, TEXTFILLCOLOR, TEXTALIGN = range(128, 137)
MAPMODE, FONT, PUSH, POP, RASTEROP, TRANSPARENT, EPS, REFPOINT, TEXTLINECOLOR, TEXTLINE, FLOATTRANSPARENT, GRADIENTEX, LAYOUTMODE, TEXTLANGUAGE, OVERLINECOLOR, RENDERGRAPHIC = range(137, 153)
COMMENT = 512

NAMES = {
    PIXEL: "pixel", POINT: "point", LINE: "line", RECT: "rectangle", ROUNDRECT: "rounded rectangle", ELLIPSE: "ellipse", ARC: "arc", PIE: "pie", CHORD: "chord",
    POLYLINE: "polyline", POLYGON: "polygon", POLYPOLYGON: "polypolygon", TEXT: "text", TEXTARRAY: "text array", STRETCHTEXT: "stretched text", TEXTRECT: "text in a rectangle",
    BMP: "bitmap", BMPSCALE: "bitmap", BMPSCALEPART: "bitmap", BMPEX: "bitmap", BMPEXSCALE: "bitmap", BMPEXSCALEPART: "bitmap", MASK: "bitmap mask", MASKSCALE: "bitmap mask",
    MASKSCALEPART: "bitmap mask", GRADIENT: "gradient", HATCH: "hatch", WALLPAPER: "wallpaper", GRADIENTEX: "gradient", EPS: "EPS", TRANSPARENT: "transparency",
    FLOATTRANSPARENT: "transparency", RENDERGRAPHIC: "bitmap", ISECTRECTCLIPREGION: "clip region", ISECTREGIONCLIPREGION: "clip region", CLIPREGION: "clip region",
}
# actions that draw something we do not draw
UNSUPPORTED = {PIXEL, POINT, ARC, PIE, CHORD, BMP, BMPSCALE, BMPSCALEPART, BMPEX, BMPEXSCALE, BMPEXSCALEPART, MASK, MASKSCALE, MASKSCALEPART, GRADIENT, HATCH, WALLPAPER,
               TRANSPARENT, EPS, FLOATTRANSPARENT, GRADIENTEX, RENDERGRAPHIC, TEXTRECT}

MM_PER_UNIT = {0: 0.01, 1: 0.1, 2: 1.0, 3: 10.0, 4: 25.4 / 1000, 5: 25.4 / 100, 6: 25.4 / 10, 7: 25.4, 8: 25.4 / 72, 9: 25.4 / 1440}  # MapUnit: 100th mm, 10th mm, mm, cm, 1000th inch, ...
LINE_NONE, LINE_SOLID, LINE_DASH = 0, 1, 2
WEIGHT_SEMIBOLD = 7
ALIGN_TOP, ALIGN_BASELINE, ALIGN_BOTTOM = 0, 1, 2
ASCENT = 0.8  # share of the font height above the baseline, for text positioned by its top or bottom edge
POINT_SIZE_MM = 25.4 / 72.27
MIN_LINE_MM = 0.1  # a line of width 0 is a hairline
RELATIVE_UNIT = 13  # MapUnit::Relative
POLY_CONTROL = 2  # PolyFlags: normal 0, smooth 1, control point 2, symmetric 3


class SvmError(ValueError):
    """Not a readable VCL metafile."""


@dataclass
class Color:
    red: int
    green: int
    blue: int

    @property
    def html(self) -> str:
        return f"{self.red:02X}{self.green:02X}{self.blue:02X}"


@dataclass
class Font:
    name: str = ""
    height: int = 0  # in map units
    bold: bool = False
    italic: bool = False
    orientation: int = 0  # tenths of a degree, counter-clockwise


@dataclass
class Action:
    kind: int
    data: bytes


@dataclass
class Metafile:
    unit: int  # MapUnit
    width: int
    height: int  # preferred size, in map units
    scale_x: float = 1.0  # the map mode of the header: one unit is `MM_PER_UNIT[unit] * scale` mm
    scale_y: float = 1.0
    actions: list[Action] = field(default_factory=list)


@dataclass
class Stroke:
    """A path of the picture, in metafile coordinates (y down), for the recogniser of charts (`svmplot`)."""

    points: list[tuple[int, int]]
    line: Color | None  # None: not outlined
    fill: Color | None  # None: not filled
    width: int  # in map units
    dashes: tuple[int, ...]
    closed: bool


@dataclass
class Label:
    """A piece of text: its middle (`x`, `width` wide along the baseline) when the metafile gives the advances, else its start (`width` None); `y` is the baseline."""

    text: str
    x: float
    y: float
    width: float | None
    height: int  # font height in map units
    orientation: int  # tenths of a degree
    color: Color
    bold: bool


@dataclass
class Conversion:
    code: str
    width_mm: float
    height_mm: float
    unsupported: Counter = field(default_factory=Counter)  # name of the drawing action -> how many
    width: int = 0  # the preferred size, in map units
    height: int = 0
    strokes: list[Stroke] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)


class _Reader:
    """Little-endian reader over a bytes object; raises `SvmError` for a read past the end."""

    def __init__(self, data: bytes, pos: int = 0):
        self.data, self.pos = data, pos

    def take(self, fmt: str):
        size = struct.calcsize("<" + fmt)
        if self.pos + size > len(self.data):
            raise SvmError("unexpected end of data")
        values = struct.unpack_from("<" + fmt, self.data, self.pos)
        self.pos += size
        return values[0] if len(values) == 1 else values

    def bytes(self, n: int) -> bytes:
        if n < 0 or self.pos + n > len(self.data):
            raise SvmError("unexpected end of data")
        chunk = self.data[self.pos:self.pos + n]
        self.pos += n
        return chunk

    def compat(self) -> int:
        """Skip the header of a version block; returns the position where the block ends."""
        _version, length = self.take("HI")
        return self.pos + length

    def string8(self) -> str:
        return self.bytes(self.take("H")).decode("cp1252", "replace")

    def string_utf16(self) -> str:
        return self.bytes(self.take("I") * 2).decode("utf-16-le", "replace")

    def color(self) -> Color:
        blue, green, red, _transparency = self.take("BBBB")
        return Color(red, green, blue)

    def point(self) -> tuple[int, int]:
        return self.take("ii")

    def polygon(self) -> list[tuple[int, int]]:
        n = self.take("H")
        return [self.point() for _ in range(n)]


def parse(data: bytes) -> Metafile:
    """The header and the actions (type and raw body) of a VCL metafile."""
    if not data.startswith(MAGIC):
        raise SvmError("not a VCL metafile (no VCLMTF)")
    r = _Reader(data, len(MAGIC))
    end = r.compat()
    r.take("I")  # compression mode
    map_end = r.compat()
    unit = r.take("H")
    _origin_x, _origin_y, nx, dx, ny, dy = r.take("iiiiii")
    r.pos = map_end
    width, height, count = r.take("iiI")
    r.pos = max(r.pos, end)
    if count > MAX_ACTIONS:
        raise SvmError(f"{count} actions")
    meta = Metafile(unit, width, height, nx / dx if dx else 1.0, ny / dy if dy else 1.0)
    for _ in range(count):
        if r.pos + 8 > len(data):
            break  # truncated file: what was read is drawn
        kind = r.take("H")
        body_end = r.compat()
        meta.actions.append(Action(kind, data[r.pos:body_end]))
        r.pos = body_end
    return meta


@dataclass
class _State:
    line: Color | None = field(default_factory=lambda: Color(0, 0, 0))
    fill: Color | None = None
    text: Color = field(default_factory=lambda: Color(0, 0, 0))
    font: Font = field(default_factory=Font)
    align: int = ALIGN_BASELINE

_PIECE = re.compile(r"\S(?:\S| (?! |$))*")  # a piece of text: no run of two spaces inside, no space at the ends


def _escape(text: str) -> str:
    out = []
    for ch in text:
        if ch in "#$%&_{}":
            out.append("\\" + ch)
        elif ch == "\\":
            out.append("\\textbackslash{}")
        elif ch == "~":
            out.append("\\textasciitilde{}")
        elif ch == "^":
            out.append("\\textasciicircum{}")
        elif ch == "\u00a0":
            out.append("~")
        elif ch >= " ":
            out.append(ch)
    return "".join(out)


def _num(value: float, digits: int = 2) -> str:
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _mm(value: float) -> str:
    return _num(value, 4) + "mm"


class _Writer:
    """Collects the drawing commands; `finish` puts options that occur often into TikZ styles, so that the code stays readable."""

    def __init__(self, meta: Metafile):
        self.meta = meta
        self.height = meta.height
        self.mm = MM_PER_UNIT.get(meta.unit, 0.01) * meta.scale_y  # one map unit, for sizes (line widths, font heights)
        self.items: list[tuple[tuple[str, ...], str]] = []  # (style options, the rest of the command) per path or node; the command word is the first of the rest
        self.colors: dict[str, str] = {}
        self.unsupported: Counter = Counter()
        self.strokes: list[Stroke] = []
        self.labels: list[Label] = []

    def color(self, color: Color) -> str:
        name = "svm" + color.html
        if name not in self.colors:
            self.colors[name] = f"\\definecolor{{{name}}}{{HTML}}{{{color.html}}}"
        return name

    def xy(self, point: tuple[int, int]) -> str:
        return f"({point[0]},{self.height - point[1]})"

    def path_options(self, state: _State, fill: bool, line_info: "_LineInfo | None" = None) -> tuple[str, ...]:
        options = []
        if fill and state.fill is not None:
            options.append(f"fill={self.color(state.fill)}")
        if state.line is not None and (line_info is None or line_info.style != LINE_NONE):
            options.append(f"draw={self.color(state.line)}")
            options.append(f"line width={_mm(max((line_info.width if line_info else 0) * self.mm, MIN_LINE_MM))}")
            if line_info:
                options.extend(line_info.tikz(self.mm))
        return tuple(options)

    def add_path(self, options: tuple[str, ...], body: str, extra: str = "") -> None:
        if not options:
            return
        command = "filldraw" if any(o.startswith("fill=") for o in options) and any(o.startswith("draw=") for o in options) else "fill" if options[0].startswith("fill=") else "draw"
        self.items.append((options, f"\\{command}[{{style}}{extra}] {body};"))

    def draw_polygons(self, polygons: list[list[tuple[int, int]]], flags: list[list[int] | None], state: _State, fill: bool, closed: bool, line_info: "_LineInfo | None" = None) -> None:
        parts = [self.path(points, kinds, closed) for points, kinds in zip(polygons, flags) if points]
        options = self.path_options(state, fill, line_info)
        for points in polygons:
            if points and options:
                filled = fill and state.fill is not None
                stroked = any(o.startswith("draw=") for o in options)
                dashes = tuple(line_info.dashes) if line_info and line_info.style == LINE_DASH else ()
                self.strokes.append(Stroke(points, state.line if stroked else None, state.fill if filled else None, line_info.width if line_info else 0, dashes, closed))
        if parts:
            self.add_path(self.path_options(state, fill, line_info), " ".join(parts), ",even odd rule" if len(parts) > 1 else "")

    def path(self, points: list[tuple[int, int]], kinds: list[int] | None, closed: bool) -> str:
        out = [self.xy(points[0])]
        i = 1
        while i < len(points):
            if kinds and kinds[i] == POLY_CONTROL and i + 2 < len(points):  # two control points, then the end point
                out.append(f".. controls {self.xy(points[i])} and {self.xy(points[i + 1])} .. {self.xy(points[i + 2])}")
                i += 3
            else:
                out.append(f"-- {self.xy(points[i])}")
                i += 1
        if closed:
            out.append("-- cycle")
        return " ".join(out)

    def text(self, start: tuple[int, int], text: str, advances: list[int] | None, state: _State) -> None:
        """`advances`: where every character of `text` ends, measured from `start` (a text array; a stretched text has one entry, its width); None: only the start is known.

        With advances a piece of text is centred on its middle. A run of two or more spaces separates pieces that are placed on their own: the writer of the metafile
        used spaces to move words (the labels of a tree drawn in a text box), and TeX would collapse them.
        """
        font = state.font
        x, y = start
        if state.align == ALIGN_TOP:
            y += ASCENT * font.height
        elif state.align == ALIGN_BOTTOM:
            y -= (1 - ASCENT) * font.height
        angle = font.orientation / 10
        size = font.height * self.mm / POINT_SIZE_MM
        shape = ("\\bfseries" if font.bold else "") + ("\\itshape" if font.italic else "")
        style = (f"text={self.color(state.text)}", f"font=\\fontsize{{{_num(size)}}}{{{_num(size * 1.2)}}}\\selectfont{_family(font.name)}{shape}")
        rotation = f",rotate={_num(angle)}" if angle else ""
        if not advances or len(advances) < len(text):
            if len(advances or ()) == 1:
                pieces = [(text.strip(), 0, advances[0])] if text.strip() else []  # type: ignore[index]
            else:
                pieces = [(text.strip(), None, None)] if text.strip() else []
        else:
            pieces = []
            for match in _PIECE.finditer(text):
                before = advances[match.start() - 1] if match.start() else 0
                pieces.append((match.group(), before, advances[match.end() - 1]))
        for piece, begin, end in pieces:
            px, py = x, y
            if begin is None:
                anchor = "base west"
            else:
                middle = (begin + end) / 2
                px += middle * math.cos(math.radians(angle))
                py -= middle * math.sin(math.radians(angle))
                anchor = "base"
            self.labels.append(Label(piece, px, py, (end - begin) if begin is not None else None, font.height, font.orientation, state.text, font.bold))
            self.items.append((style, f"\\node[{{style}},anchor={anchor}{rotation}] at {self.xy((round(px), round(py)))} {{{_escape(piece)}}};"))

    def finish(self, min_uses: int = 3) -> tuple[list[str], list[str]]:
        """The style definitions and the commands."""
        uses = Counter(options for options, _ in self.items)
        names: dict[tuple[str, ...], str] = {}
        definitions = []
        for options, _ in self.items:
            if options not in names and uses[options] >= min_uses:
                kind = "text" if options[0].startswith("text=") else "path"
                names[options] = f"svm {kind} {sum(1 for n in names.values() if kind in n) + 1}"
                definitions.append(f"{names[options]}/.style={{{','.join(options)}}},")
        commands = [template.replace("{style}", names.get(options) or ",".join(options)) for options, template in self.items]
        return (["\\tikzset{", *[f"  {d}" for d in definitions], "}"] if definitions else []), commands


@dataclass
class _LineInfo:
    style: int = LINE_SOLID
    width: int = 0
    dashes: list[int] = field(default_factory=list)  # on, off, on, off ... in map units
    join: int = 0  # 0 none 1 round 2 bevel 3 miter, as in LineJoin
    cap: int = 0  # 0 butt 1 round 2 square

    def tikz(self, mm: float) -> list[str]:
        out = []
        if self.style == LINE_DASH and self.dashes:
            out.append("dash pattern=" + " ".join(f"on {_mm(a * mm)} off {_mm(b * mm)}" for a, b in zip(self.dashes[0::2], self.dashes[1::2])))
        out += {1: ["line join=round"], 2: ["line join=bevel"]}.get(self.join, [])  # miter and butt are the defaults of TikZ
        out += {1: ["line cap=round"], 2: ["line cap=rect"]}.get(self.cap, [])
        return out


def _command(options: str) -> str:
    return "\\filldraw" if "fill=" in options and "draw=" in options else "\\fill" if "fill=" in options else "\\draw"


def _family(name: str) -> str:
    low = name.lower()
    if any(word in low for word in ("courier", "consolas", "mono", "typewriter")):
        return "\\ttfamily"
    if any(word in low for word in ("times", "cambria", "georgia", "garamond", "palatino", "serif", "book antiqua", "libertin", "minion")) and "sans" not in low:
        return "\\rmfamily"
    return "\\sffamily"


def _read_line_info(r: _Reader) -> _LineInfo:
    end = r.compat()
    info = _LineInfo()
    try:
        info.style, info.width = r.take("Hi")
        if r.pos < end:  # version 2: dashes and dots
            dash_count, dash_length, dot_count, dot_length, distance = r.take("HiHii")
            pattern = [v for _ in range(dash_count) for v in (dash_length, distance)] + [v for _ in range(dot_count) for v in (dot_length, distance)]
            if info.style == LINE_DASH:
                info.dashes = [max(v, 1) for v in pattern] or [dash_length or 1, distance or 1]
        if r.pos < end:  # version 3: join
            info.join = r.take("H")
        if r.pos < end:  # version 4: cap
            info.cap = r.take("H")
    except SvmError:
        pass
    r.pos = end
    return info


def _read_flags(r: _Reader, count: int) -> list[int] | None:
    if r.pos >= len(r.data) or r.take("B") == 0:
        return None
    return list(r.bytes(count))


def _polygon_with_flags(r: _Reader) -> tuple[list[tuple[int, int]], list[int] | None]:
    points = r.polygon()
    return points, _read_flags(r, len(points))


def _font(body: bytes) -> Font:
    r = _Reader(body)
    r.compat()
    font = Font(name=r.string8())
    r.string8()  # style name
    _width, font.height = r.take("ii")
    _charset, _family_type, _pitch, weight, _underline, _strikeout, italic, _language, _width_type, orientation = r.take("HHHHHHHHHh")
    font.bold, font.italic, font.orientation = weight >= WEIGHT_SEMIBOLD, italic in (1, 2), orientation
    return font


def _text_fields(r: _Reader, extra_u32: bool = False) -> tuple[tuple[int, int], str, int, int, int | None]:
    """Start point, text, index, length and (stretched text) width of a text action.

    The first string of the action comes in two forms: with a 32 bit length and UTF-16 characters (what LibreOffice writes today) or with a 16 bit length and 8 bit characters
    (older files, in the code page of the writer; the symbol fonts of Word appear as accented letters there). Version 2 adds the text again as UTF-16 with a 16 bit length, and
    that is the one used when it is there. The form is told by the fields behind the string: index and length must lie inside the string.
    """
    start = r.point()
    after_point = r.pos
    for reader in (_Reader.string_utf16, _Reader.string8):
        r.pos = after_point
        try:
            text = reader(r)
            width = r.take("I") if extra_u32 else None
            offset, length = r.take("HH")
            if offset + length <= len(text):
                return start, text, offset, length, width
        except SvmError:
            continue
    raise SvmError("text action not readable")


def _text_version2(r: _Reader, action: bytes, text: str) -> str:
    if r.pos + 2 <= len(action):
        try:
            return r.bytes(r.take("H") * 2).decode("utf-16-le", "replace")
        except SvmError:
            pass
    return text


def to_tikz(data: bytes, width_mm: float | None = None) -> Conversion:
    """TikZ code for a VCL metafile. Raises `SvmError` if the data are not a metafile.

    The picture is shown `width_mm` wide (default: the size stored in the metafile), but never wider than `\\linewidth` (`\\resizebox`); text and lines scale with it."""
    meta = parse(data)
    w = _Writer(meta)
    state, stack = _State(), []
    for action in meta.actions:
        kind, r = action.kind, _Reader(action.data)
        try:
            if kind == LINECOLOR:
                color = r.color()
                state.line = color if r.take("B") else None
            elif kind == FILLCOLOR:
                color = r.color()
                state.fill = color if r.take("B") else None
            elif kind == TEXTCOLOR:
                state.text = r.color()
            elif kind == FONT:
                state.font = _font(action.data)
            elif kind == TEXTALIGN:
                state.align = r.take("H")
            elif kind == MAPMODE:
                r.compat()
                if r.take("H") != RELATIVE_UNIT:  # a relative map mode (an origin shift) does not move what follows in a way we can use; another unit would rescale it
                    w.unsupported["change of the map mode"] += 1
            elif kind == PUSH:
                stack.append(_State(state.line, state.fill, state.text, state.font, state.align))
            elif kind == POP:
                if stack:
                    state = stack.pop()
            elif kind == LINE:
                start, end = r.point(), r.point()
                info = _read_line_info(r) if r.pos < len(action.data) else None
                w.draw_polygons([[start, end]], [None], state, False, False, info)
            elif kind == RECT:
                left, top, right, bottom = r.take("iiii")
                w.draw_polygons([[(left, top), (right, top), (right, bottom), (left, bottom)]], [None], state, True, True)
            elif kind == ROUNDRECT:
                left, top, right, bottom, rx, ry = r.take("iiiiii")
                w.add_path(w.path_options(state, True), f"{w.xy((left, top))} rectangle {w.xy((right, bottom))}", f",rounded corners={_mm(min(rx, ry) * w.mm)}")
            elif kind == ELLIPSE:
                left, top, right, bottom = r.take("iiii")
                centre = f"({_num((left + right) / 2)},{_num(meta.height - (top + bottom) / 2)})"
                w.add_path(w.path_options(state, True), f"{centre} ellipse [x radius={_num(abs(right - left) / 2)},y radius={_num(abs(bottom - top) / 2)}]")
            elif kind == POLYLINE:
                points = r.polygon()
                info = _read_line_info(r)
                flags = _read_flags(r, len(points))
                if len(points) > 1:
                    w.draw_polygons([points], [flags], state, False, False, info)
            elif kind == POLYGON:
                points, flags = _polygon_with_flags(r)
                w.draw_polygons([points], [flags], state, True, True)
            elif kind == POLYPOLYGON:
                count = r.take("H")
                polygons = [r.polygon() for _ in range(count)]
                flag_lists: list[list[int] | None] = [None] * count
                if r.pos < len(action.data):  # version 2: the polygons that have flags (Bezier segments), by index
                    for _ in range(r.take("H")):
                        index = r.take("H")
                        points, kinds = _polygon_with_flags(r)
                        if index < count:
                            polygons[index], flag_lists[index] = points, kinds
                w.draw_polygons(polygons, flag_lists, state, True, True)
            elif kind == TEXT:
                start, text, offset, length, _ = _text_fields(r)
                text = _text_version2(r, action.data, text)
                w.text(start, text[offset:offset + length], None, state)
            elif kind == STRETCHTEXT:
                start, text, offset, length, width = _text_fields(r, extra_u32=True)
                text = _text_version2(r, action.data, text)
                w.text(start, text[offset:offset + length], [width] if width else None, state)
            elif kind == TEXTARRAY:
                start, text, offset, length, _ = _text_fields(r)
                count = r.take("I")
                advances = [r.take("i") for _ in range(count)]
                text = _text_version2(r, action.data, text)
                w.text(start, text[offset:offset + length], advances or None, state)
            elif kind in UNSUPPORTED:
                w.unsupported[NAMES[kind]] += 1
            # clip regions are not applied: the picture is drawn whole
        except (SvmError, struct.error):
            w.unsupported["unreadable " + NAMES.get(kind, f"action {kind}")] += 1
    unit_mm = MM_PER_UNIT.get(meta.unit, 0.01)
    styles, commands = w.finish()
    body = [f"\\begin{{tikzpicture}}[x={_mm(unit_mm * meta.scale_x)},y={_mm(unit_mm * meta.scale_y)}]"]
    body += [f"  {line}" for line in [*w.colors.values(), *styles, *commands]]
    if w.unsupported:
        body.append("  % not converted: " + ", ".join(f"{name} ({n})" for name, n in sorted(w.unsupported.items())))
    body.append(f"  \\useasboundingbox (0,0) rectangle ({meta.width},{meta.height});")
    body.append("\\end{tikzpicture}")
    natural_mm = meta.width * unit_mm * meta.scale_x
    shown = _num(width_mm or natural_mm, 1) + "mm"
    code = f"\\resizebox{{\\ifdim\\linewidth<{shown}\\linewidth\\else {shown}\\fi}}{{!}}{{%\n" + "\n".join(body) + "%\n}"
    return Conversion(code, natural_mm, meta.height * unit_mm * meta.scale_y, w.unsupported, meta.width, meta.height, w.strokes, w.labels)


# --- metafiles in an odt -------------------------------------------------------------------------------------------------------------

MARKER, MARKER_END = "LSPCHART", "ENDLSP"  # the markers of charts (`langsci.conversion.charts`): the filter puts the code file `chart-<n>.tex` where `LSPCHART<n>ENDLSP` stands
FIRST_NUMBER = 1001  # the charts of the docx are numbered from 1; the pictures of this module from here, so that the two steps need not know each other
NOTE = (
    "%% NOTE: this picture was drawn by a program from the metafile (svm) that the word processor keeps of a drawing or a chart (lines, shapes and text; no data behind it, "
    "the font of the press replaces the font of the original). It can differ from the original: a person has to check it."
)
PLOT_NOTE = (
    "%% NOTE: this chart was rebuilt by a program from the metafile (svm) of a picture of a chart: the numbers were read off the drawing (axis, grid lines, points, bars, "
    "legend), they are as exact as the drawing and the names of the categories can be interpolated. A person has to check it against the original."
)
CHOICE = "%% Two versions of this picture follow: {a} (the drawing as it was, lines and text) and {b} (the chart as data, pgfplots). Keep the one you want and delete the other."
MAX_CONTENT_BYTES = 256 * 1024 * 1024
DRAW = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
XLINK = "{http://www.w3.org/1999/xlink}"
SVG = "{urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_LENGTH = re.compile(r"^\s*(-?[0-9.]+)\s*(in|cm|mm|pt|pc)?\s*$")
_TO_MM = {"in": 25.4, "cm": 10.0, "mm": 1.0, "pt": 25.4 / 72, "pc": 25.4 / 6, None: 1.0}
_TEXT_CONTAINERS = {f"{TEXT}p", f"{TEXT}span", f"{TEXT}h", f"{TEXT}a"}


def _length_mm(value: str | None) -> float | None:
    found = _LENGTH.match(value or "")
    return float(found.group(1)) * _TO_MM[found.group(2)] if found else None


_HASH_NAME = re.compile(r"^[0-9A-Fa-f]{12,}$")


def drawing_name(href: str, number: int) -> str:
    """The name of a drawing for the comments: the file name of the metafile (`G4E-img007` for `Pictures/G4E-img007.svm`), unless it is a hash or an object number."""
    stem = href.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return stem if stem and not _HASH_NAME.match(stem) and not stem.lower().startswith("object") and len(stem) <= 40 and re.fullmatch(r"[\w.-]+", stem) else f"svm{number - FIRST_NUMBER + 1}"


def versions(data: bytes, href: str, number: int, width_mm: float | None = None) -> tuple[str, bool, Conversion]:
    """The code of a drawing, `(code, has a plot, conversion)`: the drawing as TikZ (version a) and, if the metafile shows a chart that `svmplot` recognises, the chart as pgfplots
    (version b), both with their notes and the choice for the person who reads the result."""
    from langsci.conversion import charts, svmplot  # svmplot needs this module

    conversion = to_tikz(data, width_mm)
    name = drawing_name(href, number)
    chart = None if conversion.unsupported else svmplot.chart_of(conversion)
    try:
        plot = charts.render(chart) if chart else None
    except charts.ChartError:
        plot = None
    if plot is None:
        return NOTE + "\n" + conversion.code, False, conversion
    plot = plot.replace(charts.REVIEW_NOTE, PLOT_NOTE, 1)
    return "\n".join([CHOICE.format(a=name + "a", b=name + "b"), f"%% {name}a", NOTE, conversion.code, "", f"%% {name}b", plot]), True, conversion


def extract(odt: Path, directory: Path, first: int = FIRST_NUMBER) -> tuple[Path, int, int, list[str]]:
    """`(odt, number of pictures, how many of them also have a chart version, problems)`: the odt for LibreOffice, in which every frame that shows a metafile is replaced by a marker
    word, and the code files `directory/chart-<n>.tex` (n from `first`). The code is the drawing (version a) and, if the picture is a chart that `svmplot` can read back, the same chart
    as pgfplots data (version b), named `<file>a` and `<file>b` in comments: the person who finishes the text keeps one of them.

    A frame is replaced when its image is a VCL metafile: `Pictures/*.svm` (LibreOffice keeps the drawing of shapes that way; pandoc does not read such a drawing from the docx
    at all) or the replacement picture `ObjectReplacements/Object N` of an embedded object that is not a chart or a formula (those have their own routes, see `charts`). A group
    that holds only that frame goes with it. The marker stands where the frame is anchored, which can be a paragraph before its caption (a drawing that floats below its anchor).
    A metafile that has parts this module cannot draw (bitmaps, gradients, ...) or cannot be read is left as it is and named in `problems`. An odt without such frames is
    returned as it is (`number` 0)."""
    with zipfile.ZipFile(odt) as archive:
        names = set(archive.namelist())
        if "content.xml" not in names or archive.getinfo("content.xml").file_size > MAX_CONTENT_BYTES or not any(n.startswith(("Pictures/", "ObjectReplacements/")) for n in names):
            return odt, 0, 0, []
        raw = _BARE_AMPERSAND.sub(b"&amp;", archive.read("content.xml"))
        if b"<draw:image" not in raw:
            return odt, 0, 0, []
        for prefix, uri in dict(node for _, node in ET.iterparse(io.BytesIO(raw), events=("start-ns",))).items():
            ET.register_namespace(prefix, uri)  # the prefixes of the file stay as they are
        root = ET.fromstring(raw)
        parents = {child: parent for parent in root.iter() for child in parent}
        found = []  # (frame, href, data)
        for frame in root.iter(f"{DRAW}frame"):
            if any(node.tag in (f"{DRAW}object", f"{DRAW}object-ole") and _is_chart_or_formula(node, archive, names) for node in frame):
                continue
            for image in (node for node in frame if node.tag == f"{DRAW}image"):
                href = (image.get(f"{XLINK}href") or "").removeprefix("./").strip("/")
                data = archive.read(href) if href in names and archive.getinfo(href).file_size <= MAX_CONTENT_BYTES else b""
                if data.startswith(MAGIC):
                    found.append((frame, href, data))
                    break
        frames = {id(frame) for frame, _, _ in found}

        def inside_found(node: ET.Element) -> bool:  # a frame inside a frame that is replaced goes with it
            node = parents.get(node)
            while node is not None:
                if id(node) in frames:
                    return True
                node = parents.get(node)
            return False

        count, plots, problems = 0, 0, []
        for frame, href, data in found:
            if inside_found(frame):
                continue
            number = first + count
            try:
                code, has_plot, conversion = versions(data, href, number, _length_mm(frame.get(f"{SVG}width")))
            except SvmError as error:
                problems.append(f"a drawing ({href}) was not converted: {error}")
                continue
            if conversion.unsupported:
                problems.append(f"a drawing ({href}) was not converted to TikZ, it has parts that cannot be drawn: " + ", ".join(sorted(conversion.unsupported)))
                continue
            target = frame
            while parents.get(target) is not None and parents[target].tag == f"{DRAW}g" and len(parents[target]) == 1 and not (parents[target].text or "").strip():
                target = parents[target]
            container = parents.get(target)
            if container is None:
                continue
            count += 1
            plots += has_plot
            directory.mkdir(parents=True, exist_ok=True)
            (directory / f"chart-{number}.tex").write_text(code + "\n", encoding="utf-8")
            marker = ET.Element(f"{TEXT}span" if container.tag in _TEXT_CONTAINERS else f"{TEXT}p")  # a frame in a table cell or a section has no text container: a paragraph
            marker.text, marker.tail = f"{MARKER}{number}{MARKER_END}", target.tail
            container[list(container).index(target)] = marker
        if not count:
            return odt, 0, 0, problems
        directory.mkdir(parents=True, exist_ok=True)
        replaced = directory / odt.name
        content = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        with zipfile.ZipFile(replaced, "w") as out:
            for info in archive.infolist():
                out.writestr(info, content if info.filename == "content.xml" else archive.read(info.filename))
    return replaced, count, plots, problems


def _is_chart_or_formula(node: ET.Element, archive: zipfile.ZipFile, names: set[str]) -> bool:
    """An embedded object that has its own conversion: an ODF chart or a formula (MathML)."""
    href = (node.get(f"{XLINK}href") or "").removeprefix("./").strip("/")
    part = f"{href}/content.xml"
    if part not in names:
        return False
    data = archive.read(part)[:4096]  # the root element and its namespaces come first
    return b"chart:chart" in data or b"<math" in data or b"math:math" in data
