"""The site plan on paper: one drawing, worked out once, put into an SVG or a PDF.

It is drawn like a surveyor's sheet. Graphite lines for the ground and the outline, hachures on the downhill side,
and orange for the fence and nothing else, with a tick for every few posts and the footage flagged along the line.
"""

import html
import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Any

import numpy as np
from reportlab.pdfgen.canvas import Canvas
from shapely import LineString, MultiPolygon, Polygon, box
from shapely import Point as ShapePoint
from shapely.affinity import rotate
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from silt_fence_estimator.desk.plan import Stretch
from silt_fence_estimator.desk.result import Gather, Ring
from silt_fence_estimator.method.plane import SitePlane

INK = "#262c31"
MUTED = "#566067"  # small words
SOFT = "#7b858c"  # index contours
FAINT = "#c3cace"
ORANGE = "#ff6a00"
PAPER = "#ffffff"

Point = tuple[float, float]


@dataclass(frozen=True)
class Stroke:
    points: tuple[Point, ...]
    color: str
    width: float
    dash: tuple[float, ...] = ()
    closed: bool = False
    fill: str | None = None


@dataclass(frozen=True)
class Text:
    at: Point  # the middle of the words
    words: str
    size: float
    color: str = INK
    turned_deg: float = 0.0
    bold: bool = False
    backed: bool = False  # paper behind the words, where they stand on a line


@dataclass(frozen=True)
class Flag:
    """The number of a run on orange and its footage beside it, like flagging tape tied to a stake."""

    at: Point
    number: str
    words: str  # empty where there is only room for the number
    size: float
    turned_deg: float
    tied_to: Point | None = None  # the place on the run, when the flag stands apart from it

    @property
    def number_wide(self) -> float:
        return _wide(self.number, self.size) + 0.75 * self.size

    @property
    def words_wide(self) -> float:
        return _wide(self.words, self.size) + 0.75 * self.size if self.words else 0.0

    @property
    def tall(self) -> float:
        return 1.42 * self.size

    def outline(self) -> Polygon:
        half = (self.number_wide + self.words_wide) / 2
        x, y = self.at
        flat = box(x - half, y - self.tall / 2, x + half, y + self.tall / 2)
        return Polygon(rotate(flat, self.turned_deg, origin=(x, y)))


Mark = Stroke | Text | Flag


@dataclass(frozen=True)
class Drawing:
    width: float
    height: float
    marks: tuple[Mark, ...]


def draw_plan(
    rings: Sequence[Ring],
    stretches: Sequence[Stretch],
    gathers: Sequence[Gather],
    terrain: dict[str, Any] | None,
    width: float,
    height: float,
    *,
    text: float = 8.0,
) -> Drawing:
    """Fit the site into a box, north up. Without terrain it is a thumbnail: outline and runs only."""
    plane = SitePlane.over([ring.corners for ring in rings])
    planned = [_flat(plane, ring.corners) for ring in rings]
    edge = 3.6 * text if terrain else 5.0
    low, high = planned[0].min(axis=0), planned[0].max(axis=0)
    size = np.maximum(high - low, 1.0)
    scale = min((width - 2 * edge) / size[0], (height - 2 * edge) / size[1])
    middle = (low + high) / 2

    def paper(points: Sequence[Point]) -> list[Point]:
        flat = _flat(plane, points)
        x = (flat[:, 0] - middle[0]) * scale + width / 2
        y = height / 2 - (flat[:, 1] - middle[1]) * scale
        return [(round(float(a), 2), round(float(b), 2)) for a, b in zip(x, y, strict=True)]

    outline = [paper(ring.corners) for ring in rings]
    lines = [(s, paper(points_between(rings[s.ring], s.from_ft, s.to_ft))) for s in stretches]
    marks: list[Mark] = [Stroke(tuple(ring), INK, 0.11 * text if terrain else 0.8, closed=True) for ring in outline]
    for stretch, line in lines:
        if stretch.decision == "undecided":
            marks.append(Stroke(tuple(line), PAPER, 2.4))
            marks.append(Stroke(tuple(line), INK, 1.0, dash=(4, 3)))
        elif stretch.decision == "fence" and not terrain:
            marks.append(Stroke(tuple(line), ORANGE, 2.0))
    if not terrain:
        return Drawing(width, height, tuple(marks))

    runs = [(stretch, line) for stretch, line in lines if stretch.decision == "fence"]
    for stretch, line in runs:
        marks += _fence(line, 1 if stretch.ring == 0 else -1, scale, text)
    drops = [paper([point_at(rings[place.ring], place.at_ft)])[0] for place in gathers]
    flags = _flags(runs, outline, drops, width, height, text)
    marks += [Stroke((flag.tied_to, flag.at), INK, 0.08 * text) for flag in flags if flag.tied_to]
    marks += [_drop(at, text) for at in drops]
    marks += flags
    taken = unary_union([*(flag.outline() for flag in flags), *(Polygon(ring).exterior.buffer(2) for ring in outline)])
    ground = _contours(terrain, paper, taken, width, height, text)
    return Drawing(width, height, (*ground, *marks, *_scale_bar(scale, width, height, text), *_north(width, text)))


