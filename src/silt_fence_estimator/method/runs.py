"""From single stations to runs a crew could build.

Stations flip back and forth where the ground is close to a rule. To join them, every way of cutting a ring into
fence, no fence and undecided is given a price, and the cheapest one is taken:

* a metre called fence although water does not leave there costs its certainty, up to `most_certainty`, and the
  other way round;
* going from fence to no fence, or back, costs `change_costs`; going into or out of undecided costs
  `doubt_change_costs`;
* an undecided metre costs little where the station itself was unsure, and more the clearer the station was;
* a metre of lost ground called anything but undecided costs `most_certainty`, a flat one `flat_costs`.

So a clear stretch of the other answer survives from `shortest_clear_run_m` on, and a doubtful one has to be
longer. Joining never hides anything: a run remembers how many metres in it were read differently, and how many
of those could not be read at all.
"""

import math
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise

import numpy as np

from silt_fence_estimator.method.decide import Verdict, Way, Why
from silt_fence_estimator.method.plane import Array
from silt_fence_estimator.method.rules import RULES, Rules
from silt_fence_estimator.method.stations import RingLine, Stations


class Decision(StrEnum):
    FENCE = "fence"
    NONE = "none"
    UNDECIDED = "undecided"


ORDER = (Decision.NONE, Decision.FENCE, Decision.UNDECIDED)
DECISION_FOR = {
    Way.LEAVES: Decision.FENCE,
    Way.ENTERS: Decision.NONE,
    Way.ALONG: Decision.NONE,
    Way.UNKNOWN: Decision.UNDECIDED,
}


@dataclass(frozen=True)
class MeasuredStretch:
    """A stretch of one ring with one answer. `to_m` passes the ring's length when it runs over the first corner."""

    ring: int
    from_m: float
    to_m: float
    decision: Decision
    way: Way
    why: Why
    falls_out: float  # mean fall off the site, metres per metre
    falls_along: float  # mean fall along the line, clockwise
    certainty: float  # mean chance, metre by metre, that this answer is the right one
    read_otherwise_m: float
    unread_inside_m: float  # the part of that which could not be read at all
    above_m: float  # height of what stands there, when that is the reason

    @property
    def length_m(self) -> float:
        return self.to_m - self.from_m


def join(
    line: RingLine, stations: Stations, verdict: Verdict, above: Array, rules: Rules = RULES
) -> list[MeasuredStretch]:
    """The stretches of one ring, clockwise from the first corner. Together they cover the ring exactly."""
    here = np.flatnonzero(stations.ring == line.number)
    covers = stations.covers_m[here]
    way, why = verdict.way[here], verdict.why[here]
    chosen = cheapest_reading(price_list(way, why, verdict.room[here], covers, rules), rules)

    stretches = []
    for start, count in _segments(chosen):
        members = (start + np.arange(count)) % len(here)
        decision = ORDER[chosen[start]]
        for part in _split_by_reason(decision, way[members], why[members], covers[members], rules):
            stretches.append(_describe(line, here[members[part]], decision, stations, verdict, above))
    stretches.sort(key=lambda stretch: stretch.from_m)
    return stretches


def price_list(way: np.ndarray, why: np.ndarray, room: Array, covers: Array, rules: Rules) -> Array:
    """What each answer costs at each station: no fence, fence, undecided."""
    sure = np.clip(room, -rules.most_certainty, rules.most_certainty)
    prices = np.stack(
        [
            np.maximum(sure, 0),
            np.maximum(-sure, 0),
            rules.doubt_costs + rules.doubt_spares * np.maximum(np.abs(sure) - 1, 0),
        ],
        axis=1,
    )
    unknown = way == Way.UNKNOWN
    prices[unknown] = (rules.most_certainty, rules.most_certainty, 0.0)
    prices[unknown & (why == Why.FLAT)] = (rules.flat_costs, rules.flat_costs, 0.0)
    return np.asarray(np.round(prices * covers[:, None], 6))


def cheapest_reading(prices: Array, rules: Rules) -> np.ndarray:
    """The cheapest answer for a closed ring (Viterbi's method, tried once for each answer at the first station)."""
    change, doubt = rules.change_costs, rules.doubt_change_costs
    between = ((0.0, change, doubt), (change, 0.0, doubt), (doubt, doubt, 0.0))
    rows: list[list[float]] = prices.tolist()
    best_total, best = math.inf, [0] * len(rows)
    for first in range(3):
        totals = [rows[0][first] if answer == first else math.inf for answer in range(3)]
        came_from: list[tuple[int, int, int]] = []
        for row in rows[1:]:
            step = [min(range(3), key=lambda old: (totals[old] + between[old][new], old != new)) for new in range(3)]
            totals = [totals[old] + between[old][new] + row[new] for new, old in enumerate(step)]
            came_from.append((step[0], step[1], step[2]))
        ends = [totals[answer] + between[answer][first] for answer in range(3)]
        last = min(range(3), key=lambda answer: ends[answer])
        if ends[last] < best_total - 1e-9:
            path = [last]
            for step_back in reversed(came_from):
                path.append(step_back[path[-1]])
            best_total, best = ends[last], path[::-1]
    return np.array(best)


