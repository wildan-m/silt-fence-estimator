"""Runs every reported site and collects the figures of the accuracy report, in feet."""

import math
import os
import statistics
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace

import numpy as np
from pyproj import Proj

from silt_fence_estimator.accuracy.compare import Score, measure_control, outline_of, score_control, turned_round_m
from silt_fence_estimator.accuracy.control import ControlSite, reported_control_sites
from silt_fence_estimator.accuracy.disturb import CONDITIONS
from silt_fence_estimator.accuracy.notes import NOTES, ONLY_UNDECIDED
from silt_fence_estimator.accuracy.real import REPORTED, RealSite, ground_index
from silt_fence_estimator.accuracy.second import second_opinion
from silt_fence_estimator.method.boundary import Boundary, check
from silt_fence_estimator.method.ground import Ground, ground_from_geotiff
from silt_fence_estimator.method.measure import Measurement, measure
from silt_fence_estimator.method.plane import SitePlane, geodesic_m
from silt_fence_estimator.method.runs import Decision, MeasuredStretch
from silt_fence_estimator.sources.usgs import utm_zone_epsg
from silt_fence_estimator.units import feet, whole_feet

DRAWS = 3
CONFIDENCE_BANDS = ((0.5, 0.7), (0.7, 0.9), (0.9, 0.97), (0.97, 1.0001))
SECOND_SCORED_ON = ("clean", "noise")
MOVED_M = 1.5  # halfway between the one and the two meters that USGS heights and map coordinates lie apart
MOVES = 8


@dataclass(frozen=True)
class ControlRow:
    key: str
    name: str
    known_ft: int
    measured_ft: int
    undecided_ft: int
    missed_ft: int
    extra_ft: int
    outline_ft: int
    note: str

    @property
    def difference_ft(self) -> int:
        return self.measured_ft - self.known_ft

    @property
    def percent(self) -> float | None:
        return round(100 * self.difference_ft / self.known_ft, 1) if self.known_ft else None


@dataclass(frozen=True)
class RealRow:
    key: str
    name: str
    surveyed: str
    second_ft: int
    measured_ft: int
    undecided_ft: int
    both_ft: int  # both methods call these feet fence
    outline_ft: int
    water_fenced: int  # percent of the site's own runoff that crosses the line inside a fence run
    water_undecided: int
    note: str

    @property
    def difference_ft(self) -> int:
        return self.measured_ft - self.second_ft

    @property
    def percent(self) -> float | None:
        return round(100 * self.difference_ft / self.second_ft, 1) if self.second_ft else None


@dataclass(frozen=True)
class MovedRow:
    """One site on real ground, measured again with its whole outline a little to one side, once for every side."""

    key: str
    name: str
    drawn_ft: int
    moved_ft: tuple[int, ...]
    undecided_ft: tuple[int, ...]
    turned_ft: int  # fence for one position of the line and no fence for the other, mean of the moves

    @property
    def changes(self) -> list[float]:
        """Percent of the total as drawn, one for every move."""
        return [100 * (moved - self.drawn_ft) / self.drawn_ft for moved in self.moved_ft]

    @property
    def largest_percent(self) -> float:
        return round(max(self.changes, key=lambda change: abs(change)), 1)


@dataclass(frozen=True)
class SecondRow:
    key: str
    name: str
    condition: str
    known_ft: int
    second_ft: int
    missed_ft: int
    extra_ft: int


@dataclass(frozen=True)
class ConfidenceRow:
    band: str
    feet: int
    right_percent: float | None


@dataclass(frozen=True)
class ProjectionRow:
    latitude: int
    side_ft: int
    plane_ppm: float  # difference between the site plane and the ellipsoid, millionths
    grid_ppm: float  # the same for the raster's own UTM grid
    bow_in: float  # inches between a side drawn straight in degrees and one drawn straight on the plane