# ---- positions along a ring


def point_at(ring: Ring, at_ft: float) -> Point:
    at = at_ft % ring.length_ft
    side = max(0, int(np.searchsorted(ring.corner_ft, at, side="right")) - 1)
    ends = [*ring.corner_ft[1:], ring.length_ft]
    start, end = ring.corners[side], ring.corners[(side + 1) % len(ring.corners)]
    length = ends[side] - ring.corner_ft[side]
    share = min(1.0, (at - ring.corner_ft[side]) / length) if length > 0 else 0.0
    return start[0] + share * (end[0] - start[0]), start[1] + share * (end[1] - start[1])


def points_between(ring: Ring, from_ft: float, to_ft: float) -> list[Point]:
    length = to_ft - from_ft
    passed = sorted(
        gap for corner in ring.corner_ft if 0.05 < (gap := (corner - from_ft) % ring.length_ft) < length - 0.05
    )
    return [point_at(ring, from_ft + gap) for gap in (0.0, *passed, length)]


def _flat(plane: SitePlane, points: Sequence[Point]) -> np.ndarray:
    x, y = plane.to_plane(np.array([p[0] for p in points]), np.array([p[1] for p in points]))
    return np.column_stack([x, y])


# ---- pieces of the drawing


def _contours(
    terrain: dict[str, Any], paper: Any, taken: BaseGeometry, width: float, height: float, text: float
) -> list[Mark]:
    frame = box(0, 0, width, height)
    lines: list[Mark] = []
    labels: list[Text] = []
    for contour in terrain["contours"]:
        points = paper([(p[0], p[1]) for p in contour["line"]])
        inside = LineString(points).intersection(frame)
        for part in getattr(inside, "geoms", [inside]):
            if part.geom_type != "LineString" or part.length < 1.5 * text:
                continue
            thin = tuple((round(x, 1), round(y, 1)) for x, y in part.simplify(0.4).coords)
            lines.append(Stroke(thin, SOFT if contour["index"] else FAINT, 0.06 * text if contour["index"] else 0.4))
            if contour["index"] and part.length > 16 * text:
                labels += _contour_label(part, f"{contour['ft']:g}", taken, frame, text)
    limit = [_inward(at, width, height) for at in paper([(p[0], p[1]) for p in terrain["corners"]])]
    lines.append(Stroke(tuple(limit), FAINT, 0.6, dash=(1, 3), closed=True))
    return [*lines, *labels]


def _inward(at: Point, width: float, height: float) -> Point:
    """The edge of the ground data, brought back onto the sheet where it lies outside."""
    return min(max(at[0], 0.0), width), min(max(at[1], 0.0), height)


def _contour_label(line: LineString, words: str, taken: BaseGeometry, frame: Polygon, text: float) -> Iterator[Text]:
    for share in (0.5, 0.35, 0.65, 0.2, 0.8):
        at, ahead = line.interpolate(share, normalized=True), line.interpolate(share * line.length + text)
        room = at.buffer(1.5 * text)
        if room.intersects(taken) or not frame.contains(room):
            continue
        angle = math.degrees(math.atan2(ahead.y - at.y, ahead.x - at.x))
        yield Text((at.x, at.y), words, 0.8 * text, MUTED, _upright(angle), backed=True)
        return