def _segments(labels: np.ndarray) -> list[tuple[int, int]]:
    """Start and number of stations of every run of equal labels on a closed ring."""
    count = len(labels)
    starts = [i for i in range(count) if labels[i] != labels[i - 1]]
    if not starts:
        return [(0, count)]
    return [(start, (starts[(n + 1) % len(starts)] - start) % count or count) for n, start in enumerate(starts)]


def _split_by_reason(
    decision: Decision, way: np.ndarray, why: np.ndarray, covers: Array, rules: Rules
) -> list[np.ndarray]:
    """Undecided ground is cut where the reason changes, because each reason is settled in a different way."""
    everything = np.arange(len(way))
    if decision is not Decision.UNDECIDED:
        return [everything]
    reasons = [_kind_of_doubt(_own_answer(decision, a, b)) for a, b in zip(way, why, strict=True)]
    while True:
        cuts = [0, *(i for i in range(1, len(reasons)) if reasons[i] != reasons[i - 1]), len(reasons)]
        parts = [everything[a:b] for a, b in pairwise(cuts)]
        if len(parts) == 1:
            return parts
        lengths = [round(float(covers[part].sum()), 6) for part in parts]
        pick = min(range(len(parts)), key=lambda n: (lengths[n], n))
        if lengths[pick] >= rules.shortest_clear_run_m:
            return parts
        beside = [n for n in (pick - 1, pick + 1) if 0 <= n < len(parts)]
        longest = max(beside, key=lambda n: (lengths[n], -n))
        for index in parts[pick]:
            reasons[index] = reasons[parts[longest][0]]


def _own_answer(decision: Decision, way: Way, why: Why) -> tuple[Way, Why] | None:
    """The reason a station gives for a decision, or nothing when it was joined in against its own answer."""
    if decision is Decision.UNDECIDED:
        return Way.UNKNOWN, why if way is Way.UNKNOWN else Why.UNEVEN
    return (way, why) if DECISION_FOR[way] is decision else None


def _kind_of_doubt(answer: tuple[Way, Why] | None) -> Why:
    """Flat and uneven ground are settled the same way, by looking at it, so they are not cut apart."""
    return answer[1] if answer and answer[1] in (Why.MISSING, Why.OBJECT) else Why.FLAT


FALLBACK = {
    Decision.FENCE: (Way.LEAVES, Why.SLOPE),
    Decision.NONE: (Way.ALONG, Why.SLOPE),
    Decision.UNDECIDED: (Way.UNKNOWN, Why.UNEVEN),
}


def _describe(
    line: RingLine, picked: np.ndarray, decision: Decision, stations: Stations, verdict: Verdict, above: Array
) -> MeasuredStretch:
    covers = stations.covers_m[picked]
    votes: dict[tuple[Way, Why], float] = {}
    for way, why, cover in zip(verdict.way[picked], verdict.why[picked], covers, strict=True):
        answer = _own_answer(decision, way, why)
        if answer:
            votes[answer] = votes.get(answer, 0.0) + float(cover)
    way, why = max(votes, key=lambda answer: (round(votes[answer], 6), answer)) if votes else FALLBACK[decision]
    unread = np.array([one is Way.UNKNOWN for one in verdict.way[picked]])
    agrees = np.array([DECISION_FOR[one] is decision for one in verdict.way[picked]])
    counted = covers * ~unread
    share = counted / counted.sum() if counted.any() else np.zeros(len(covers))
    chance = verdict.leaves_chance[picked]
    right = np.where(unread, 0.5, chance if decision is Decision.FENCE else 1 - chance)
    length = float(covers.sum())
    start = max(0.0, float(stations.at_m[picked[0]] - covers[0] / 2))
    undecided = decision is Decision.UNDECIDED
    return MeasuredStretch(
        ring=line.number,
        from_m=start,
        to_m=start + length,
        decision=decision,
        way=way,
        why=why,
        falls_out=float((share * verdict.falls_out[picked]).sum()),
        falls_along=float((share * verdict.falls_along[picked]).sum()),
        certainty=0.0 if undecided else float((covers * right).sum()) / length,
        read_otherwise_m=0.0 if undecided else float(covers[~agrees].sum()),
        unread_inside_m=0.0 if undecided else float(covers[unread].sum()),
        above_m=float(np.max(above[picked])) if why is Why.OBJECT else 0.0,
    )
