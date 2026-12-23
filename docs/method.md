# How a run is measured

The question at every foot of the outline is the same: does water leave the site here? This page says how the
tool answers it, why each threshold has its value, and where the answer goes wrong. How often it goes wrong is in
[accuracy.md](accuracy.md).

## What counts as leaving

Fixed before any measuring, and the same for the control sites, the second method and the desk:

- Water **leaves** where the ground just inside the line falls toward it and the flow meets the line at 10 degrees
  or more.
- Below 10 degrees water **runs along** the line. A fence there would lead the water, not hold it. At 10 degrees,
  a yard of line takes the water of six inches of slope; below that it takes next to nothing.
- Where the ground falls toward the inside, water **enters**. The Tennessee handbook quoted below warns that fence
  on that side only holds up water running onto the site.
- Ground that falls less than 0.6 percent in every direction is **flat**, and the answer is "cannot tell". USGS
  lets neighboring heights on a smooth surface differ by 6 cm. Over the 10 m that the narrowest reading spans,
  that is 0.6 percent: a smaller fall may not be there at all.

## The steps

1. **Outline.** GeoJSON or KML in WGS 84, or drawn on the map. An outline that is open, crosses itself, is under
   2,500 sq ft or over 4,000 ft across is refused, and the refusal says what is wrong and where. The ground data
   has one height per square meter, so a smaller site cannot be settled; a larger one should be split.
2. **Plane.** The maths is done on a transverse Mercator plane centered on the site, with a scale of one there.
   Lengths are never taken from it: they are geodesic, on the WGS 84 ellipsoid. The largest difference between the
   two on the largest allowed site is 0.005 parts per million; the table is in [accuracy.md](accuracy.md).
3. **Ground.** The 1 m elevation raster. Nothing is filled in. Cells without a value stay without one, and cells
   that hold a tree, a building or a pit are set aside (see below).
4. **Stations.** One about every meter along each side, never on a corner, each with the direction that leads off
   the site.
5. **Slope at a station.** A flat sheet is laid through the cells around the station, weighted toward the middle
   and leaning away from cells far off the sheet. Its tilt gives the fall outward and the fall along the line. That
   is done over 5, 7, 10 and 14 m, and the widest reading that no narrower one contradicts is kept: wide readings
   are steady, narrow ones do not cut across a creek.
6. **Two sides apart.** Where the ground inside and the ground outside clearly do not lie on one sheet, each side
   is read on its own, and the inside decides. When the inside is close to level the outside decides. That is what
   a creek, a ditch, a crest or the edge of a bank on the line looks like.
7. **Room.** How far the slope is from the 10 degree rule, counted in standard errors. Above zero water leaves,
   below zero it does not, near zero either could be true.
8. **Runs.** Stations flip where the ground is close to the rule, so they are joined, by the rule below.
9. **Gathering places.** Water is sent over the whole raster, cell by cell, to find how much of the site drains to
   each run and where a lot of it crosses in a few feet. For a run that is the most that leaves over any part of it:
   a stream that swings across the line counts once, and water that comes in at one end takes nothing off the other.

## The joining rule

Every way of cutting a ring into fence, no fence and undecided has a price, and the cheapest is taken.

| What | Costs |
| --- | --- |
| A meter given an answer its station speaks against | the room of the station, at most 3 |
| A change between fence and no fence | 7.5 |
| A change into or out of undecided | 4 |
| An undecided meter | 0.1, and half of the room above 1 |
| A meter with no ground to read, given an answer | 3 |
| A flat meter, given an answer | 1 |

In plain words: a clear stretch of the other answer stays a run of its own from 5 m (16 ft) on, because two changes
at 7.5 cost as much as five clear meters. A doubtful one has to be longer. A gap of two meters in the data is read
across, one of three or more is left open.

Nothing disappears in the joining. A run says how many of its feet were read otherwise and how many could not be
read, and its confidence goes down with both.

## Undecided ground

There are three reasons, each found by its own rule and each settled in its own way.

| Reason | Rule | What the estimator does |
| --- | --- | --- |
| No data | More than half the ground on one side of the line, within 5 m, has no value | Look at the place, or wait for newer data |
| Something stands there | More than half is set aside: narrower than 15 m, and rising more than 0.3 m plus half its half-width above the ground around it | Look at a photo or the place, and decide from the ground beside it |
| Flat or uneven | Falls less than 0.6 percent, or the stations contradict each other for longer than a run | Walk the line after rain |

An undecided stretch is drawn as a hollow dashed line, listed with its reason, counted apart from the fence, and
blocks the quote until somebody decides it.

## Why each threshold has its value

The first four are reasoned and were fixed first. The rest were chosen on the tuning set, one at a time, and
[tuning.md](tuning.md) has the table. Of the 34 other values tried there, 28 change the wrong feet by half a
percentage point or less, averaged over the five conditions, so the result does not hang on any one of them. A few do
slightly better on that set. Nearly all of those leave more undecided in return, and a fifth reach of 20 m was left out
because it flattens creeks: 0.7 against 0.5 percent wrong on clean ground.