def _fence(line: list[Point], outward: int, scale: float, text: float) -> list[Mark]:
    """The run, a tick across it every few posts, and hachures down the slope on its outer side."""
    k = text / 8
    marks: list[Mark] = [Stroke(tuple(line), ORANGE, 2.2 * k)]
    whole = LineString(line)
    step = _tick_step(scale, 7 * k)
    for number in range(int(whole.length / step)):
        at = (number + 0.5) * step
        for shift, reach in ((0.0, 8.0 * k), (step / 2, 5.5 * k)):
            foot, off = _foot(whole, at + shift, outward)
            marks.append(Stroke((_step(foot, off, 3.6 * k), _step(foot, off, 3.6 * k + reach)), INK, 0.45 * k))
        foot, off = _foot(whole, at, outward)
        marks.append(Stroke((_step(foot, off, -2.6 * k), _step(foot, off, 2.6 * k)), ORANGE, 1.0 * k))
    return marks


def _foot(line: LineString, at: float, outward: int) -> tuple[Point, Point]:
    """A place on the line and the direction that leads off the site there."""
    at = min(at, line.length)
    here, behind, ahead = (line.interpolate(min(max(a, 0), line.length)) for a in (at, at - 0.3, at + 0.3))
    dx, dy = ahead.x - behind.x, ahead.y - behind.y
    length = math.hypot(dx, dy) or 1.0
    # Paper counts y downward, so the left hand of a clockwise line, which is off the site, is (dy, -dx).
    return (here.x, here.y), (dy / length * outward, -dx / length * outward)


def _step(at: Point, direction: Point, distance: float) -> Point:
    return round(at[0] + direction[0] * distance, 2), round(at[1] + direction[1] * distance, 2)


def _tick_step(scale: float, least: float) -> float:
    """Ticks stand for posts six feet apart, thinned out to every second, fifth or tenth when they would touch."""
    post = 6 * 0.3048 * scale
    return next((post * every for every in (1, 2, 5, 10, 20) if post * every >= least), least)


def _flags(
    runs: list[tuple[Stretch, list[Point]]],
    outline: list[list[Point]],
    drops: list[Point],
    width: float,
    height: float,
    text: float,
) -> list[Flag]:
    """One flag a run, on the straightest part of it, where it covers no other flag, run or mark."""
    frame = box(0, 0, width, height).buffer(-2)
    corner = box(width - 3.6 * text, 0, width, 5.6 * text)  # the north arrow stands there
    foot = box(0, height - 3.4 * text, width * 0.36, height)  # and the scale bar here
    busy: list[BaseGeometry] = [corner, foot, *(Polygon(ring).exterior.buffer(0.5) for ring in outline)]
    busy += [LineString([at, _step(at, (0, -1), 1)]).buffer(0.8 * text) for at in drops]
    busy += [LineString(line).buffer(0.45 * text) for _, line in runs]
    placed: list[Flag] = []
    longest_first = sorted(range(len(runs)), key=lambda index: -LineString(runs[index][1]).length)
    for index in longest_first:
        stretch, line = runs[index]
        ring = Polygon(outline[stretch.ring])
        wide = f"{stretch.listed_ft:,}'"
        best: tuple[float, Flag] | None = None
        for penalty, flag in _places(line, str(index + 1), wide, text, ring, is_hole=stretch.ring > 0):
            shape = flag.outline()
            covered = MultiPolygon([]).union(unary_union(busy)).intersection(shape).area / shape.area
            cost = penalty + 4 * covered + (0 if frame.contains(shape) else 3)
            if best is None or cost < best[0]:
                best = cost, flag
        assert best is not None
        placed.append(best[1])
        busy.append(best[1].outline().buffer(1))
    return placed


def _places(
    line: list[Point], number: str, words: str, text: float, ring: Polygon, *, is_hole: bool
) -> Iterator[tuple[float, Flag]]:
    """Places to try, each with what it costs to prefer another: the middle of the longest side comes first."""
    sides = sorted(pairwise(line), key=lambda side: -math.dist(*side))
    longest = math.dist(*sides[0]) or 1.0
    for start, end in sides[:4]:
        length = math.dist(start, end)
        angle = math.degrees(math.atan2(end[1] - start[1], end[0] - start[0]))
        across = (math.sin(math.radians(angle)), -math.cos(math.radians(angle)))
        for share, off_middle in ((0.5, 0.0), (0.3, 0.1), (0.7, 0.1), (0.1, 0.2), (0.9, 0.2)):
            on_line = start[0] + share * (end[0] - start[0]), start[1] + share * (end[1] - start[1])
            for side in (-1, 1):
                for distance in (1.5, 2.6, 3.7):
                    at = _step(on_line, across, side * distance * text)
                    flag = Flag(at, number, words, text, _upright(angle), on_line if distance > 2 else None)
                    on_hachures = ring.contains(ShapePoint(at)) == is_hole  # they stand on the side off the site
                    penalty = off_middle + 0.25 * on_hachures + 0.3 * (1 - length / longest) + 0.15 * (distance - 1.5)
                    yield penalty, flag
                    yield penalty + 0.8, replace(flag, words="")