@dataclass(frozen=True)
class Report:
    control: dict[str, list[ControlRow]]
    real: list[RealRow]
    moved: list[MovedRow]
    second: list[SecondRow]
    confidence: list[ConfidenceRow]
    projection: list[ProjectionRow]

    @property
    def moved_changes(self) -> tuple[float, float]:
        """How much a total changes when its outline is moved: in the middle of all cases, and at most. Percent."""
        sizes = [abs(change) for row in self.moved for change in row.changes]
        return round(statistics.median(sizes), 1), round(max(sizes), 1)

    def as_json(self) -> dict[str, object]:
        def with_difference(row: ControlRow | RealRow) -> dict[str, object]:
            return {**asdict(row), "difference_ft": row.difference_ft, "percent": row.percent}

        return {
            "draws": DRAWS,
            "control": {condition: [with_difference(row) for row in rows] for condition, rows in self.control.items()},
            "real": [with_difference(row) for row in self.real],
            "moved_by_ft": _ft(MOVED_M),
            "moved_changes": self.moved_changes,
            "moved": [{**asdict(row), "largest_percent": row.largest_percent} for row in self.moved],
            "second": [asdict(row) for row in self.second],
            "confidence": [asdict(row) for row in self.confidence],
            "projection": [asdict(row) for row in self.projection],
        }


def _ft(length_m: float) -> int:
    return whole_feet(feet(length_m))


# ---- one job each, so that they can run side by side. Sites travel by key.

Votes = list[tuple[int, float, float]]  # confidence band, meters, meters that were right


def _control_job(job: tuple[str, str, int]) -> tuple[Score, Votes, float | None, float, float]:
    key, condition, draw = job
    site = _control_site(key)
    measurement, ground = measure_control(site, condition, draw)
    score = score_control(site, measurement)
    votes = _confidence_votes(site, measurement)
    if condition not in SECOND_SCORED_ON or draw:
        return score, votes, None, 0.0, 0.0
    stations = measurement.stations
    says = second_opinion(outline_of(site), ground, stations).leaves
    known = _known_at(site, measurement)
    covers = stations.covers_m
    return (
        score,
        votes,
        float(covers[says].sum()),
        float(covers[known & ~says].sum()),
        float(covers[~known & says].sum()),
    )


def _control_site(key: str) -> ControlSite:
    return next(site for site in reported_control_sites() if site.key == key)


def _known_at(site: ControlSite, measurement: Measurement) -> np.ndarray:
    stations = measurement.stations
    known = np.zeros(len(stations.at_m), dtype=bool)
    for stretch in site.leaves:
        known |= _within(measurement, stretch.ring, stretch.from_m, stretch.to_m)
    return known


def _within(measurement: Measurement, ring: int, from_m: float, to_m: float) -> np.ndarray:
    stations, length = measurement.stations, measurement.lines[ring].length_m
    at = stations.at_m
    return np.asarray((stations.ring == ring) & (((at >= from_m) & (at < to_m)) | (at < to_m - length)))


def _confidence_votes(site: ControlSite, measurement: Measurement) -> Votes:
    known, votes = _known_at(site, measurement), []
    for stretch in measurement.stretches:
        if stretch.decision is Decision.UNDECIDED:
            continue
        here = _within(measurement, stretch.ring, stretch.from_m, stretch.to_m)
        right = known if stretch.decision is Decision.FENCE else ~known
        band = next((n for n, (low, high) in enumerate(CONFIDENCE_BANDS) if low <= stretch.certainty < high), 0)
        covers = measurement.stations.covers_m
        votes.append((band, float(covers[here].sum()), float(covers[here & right].sum())))
    return votes


def _measured(site: RealSite) -> tuple[Boundary, Ground, Measurement]:
    boundary = check(site.rings_lonlat())
    ground = ground_from_geotiff(site.ground_tiff(), SitePlane.over(boundary.rings))
    return boundary, ground, measure(boundary, ground)