| Threshold | Value | Why |
| --- | --- | --- |
| Smallest crossing angle | 10 degrees | See above. Part of the definition |
| Flat below | 0.6 % | 6 cm over 10 m, the smooth-surface precision USGS asks of its surveys |
| Station spacing | 1 m | The cell size of the raster. Closer adds nothing |
| Object: step and side slope | 0.3 m, 1 in 2 | Graded earth is not built steeper than 2 to 1, so what is steeper and narrow is not ground |
| Object width | 15 m | Sheds, trailers and tree crowns are narrower, road banks and hills are wider |
| Reach | 5, 7, 10, 14 m | 5 m is the narrowest that holds against 10 cm of noise. Past 14 m a creek disappears |
| Readings agree within | 3 errors | At 2 the wide reading is given up too often and noise decides |
| Error of a slope | 0.6 x roughness / reach, 1.0 for one side alone | Measured by laying sheets on level ground with known noise |
| Roughness | as found on the site, at least 2 cm | Real ground is never smoother than its survey |
| Sides read apart | beyond 3 errors and 3 % | Lower, and rolling ground is taken for creeks |
| Ground needed on each side | half | Less leaves holes unmarked, more marks single trees |
| Prices of the joining rule | see above | At 4 a change, runs break up. At 12, a real run under 26 ft disappears |

## How the figures were kept honest

- The reported sites, their right answers and the levels of noise, holes and spikes were committed first, before
  the method had read any of them. The history of this repository shows it.
- Thresholds were chosen on 13 other control sites and 6 other places on real ground.
- After the thresholds were committed the reported sites were run once, and the figures in
  [accuracy.md](accuracy.md) are the ones that run gave. No threshold has changed since.
- Two things were added after looking at the results. Gathering places, because two sites on real ground have a gully
  that carries much of the water and is narrower than any run. And the table of moved outlines, because it was said
  that the position of the line matters and not how much. Neither changes a run or a figure that was there before.

## Where the method fails

- **A gully narrower than about 16 ft** never becomes a run. It is marked as a gathering place when a quarter acre
  or more drains through 20 ft of line, and that has to be read by a person.
- **Lines that follow the fall.** Near 10 degrees a small error in the ground decides, and so does the exact angle
  the line was drawn at. Runs there have a lower confidence, and it is earned: see the table in accuracy.md.
- **Flat land.** On the Coastal Plain most of an outline can come out undecided. That is the answer the data
  allows. A crew with a level does better.
- **Noise the method does not know about.** With 10 cm of noise, 2 to 3 percent of the feet are wrong without
  being marked. Undecided catches lost ground, not ground that is there and slightly false.
- **Water surfaces.** USGS flattens them, so a line across a pond is undecided along its whole width.
- **The age of the survey.** Ground graded after the survey date is not in the data. The survey years are on the
  plan and on the quote.
- **Position.** USGS elevation is on NAD 83 and outlines are on WGS 84. In the lower 48 states the two are one to
  two meters apart, no shift is applied, and the outline itself is rarely better. On a steep bank that is enough to
  put the line on the wrong side of an edge. [accuracy.md](accuracy.md) has what 5 ft to one side do to every total.
- **Water from above the site** is not counted in the area that drains to a run.

## The design rule

The desk warns, and does not refuse, when more ground drains to a run than the rule for silt fence allows. The rule
is read from the Erosion Prevention and Sediment Control Handbook of the Tennessee Department of Environment and
Conservation, section 4.4.10, revision 2, January 2026
([PDF](https://www.tn.gov/content/dam/tn/environment/water/stormwater/epsc-handbook/dwr-npdes-sop-g-16-erosion-prevention-sediment-control-handbook-01092026-4.4.10-silt-fence-and-assoc-variants.pdf)):

> For fences without backing, the drainage area should not exceed one-quarter acre per 100 feet of fence [...] When
> using backing, the allowable drainage area increases to one acre per 150 feet of fence.

The Environmental Protection Agency gives the same order of size in its fact sheet on silt fences,
EPA-832-F-21-028AA, December 2021 ([PDF](https://www.epa.gov/system/files/documents/2021-11/bmp-silt-fences.pdf)):
"The drainage area above any fence should usually not exceed a quarter of an acre."

Other states set other limits. Both areas can be changed on the Prices page. The handbook also says that silt fence
is for water that comes as a sheet, not as a stream, which is why gathering places are marked.

## Sources of the method

- Setting trees and buildings aside by shaving the surface at growing widths: Zhang and others (2003), Pingel,
  Clarke and McBride (2013).
- Leaning away from outliers: Tukey's biweight. Widest reading that agrees with all narrower ones: Lepski (1990).
- Cheapest cut of a closed ring: dynamic programming, Viterbi (1967).
- Filling hollows: Barnes, Lehman and Mulla (2014). Sharing water between two neighbors: Tarboton (1997).
