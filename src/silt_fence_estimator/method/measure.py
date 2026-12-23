"""The whole measurement: an outline and its ground in, stretches out."""

from collections.abc import Callable
from dataclasses import dataclass

from silt_fence_estimator.method.boundary import Boundary
from silt_fence_estimator.method.decide import Verdict, judge
from silt_fence_estimator.method.flow import crossing, gathered, inside_site, route
from silt_fence_estimator.method.ground import Ground
from silt_fence_estimator.method.plane import Array
from silt_fence_estimator.method.rules import RULES, Rules
from silt_fence_estimator.method.runs import Decision, MeasuredStretch, join
from silt_fence_estimator.method.slopes import Reading, read_slopes
from silt_fence_estimator.method.stations import RingLine, Stations, lay_out

Progress = Callable[[str, float], None]


@dataclass(frozen=True)
class Measurement:
    lines: tuple[RingLine, ...]
    stretches: tuple[MeasuredStretch, ...]
    stations: Stations
    reading: Reading
    verdict: Verdict

    def total_m(self, decision: Decision) -> float:
        return sum(stretch.length_m for stretch in self.stretches if stretch.decision is decision)

    @property
    def perimeter_m(self) -> float:
        return sum(line.length_m for line in self.lines)


def measure(boundary: Boundary, ground: Ground, rules: Rules = RULES, progress: Progress | None = None) -> Measurement:
    """Read the ground along the outline, decide every station, and join the stations into stretches."""

    def tell(step: str, share: float) -> None:
        if progress:
            progress(step, share)

    lines, stations = lay_out(boundary, ground.plane, rules)
    reading = read_slopes(ground, stations, rules, lambda share: tell("reading", share))
    tell("joining", 0.0)
    verdict = judge(reading, rules)
    stretches = [stretch for line in lines for stretch in join(line, stations, verdict, reading.above, rules)]
    tell("joining", 1.0)
    return Measurement(tuple(lines), tuple(stretches), stations, reading, verdict)


def drained_m2(boundary: Boundary, ground: Ground, stations: Stations) -> Array:
    """The area of the site whose water leaves at each station, in square meters. Below zero where it comes back in.

    Only the site's own ground is counted. Water that runs onto the site from above it is not.
    """
    heights = ground.heights.copy()
    heights[ground.set_aside] = float("nan")
    routing = route(heights)
    source = inside_site(ground, boundary).astype(float) * ground.cell_m**2
    return crossing(routing, ground, boundary, stations, gathered(routing, source))
