"""Every threshold of the method in one place. docs/method.md gives the reason for each value."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Rules:
    # ---- what counts as leaving: part of the definition, fixed before any measuring, not tuned
    runs_along_below_deg: float = 10.0
    flat_below: float = 0.006

    # ---- where the ground is read, and how widely
    station_every_m: float = 1.0
    reaches_m: tuple[float, ...] = (5.0, 7.0, 10.0, 14.0)
    reaches_agree_within: float = 3.0

    # ---- what stands on the ground is not ground
    object_width_m: float = 15.0
    object_step_m: float = 0.3
    object_side_slope: float = 0.5
    pit_width_m: float = 5.0

    # ---- how much ground has to be left on each side of the line
    least_ground_share: float = 0.5

    # ---- how far a slope can be trusted: error = factor x roughness / reach
    error_both_sides: float = 0.6
    error_one_side: float = 1.0
    least_roughness_m: float = 0.02

    # ---- when the two sides of the line are read separately
    fold_beyond: float = 3.0
    fold_least: float = 0.03

    # ---- joining stations into runs: what a wrong metre, a change and a doubt cost
    most_certainty: float = 3.0
    change_costs: float = 7.5
    doubt_change_costs: float = 4.0
    doubt_costs: float = 0.1
    doubt_spares: float = 0.5
    flat_costs: float = 1.0

    @property
    def shortest_clear_run_m(self) -> float:
        """The shortest stretch with a fully clear answer that stays a run of its own."""
        return 2 * self.change_costs / self.most_certainty

    @property
    def across(self) -> tuple[float, float]:
        """Cosine and sine of the smallest angle at which water still crosses the line."""
        angle = math.radians(self.runs_along_below_deg)
        return math.cos(angle), math.sin(angle)


RULES = Rules()