def _real_site(key: str) -> RealSite:
    return next(site for site in REPORTED if site.key == key)


def _moved_job(key: str) -> MovedRow:
    site = _real_site(key)
    drawn = _measured(site)[2]
    moves = []
    for number in range(MOVES):
        way = 2 * math.pi * number / MOVES
        moves.append(_measured(site.moved(MOVED_M * math.cos(way), MOVED_M * math.sin(way)))[2])
    return MovedRow(
        key=key,
        name=site.name,
        drawn_ft=_ft(drawn.total_m(Decision.FENCE)),
        moved_ft=tuple(_ft(moved.total_m(Decision.FENCE)) for moved in moves),
        undecided_ft=tuple(_ft(moved.total_m(Decision.UNDECIDED)) for moved in moves),
        turned_ft=_ft(math.fsum(turned_round_m(drawn, moved) for moved in moves) / MOVES),
    )


def _real_job(key: str) -> RealRow:
    site = _real_site(key)
    boundary, ground, measurement = _measured(site)
    second = second_opinion(boundary, ground, measurement.stations)
    covers = measurement.stations.covers_m
    fenced, undecided = (_decided(measurement, d) for d in (Decision.FENCE, Decision.UNDECIDED))
    water = np.maximum(second.water_m2, 0)
    return RealRow(
        key=site.key,
        name=site.name,
        surveyed=_survey_years(key),
        second_ft=_ft(float(covers[second.leaves].sum())),
        measured_ft=_ft(measurement.total_m(Decision.FENCE)),
        undecided_ft=_ft(measurement.total_m(Decision.UNDECIDED)),
        both_ft=_ft(float(covers[fenced & second.leaves].sum())),
        outline_ft=_ft(measurement.perimeter_m),
        water_fenced=round(100 * float(water[fenced].sum()) / float(water.sum())),
        water_undecided=round(100 * float(water[undecided].sum()) / float(water.sum())),
        note=_note(f"real/{key}", measurement.stretches),
    )


def _decided(measurement: Measurement, decision: Decision) -> np.ndarray:
    chosen = np.zeros(len(measurement.stations.at_m), dtype=bool)
    for stretch in measurement.stretches:
        if stretch.decision is decision:
            chosen |= _within(measurement, stretch.ring, stretch.from_m, stretch.to_m)
    return chosen


def _survey_years(key: str) -> str:
    surveys = ground_index()[key]["surveys"]
    assert isinstance(surveys, list)
    years = sorted({str(survey[field])[:4] for survey in surveys for field in ("surveyed_from", "surveyed_to")})
    return years[0] if len(years) == 1 else f"{years[0]}-{years[-1]}"


def _note(key: str, stretches: Sequence[MeasuredStretch]) -> str:
    """What was left undecided and why, worked out here, and then what a person found out about the rest."""
    reasons: dict[str, float] = {}
    for stretch in stretches:
        if stretch.decision is Decision.UNDECIDED:
            reasons[stretch.why] = reasons.get(stretch.why, 0.0) + stretch.length_m
    parts = [f"{_ft(length)} ft {REASONS[why]}" for why, length in sorted(reasons.items(), key=lambda r: -r[1])]
    undecided = f"Undecided: {', '.join(parts)}." if parts else ""
    return " ".join(part for part in (NOTES.get(key, ""), undecided) if part)


REASONS = {
    "missing": "no data",
    "object": "something stands there",
    "flat": "too flat",
    "uneven": "ground contradicts itself",
}


# ---- the whole report


