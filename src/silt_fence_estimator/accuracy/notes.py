"""What a person found out about the sites that came out badly. Written after looking at each one.

Keys are `condition/site` for control sites and `real/site` for real ground. No measured figures here: the tables
beside the notes are worked out on every run, and a number typed into a sentence would go stale.
"""

_CLOSE = "close enough to the 10 degree rule for this noise to carry parts of it across"
_PAD = (
    "The pad is dead level. Noise now and then tilts a stretch of it past the flat limit, and it is taken for a fall."
)
_POND = f"The left side of the pond and the right side of the site are met at 15 degrees, {_CLOSE}."
_CREEK = f"The left side is met at 13.5 degrees, {_CLOSE}."
_HILL = (
    "The left side passes just below the hilltop, where the ground is almost level and the direction of the fall "
    "turns quickly, so noise moves both ends of the run there."
)
_CURVE = "The run ends where the curve turns past the rule a few degrees at a time, so noise moves its end."

NOTES: dict[str, str] = {
    "clean/terrace": "The pad is dead level, so undecided is the right answer for all of these feet.",
    "noise/hole": _POND,
    "noise/terrace": _PAD,
    "noise/creek": _CREEK,
    "noise/dome": _HILL,
    "noise/curved": _CURVE,
    "gaps/terrace": "Most of the undecided feet are the level pad, where undecided is the right answer.",
    "spikes/terrace": "Most of the undecided feet are the level pad, where undecided is the right answer.",
    "all/plane-square": "The left side runs straight down the slope. In one draw noise tips part of it past the rule.",
    "all/hole": f"{_POND} The rest is undecided.",
    "all/dome": f"{_HILL} The rest is undecided.",
    "all/terrace": f"{_PAD} Most of the undecided feet are the pad itself, rightly.",
    "all/creek": f"{_CREEK} The rest is undecided.",
    "all/curved": f"{_CURVE} The rest is undecided.",
    "real/ga-oconee": (
        "The feet that differ run almost straight down a bluff, at about half the 10 degrees: the second method counts "
        "the little that slips across. Beside them a gully leaves over the north side with most of the site's water. "
        "It is narrower than the shortest run, so no run covers it. The desk marks it as a place where water gathers."
    ),
    "real/sc-wateree": (
        "Farm ground with about one per cent of fall. The two agree on the west side, where it breaks to a creek. "
        "Elsewhere each calls short pieces that the other does not, and this method leaves the flattest ones open."
    ),
    "real/ga-satilla": (
        "Flatwoods with next to no relief. The routed water crosses wherever a hummock a hand high sends it, and this "
        "method calls short pieces of its own. Neither is worth building on. Walk this line."
    ),
    "real/nc-south-mountains": (
        "Steep ground and short runs. Each run ends a few feet later than the second method puts it, where the fall "
        "turns past the 10 degree rule."
    ),
    "real/tn-plateau": (
        "On the north side the line drops into a small side valley. The second method counts short pieces where water "
        "slips across at a shallow angle, and this method calls that running along the line."
    ),
    "real/sc-sandhills": (
        "On the west side the curve follows the fall at about the 10 degrees of the rule, and the two methods come "
        "down on different sides of it."
    ),
    "real/fl-blackwater": (
        "The east and south sides fall one per cent or less and the readings contradict each other. The second method "
        "answers there regardless. Most of the site's water leaves in one of the undecided stretches."
    ),
    "real/ga-reservoir": (
        "The outline crosses the reservoir. USGS flattens water surfaces, so there is no fall to read. The second "
        "method sends water across it all the same, because its filled surface has to drain somewhere."
    ),
    "real/ga-interstate": (
        "Close in feet, not in water. The ditch beside the interstate leaves near the west corner in a strip narrower "
        "than the shortest run, with a large share of the runoff. The desk marks it as a place where water gathers."
    ),
}

ONLY_UNDECIDED = "Short only by feet that were left undecided."