def _upright(angle: float) -> float:
    turned = (angle + 180) % 360 - 180
    return turned - 180 if turned > 90 else turned + 180 if turned <= -90 else turned


def _drop(at: Point, text: float) -> Stroke:
    """A small triangle where water gathers."""
    k = text / 8
    return Stroke(
        (_step(at, (0, -1), 4.5 * k), _step(at, (4, 2.5), k), _step(at, (-4, 2.5), k)), INK, 0.9 * k, (), True, PAPER
    )


def _scale_bar(scale: float, width: float, height: float, text: float) -> list[Mark]:
    per_foot = 0.3048 * scale
    length = next((step for step in (1000, 500, 200, 100, 50, 20) if step * per_foot <= width * 0.24), 10)
    left, bottom, reach, tall = 1.75 * text, height - 1.6 * text, length * per_foot, 0.4 * text
    half = reach / 2

    def bar(start: float, end: float, fill: str) -> Stroke:
        corners = ((start, bottom), (end, bottom), (end, bottom + tall), (start, bottom + tall))
        return Stroke(corners, INK, 0.5, (), True, fill)

    back = ((0.0, height - 3.4 * text), (left + reach + 2.2 * text, height - 3.4 * text))
    return [
        Stroke((*back, (back[1][0], height), (0.0, height)), PAPER, 0.1, (), True, PAPER),
        bar(left, left + half, INK),
        bar(left + half, left + reach, PAPER),
        Text((left, bottom - 0.7 * text), "0", 0.85 * text),
        Text((left + reach, bottom - 0.7 * text), f"{length} ft", 0.85 * text),
    ]


def _north(width: float, text: float) -> list[Mark]:
    k = text / 8
    x, top = width - 18 * k, 12 * k
    needle = ((x, top), (x + 5 * k, top + 17 * k), (x, top + 13 * k), (x - 5 * k, top + 17 * k))
    return [
        Stroke(needle, INK, 0.7 * k, (), True, PAPER),
        Stroke((needle[0], needle[2], needle[3]), INK, 0.4 * k, (), True, INK),
        Text((x, top + 23 * k), "N", 1.1 * text, bold=True),
    ]


# ---- on paper


def _wide(words: str, size: float) -> float:
    """Width of a label in Barlow Condensed with tabular figures, near enough to box it."""
    narrow = {"'": 0.16, ",": 0.2, ".": 0.21, " ": 0.2, "+": 0.44}
    return size * sum(narrow.get(letter, 0.475) for letter in words)


def to_svg(drawing: Drawing, title: str) -> str:
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {drawing.width:g} {drawing.height:g}" role="img" '
        f'aria-label="{html.escape(title, quote=True)}" font-family="\'Barlow Condensed\', sans-serif" '
        'text-anchor="middle" style="font-variant-numeric: tabular-nums">'
    ]
    for mark in drawing.marks:
        match mark:
            case Stroke():
                parts.append(_svg_stroke(mark))
            case Text():
                parts.append(_svg_text(mark))
            case Flag():
                parts.append(_svg_flag(mark))
    parts.append("</svg>")
    return "".join(parts)


def _svg_stroke(mark: Stroke) -> str:
    path = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in mark.points) + ("Z" if mark.closed else "")
    dash = f' stroke-dasharray="{" ".join(f"{d:g}" for d in mark.dash)}"' if mark.dash else ""
    return (
        f'<path d="{path}" fill="{mark.fill or "none"}" stroke="{mark.color}" stroke-width="{mark.width:.3g}"'
        f'{dash} stroke-linejoin="round"/>'
    )


def _svg_text(mark: Text) -> str:
    x, y = mark.at
    back = ""
    if mark.backed:
        wide = _wide(mark.words, mark.size) + 2
        back = _svg_box(-wide / 2, -mark.size / 2, wide, mark.size, PAPER)
    return (
        f'<g transform="translate({x:.1f} {y:.1f}) rotate({mark.turned_deg:.1f})">{back}'
        f'<text y="{0.35 * mark.size:.1f}" font-size="{mark.size:.3g}" font-weight="{600 if mark.bold else 500}" '
        f'fill="{mark.color}">{html.escape(mark.words)}</text></g>'
    )