def build_report(workers: int | None = None) -> Report:
    keys = [site.key for site in reported_control_sites()]
    jobs = [(key, c, draw) for c in CONDITIONS for key in keys for draw in range(1 if c == "clean" else DRAWS)]
    with ProcessPoolExecutor(workers or max(1, (os.cpu_count() or 2) - 1)) as pool:
        control = dict(zip(jobs, pool.map(_control_job, jobs, chunksize=2), strict=True))
        moving = pool.map(_moved_job, [site.key for site in REPORTED])
        real, moved = list(pool.map(_real_job, [site.key for site in REPORTED])), list(moving)
    rows = {
        c: [_control_row(key, c, [r[0] for j, r in control.items() if j[:2] == (key, c)]) for key in keys]
        for c in CONDITIONS
    }
    second = []
    for (key, condition, _), (score, _, said, missed, extra) in control.items():
        if said is not None:
            name = _control_site(key).name
            figures = (_ft(value) for value in (score.known_m, said, missed, extra))
            second.append(SecondRow(key, name, condition, *figures))
    votes = [vote for result in control.values() for vote in result[1]]
    return Report(rows, real, moved, second, _confidence_rows(votes), projection_rows())


def _control_row(key: str, condition: str, scores: list[Score]) -> ControlRow:
    def mean(field: str) -> int:
        return _ft(math.fsum(getattr(score, field) for score in scores) / len(scores))

    row = ControlRow(
        key=key,
        name=_control_site(key).name,
        known_ft=mean("known_m"),
        measured_ft=mean("measured_m"),
        undecided_ft=mean("undecided_m"),
        missed_ft=mean("missed_m"),
        extra_ft=mean("extra_m"),
        outline_ft=mean("perimeter_m"),
        note=NOTES.get(f"{condition}/{key}", ""),
    )
    only_undecided = row.difference_ft < 0 and row.missed_ft + row.extra_ft <= 0.02 * row.known_ft
    return replace(row, note=ONLY_UNDECIDED) if only_undecided and not row.note else row


def _confidence_rows(votes: Votes) -> list[ConfidenceRow]:
    rows = []
    for number, (low, high) in enumerate(CONFIDENCE_BANDS):
        total = math.fsum(length for band, length, _ in votes if band == number)
        right = math.fsum(good for band, _, good in votes if band == number)
        name = f"{low * 100:.0f} to {min(high, 1) * 100:.0f} %"
        rows.append(ConfidenceRow(name, _ft(total), round(100 * right / total, 1) if total else None))
    return rows


def projection_rows() -> list[ProjectionRow]:
    """Lay a square at the edge of the largest allowed site and measure its sides three ways."""
    rows = []
    for latitude in (25, 31, 37, 43, 49):
        for side_m in (300.0, 1219.2):
            lon, lat = -83.0, float(latitude)
            plane = SitePlane(lon, lat)
            half = side_m / 2
            grid = Proj(utm_zone_epsg(lon))
            worst_plane = worst_grid = bow = 0.0
            corners = [(-half, half), (half, half), (half, -half), (-half, -half)]
            lons, lats = plane.to_lonlat(np.array([c[0] for c in corners]), np.array([c[1] for c in corners]))
            points = [(float(a), float(b)) for a, b in zip(lons, lats, strict=True)]
            for n in range(4):
                start, end = points[n], points[(n + 1) % 4]
                true = geodesic_m(start, end)
                on_grid = math.dist(grid(*start), grid(*end))
                middle = plane.to_plane(np.array([(start[0] + end[0]) / 2]), np.array([(start[1] + end[1]) / 2]))
                (ax, ay), (bx, by) = corners[n], corners[(n + 1) % 4]
                worst_plane = max(worst_plane, abs(math.dist((ax, ay), (bx, by)) / true - 1))
                worst_grid = max(worst_grid, abs(on_grid / true - 1))
                bow = max(bow, math.dist((float(middle[0][0]), float(middle[1][0])), ((ax + bx) / 2, (ay + by) / 2)))
            rows.append(
                ProjectionRow(
                    latitude,
                    _ft(side_m),
                    round(worst_plane * 1e6, 3),
                    round(worst_grid * 1e6),
                    round(feet(bow) * 12, 1),
                )
            )
    return rows