def _svg_box(x: float, y: float, wide: float, tall: float, fill: str, edge: str = "") -> str:
    line = f' stroke="{edge}"' if edge else ""
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{wide:.1f}" height="{tall:.1f}" fill="{fill}"{line}/>'


def _svg_flag(mark: Flag) -> str:
    x, y = mark.at
    left, top = -(mark.number_wide + mark.words_wide) / 2, -mark.tall / 2
    down = f"{0.35 * mark.size:.1f}"
    parts = [
        f'<g transform="translate({x:.1f} {y:.1f}) rotate({mark.turned_deg:.1f})" font-size="{mark.size:.3g}" '
        'font-weight="600">',
        _svg_box(left, top, mark.number_wide, mark.tall, ORANGE, ORANGE),
        f'<text x="{left + mark.number_wide / 2:.1f}" y="{down}" fill="{INK}">{mark.number}</text>',
    ]
    if mark.words:
        start = left + mark.number_wide
        parts.append(_svg_box(start, top, mark.words_wide, mark.tall, PAPER, ORANGE))
        middle = f"{start + mark.words_wide / 2:.1f}"
        parts.append(f'<text x="{middle}" y="{down}" fill="{INK}">{html.escape(mark.words)}</text>')
    return "".join([*parts, "</g>"])


def to_canvas(drawing: Drawing, canvas: Canvas, fonts: tuple[str, str]) -> None:
    """Put the drawing on a PDF page. PDF counts upward from the bottom, the drawing downward from the top."""
    canvas.saveState()
    clip = canvas.beginPath()
    clip.rect(0, 0, drawing.width, drawing.height)
    canvas.clipPath(clip, stroke=0, fill=0)
    canvas.setLineJoin(1)
    for mark in drawing.marks:
        if isinstance(mark, Stroke):
            _pdf_stroke(mark, canvas, drawing.height)
            continue
        canvas.saveState()
        canvas.translate(mark.at[0], drawing.height - mark.at[1])
        canvas.rotate(-mark.turned_deg)
        if isinstance(mark, Text):
            if mark.backed:
                wide = _wide(mark.words, mark.size) + 2
                _pdf_box(canvas, -wide / 2, -mark.size / 2, wide, mark.size, PAPER)
            _pdf_words(canvas, 0, mark.words, fonts[1] if mark.bold else fonts[0], mark.size, mark.color)
        else:
            left, low = -(mark.number_wide + mark.words_wide) / 2, -mark.tall / 2
            _pdf_box(canvas, left, low, mark.number_wide, mark.tall, ORANGE, ORANGE)
            _pdf_words(canvas, left + mark.number_wide / 2, mark.number, fonts[1], mark.size, INK)
            if mark.words:
                start = left + mark.number_wide
                _pdf_box(canvas, start, low, mark.words_wide, mark.tall, PAPER, ORANGE)
                _pdf_words(canvas, start + mark.words_wide / 2, mark.words, fonts[1], mark.size, INK)
        canvas.restoreState()
    canvas.restoreState()


def _pdf_stroke(mark: Stroke, canvas: Canvas, height: float) -> None:
    path = canvas.beginPath()
    for number, (x, y) in enumerate(mark.points):
        (path.lineTo if number else path.moveTo)(x, height - y)
    if mark.closed:
        path.close()
    canvas.setStrokeColor(mark.color)
    canvas.setLineWidth(mark.width)
    canvas.setDash(list(mark.dash))
    if mark.fill:
        canvas.setFillColor(mark.fill)
    canvas.drawPath(path, stroke=1, fill=1 if mark.fill else 0)


def _pdf_box(canvas: Canvas, x: float, y: float, wide: float, tall: float, fill: str, edge: str = "") -> None:
    canvas.setFillColor(fill)
    if edge:
        canvas.setStrokeColor(edge)
        canvas.setLineWidth(0.7)
        canvas.setDash([])
    canvas.rect(x, y, wide, tall, stroke=1 if edge else 0, fill=1)


def _pdf_words(canvas: Canvas, x: float, words: str, font: str, size: float, color: str) -> None:
    canvas.setFillColor(color)
    canvas.setFont(font, size)
    canvas.drawCentredString(x, -0.35 * size, words)
