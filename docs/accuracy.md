# Accuracy report

Written by `uv run accuracy`. Do not edit it by hand: CI runs the same command and fails when this file says anything else. How the measuring works, and what each word means, is in [method.md](method.md).

The sites on this page were committed before any threshold was chosen, and no threshold was chosen on them. Thresholds come from a separate set, see [tuning.md](tuning.md). Poor results stay in.

## In short

| Sites | Right answer | Measured | Wrong feet | Undecided |
| --- | --- | --- | --- | --- |
| 12 control sites, clean ground | 8,851 ft | 8,852 ft | 0.0 % of the right answer | 2.8 % of the outline |
| 12 control sites, with noise | 8,851 ft | 8,633 ft | 2.7 % of the right answer | 3.5 % of the outline |
| 12 control sites, with holes in the data | 8,851 ft | 7,770 ft | 0.1 % of the right answer | 15.2 % of the outline |
| 12 control sites, with trees and buildings left in the data | 8,851 ft | 8,412 ft | 0.1 % of the right answer | 7.8 % of the outline |
| 12 control sites, with all three | 8,851 ft | 7,122 ft | 2.3 % of the right answer | 19.1 % of the outline |

On the 10 sites on real ground there is no right answer, only a second opinion. It found 10,350 ft, the tool measured 9,011 ft, and 8,433 ft are the same feet.

Moving an outline on real ground 5 ft to one side changes its total by 2.1 % or less in half of 80 cases, and by 17.0 % at most.

Wrong feet count both ways: fence where water does not leave, and no fence where it does. A total can look right while the run is in the wrong place, so the two are never set off against each other.

## Control sites

Twelve outlines on ground given by a formula, so the right answer follows from geometry. The formulas and the hand-worked answers are in `src/silt_fence_estimator/accuracy/control.py`. A test walks every outline in one-centimeter steps as a second check on the hand-worked figures.

### Clean ground

No disturbance: the formula of the ground, read at 1 m cells.

| Site | Right answer ft | Measured ft | Difference ft | Percent | Undecided ft | Missed ft | Extra ft | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Tilted plane, square to the slope | 394 | 394 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Tilted plane, falling across a corner | 591 | 591 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Ridge that dips to one side | 853 | 853 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Valley draining through one side | 328 | 328 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Saddle, turned against the outline | 603 | 604 | +1 | +0.2 % | 0 | 0 | 0 |  |
| L-shape on a tilted plane | 722 | 722 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Curved frontage, half circle | 363 | 363 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Site with a pond left out of it | 935 | 935 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Pipeline corridor, 600 m by 9 m | 1,969 | 1,969 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Round hill, top near one side | 1,109 | 1,109 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Flat pad above a bank | 328 | 328 | 0 | 0.0 % | 512 | 0 | 0 | The pad is dead level, so undecided is the right answer for all of these feet. |
| Creek on one side, crest on the other | 656 | 656 | 0 | 0.0 % | 0 | 0 | 0 |  |

All twelve: 0.0 % wrong, 2.8 % of the outline undecided.

### With noise

Every cell moved up or down at random, 10 cm RMS. Half the variance changes from cell to cell, half rolls over about 8 m. USGS accepts 10 cm for a whole survey and 6 cm between neighbors on a smooth surface. Each figure is the mean of 3 random draws.

| Site | Right answer ft | Measured ft | Difference ft | Percent | Undecided ft | Missed ft | Extra ft | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Tilted plane, square to the slope | 394 | 394 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Tilted plane, falling across a corner | 591 | 584 | -7 | -1.2 % | 7 | 0 | 0 | Short only by feet that were left undecided. |
| Ridge that dips to one side | 853 | 853 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Valley draining through one side | 328 | 328 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Saddle, turned against the outline | 603 | 607 | +4 | +0.7 % | 0 | 11 | 14 |  |
| L-shape on a tilted plane | 722 | 722 | 0 | 0.0 % | 0 | 0 | 0 |  |
| Curved frontage, half circle | 363 | 353 | -10 | -2.8 % | 12 | 13 | 3 | The run ends where the curve turns past the rule a few degrees at a time, so noise moves its end. |
| Site with a pond left out of it | 935 | 803 | -132 | -14.1 % | 110 | 30 | 0 | The left side of the pond and the right side of the site are met at 15 degrees, close enough to the 10 degree rule for this noise to carry parts of it across. |
| Pipeline corridor, 600 m by 9 m | 1,969 | 1,971 | +2 | +0.1 % | 11 | 0 | 2 |  |
| Round hill, top near one side | 1,109 | 1,064 | -45 | -4.1 % | 45 | 48 | 24 | The left side passes just below the hilltop, where the ground is almost level and the direction of the fall turns quickly, so noise moves both ends of the run there. |
| Flat pad above a bank | 328 | 384 | +56 | +17.1 % | 401 | 0 | 56 | The pad is dead level. Noise now and then tilts a stretch of it past the flat limit, and it is taken for a fall. |
| Creek on one side, crest on the other | 656 | 570 | -86 | -13.1 % | 46 | 42 | 0 | The left side is met at 13.5 degrees, close enough to the 10 degree rule for this noise to carry parts of it across. |

All twelve: 2.7 % wrong, 3.5 % of the outline undecided.

### With holes in the data

Round holes 4 to 14 m across with no value, together 8 % of the ground. Each figure is the mean of 3 random draws.

| Site | Right answer ft | Measured ft | Difference ft | Percent | Undecided ft | Missed ft | Extra ft | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Tilted plane, square to the slope | 394 | 352 | -42 | -10.7 % | 185 | 0 | 0 | Short only by feet that were left undecided. |
| Tilted plane, falling across a corner | 591 | 509 | -82 | -13.9 % | 147 | 0 | 0 | Short only by feet that were left undecided. |
| Ridge that dips to one side | 853 | 726 | -127 | -14.9 % | 163 | 0 | 0 | Short only by feet that were left undecided. |
| Valley draining through one side | 328 | 285 | -43 | -13.1 % | 177 | 0 | 0 | Short only by feet that were left undecided. |
| Saddle, turned against the outline | 603 | 480 | -123 | -20.4 % | 257 | 1 | 1 | Short only by feet that were left undecided. |
| L-shape on a tilted plane | 722 | 670 | -52 | -7.2 % | 132 | 0 | 0 | Short only by feet that were left undecided. |
| Curved frontage, half circle | 363 | 323 | -40 | -11.0 % | 144 | 0 | 0 | Short only by feet that were left undecided. |
| Site with a pond left out of it | 935 | 871 | -64 | -6.8 % | 222 | 0 | 0 | Short only by feet that were left undecided. |
| Pipeline corridor, 600 m by 9 m | 1,969 | 1,722 | -247 | -12.5 % | 429 | 0 | 0 | Short only by feet that were left undecided. |
| Round hill, top near one side | 1,109 | 974 | -135 | -12.2 % | 145 | 1 | 4 | Short only by feet that were left undecided. |
| Flat pad above a bank | 328 | 288 | -40 | -12.2 % | 582 | 0 | 0 | Most of the undecided feet are the level pad, where undecided is the right answer. |
| Creek on one side, crest on the other | 656 | 570 | -86 | -13.1 % | 166 | 0 | 0 | Short only by feet that were left undecided. |

All twelve: 0.1 % wrong, 15.2 % of the outline undecided.

### With trees and buildings left in the data

30 trees per hectare, 2 to 12 m high and 2 to 5 m wide, and buildings of 12 x 9 m, 2 per hectare, left standing in the data. Each figure is the mean of 3 random draws.

| Site | Right answer ft | Measured ft | Difference ft | Percent | Undecided ft | Missed ft | Extra ft | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Tilted plane, square to the slope | 394 | 354 | -40 | -10.2 % | 65 | 0 | 0 | Short only by feet that were left undecided. |
| Tilted plane, falling across a corner | 591 | 579 | -12 | -2.0 % | 43 | 0 | 0 | Short only by feet that were left undecided. |
| Ridge that dips to one side | 853 | 804 | -49 | -5.7 % | 65 | 0 | 0 | Short only by feet that were left undecided. |
| Valley draining through one side | 328 | 314 | -14 | -4.3 % | 45 | 0 | 0 | Short only by feet that were left undecided. |
| Saddle, turned against the outline | 603 | 575 | -28 | -4.6 % | 86 | 3 | 0 | Short only by feet that were left undecided. |
| L-shape on a tilted plane | 722 | 693 | -29 | -4.0 % | 109 | 0 | 0 | Short only by feet that were left undecided. |
| Curved frontage, half circle | 363 | 316 | -47 | -12.9 % | 80 | 0 | 0 | Short only by feet that were left undecided. |
| Site with a pond left out of it | 935 | 892 | -43 | -4.6 % | 82 | 0 | 0 | Short only by feet that were left undecided. |
| Pipeline corridor, 600 m by 9 m | 1,969 | 1,843 | -126 | -6.4 % | 213 | 0 | 0 | Short only by feet that were left undecided. |
| Round hill, top near one side | 1,109 | 1,073 | -36 | -3.2 % | 80 | 4 | 4 | Short only by feet that were left undecided. |
| Flat pad above a bank | 328 | 317 | -11 | -3.4 % | 533 | 0 | 0 | Most of the undecided feet are the level pad, where undecided is the right answer. |
| Creek on one side, crest on the other | 656 | 652 | -4 | -0.6 % | 16 | 0 | 0 | Short only by feet that were left undecided. |

All twelve: 0.1 % wrong, 7.8 % of the outline undecided.

### With all three

Noise, spikes and gaps together. Each figure is the mean of 3 random draws.

| Site | Right answer ft | Measured ft | Difference ft | Percent | Undecided ft | Missed ft | Extra ft | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Tilted plane, square to the slope | 394 | 361 | -33 | -8.4 % | 191 | 0 | 24 | The left side runs straight down the slope. In one draw noise tips part of it past the rule. |
| Tilted plane, falling across a corner | 591 | 447 | -144 | -24.4 % | 229 | 0 | 0 | Short only by feet that were left undecided. |
| Ridge that dips to one side | 853 | 787 | -66 | -7.7 % | 137 | 0 | 0 | Short only by feet that were left undecided. |
| Valley draining through one side | 328 | 268 | -60 | -18.3 % | 159 | 0 | 0 | Short only by feet that were left undecided. |
| Saddle, turned against the outline | 603 | 462 | -141 | -23.4 % | 211 | 2 | 4 | Short only by feet that were left undecided. |
| L-shape on a tilted plane | 722 | 601 | -121 | -16.8 % | 233 | 0 | 0 | Short only by feet that were left undecided. |
| Curved frontage, half circle | 363 | 274 | -89 | -24.5 % | 173 | 0 | 9 | The run ends where the curve turns past the rule a few degrees at a time, so noise moves its end. The rest is undecided. |
| Site with a pond left out of it | 935 | 753 | -182 | -19.5 % | 266 | 48 | 0 | The left side of the pond and the right side of the site are met at 15 degrees, close enough to the 10 degree rule for this noise to carry parts of it across. The rest is undecided. |
| Pipeline corridor, 600 m by 9 m | 1,969 | 1,604 | -365 | -18.5 % | 663 | 0 | 0 | Short only by feet that were left undecided. |
| Round hill, top near one side | 1,109 | 787 | -322 | -29.0 % | 342 | 27 | 12 | The left side passes just below the hilltop, where the ground is almost level and the direction of the fall turns quickly, so noise moves both ends of the run there. The rest is undecided. |
| Flat pad above a bank | 328 | 271 | -57 | -17.4 % | 600 | 0 | 26 | The pad is dead level. Noise now and then tilts a stretch of it past the flat limit, and it is taken for a fall. Most of the undecided feet are the pad itself, rightly. |
| Creek on one side, crest on the other | 656 | 507 | -149 | -22.7 % | 248 | 52 | 0 | The left side is met at 13.5 degrees, close enough to the 10 degree rule for this noise to carry parts of it across. The rest is undecided. |

All twelve: 2.3 % wrong, 19.1 % of the outline undecided.

## Real ground

Ten made-up outlines on USGS 1 m elevation. The second method pours water over the raster and counts where it crosses the outline. It shares only the raster and the definition of leaving with the measuring method.

It is a second opinion, not the truth. It has no word for doubt, so it always answers, also on flat ground and where the outline follows the fall. How far off it is by itself is shown further down.

| Site | Survey | Second method ft | Measured ft | Difference ft | Percent | Undecided ft | Same feet | Runoff through the runs | Note |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| River bluff, Greene County, Georgia | 2018-2020 | 785 | 687 | -98 | -12.5 % | 30 | 677 | 40 % | The feet that differ run almost straight down a bluff, at about half the 10 degrees: the second method counts the little that slips across. Beside them a gully leaves over the north side with most of the site's water. It is narrower than the shortest run, so no run covers it. The desk marks it as a place where water gathers. Undecided: 30 ft ground contradicts itself. |
| Upper Coastal Plain, Sumter County, South Carolina | 2018-2022 | 1,293 | 1,188 | -105 | -8.1 % | 377 | 978 | 96 % | Farm ground with about one percent of fall. The two agree on the west side, where it breaks to a creek. Elsewhere each calls short pieces that the other does not, and this method leaves the flattest ones open. Undecided: 197 ft too flat, 180 ft ground contradicts itself. |
| Flatwoods, Ware County, Georgia | 2018-2019 | 945 | 558 | -387 | -41.0 % | 807 | 397 | 5 % | Flatwoods with next to no relief. The routed water crosses wherever a hummock a hand high sends it, and this method calls short pieces of its own. Neither is worth building on. Walk this line. Undecided: 407 ft too flat, 400 ft ground contradicts itself. |
| Mountain slope, Burke County, North Carolina | 2016-2017 | 354 | 393 | +39 | +11.0 % | 0 | 338 | 99 % | Steep ground and short runs. Each run ends a few feet later than the second method puts it, where the fall turns past the 10 degree rule. |
| Cumberland Plateau, Marion County, Tennessee | 2015-2025 | 1,709 | 1,552 | -157 | -9.2 % | 16 | 1,532 | 99 % | On the north side the line drops into a small side valley. The second method counts short pieces where water slips across at a shallow angle, and this method calls that running along the line. Undecided: 16 ft ground contradicts itself. |
| Sandhills, Chesterfield County, South Carolina | 2020-2022 | 904 | 718 | -186 | -20.6 % | 82 | 715 | 99 % | On the west side the curve follows the fall at about the 10 degrees of the rule, and the two methods come down on different sides of it. Undecided: 82 ft ground contradicts itself. |
| Road corridor, Clay County, Alabama | 2020-2021 | 1,220 | 1,211 | -9 | -0.7 % | 0 | 1,194 | 98 % |  |
| Pine uplands, Santa Rosa County, Florida | 2018 | 794 | 630 | -164 | -20.7 % | 341 | 600 | 30 % | The east and south sides fall one percent or less and the readings contradict each other. The second method answers there regardless. Most of the site's water leaves in one of the undecided stretches. Undecided: 341 ft ground contradicts itself. |
| Reservoir shore, Lincoln County, Georgia | 2018-2022 | 696 | 500 | -196 | -28.2 % | 413 | 487 | 17 % | The outline crosses the reservoir. USGS flattens water surfaces, so there is no fall to read. The second method sends water across it all the same, because its filled surface has to drain somewhere. Undecided: 377 ft too flat, 36 ft ground contradicts itself. |
| Interstate frontage, Greene County, Georgia | 2018-2019 | 1,650 | 1,574 | -76 | -4.6 % | 128 | 1,515 | 57 % | Close in feet, not in water. The ditch beside the interstate leaves near the west corner in a strip narrower than the shortest run, with a large share of the runoff. The desk marks it as a place where water gathers. Undecided: 75 ft ground contradicts itself, 52 ft too flat. |

Same feet are the feet that both methods call fence. Runoff is the share of the water falling on the site that the second method sends across the line inside a measured run; the rest crosses in undecided stretches or where no fence was called for.

## When the line is drawn 5 ft off

No line on a map is exact to the foot, and USGS heights and map coordinates lie three to seven feet apart to begin with (see Position in [method.md](method.md)). So each outline on real ground is measured 8 more times, moved as a whole by 5 ft (1.5 m), once to every side.

| Site | As drawn ft | Least ft | Most ft | Largest change | Undecided ft, least to most | Turned round ft |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| River bluff, Greene County, Georgia | 687 | 673 | 719 | +4.7 % | 0 to 36 | 22 |
| Upper Coastal Plain, Sumter County, South Carolina | 1,188 | 1,057 | 1,289 | -11.0 % | 338 to 443 | 114 |
| Flatwoods, Ware County, Georgia | 558 | 499 | 653 | +17.0 % | 610 to 810 | 80 |
| Mountain slope, Burke County, North Carolina | 393 | 384 | 449 | +14.2 % | 0 to 0 | 42 |
| Cumberland Plateau, Marion County, Tennessee | 1,552 | 1,535 | 1,680 | +8.2 % | 0 to 154 | 56 |
| Sandhills, Chesterfield County, South Carolina | 718 | 655 | 748 | -8.8 % | 46 to 138 | 24 |
| Road corridor, Clay County, Alabama | 1,211 | 1,207 | 1,237 | +2.1 % | 0 to 0 | 21 |
| Pine uplands, Santa Rosa County, Florida | 630 | 604 | 715 | +13.5 % | 164 to 358 | 17 |
| Reservoir shore, Lincoln County, Georgia | 500 | 490 | 556 | +11.2 % | 347 to 400 | 5 |
| Interstate frontage, Greene County, Georgia | 1,574 | 1,558 | 1,637 | +4.0 % | 79 to 161 | 70 |

Turned round are feet that are fence for one position of the line and no fence for the other, on average over the moves. Feet that become undecided, or stop being so, are not in it: the estimator is asked about those.

Moving an outline on real ground 5 ft to one side changes its total by 2.1 % or less in half of 80 cases, and by 17.0 % at most.

## How good the second method is

The same flow routing on the control sites, where the right answer is known.

| Site | Ground | Right answer ft | Second method ft | Missed ft | Extra ft |
| --- | --- | ---: | ---: | ---: | ---: |
| Tilted plane, square to the slope | clean | 394 | 417 | 0 | 23 |
| Tilted plane, falling across a corner | clean | 591 | 584 | 7 | 0 |
| Ridge that dips to one side | clean | 853 | 863 | 0 | 10 |
| Valley draining through one side | clean | 328 | 315 | 13 | 0 |
| Saddle, turned against the outline | clean | 603 | 630 | 0 | 26 |
| L-shape on a tilted plane | clean | 722 | 715 | 10 | 3 |
| Curved frontage, half circle | clean | 363 | 367 | 8 | 12 |
| Site with a pond left out of it | clean | 935 | 919 | 30 | 13 |
| Pipeline corridor, 600 m by 9 m | clean | 1,969 | 1,991 | 0 | 23 |
| Round hill, top near one side | clean | 1,109 | 1,135 | 23 | 49 |
| Flat pad above a bank | clean | 328 | 371 | 0 | 43 |
| Creek on one side, crest on the other | clean | 656 | 371 | 358 | 72 |
| Tilted plane, square to the slope | noise | 394 | 696 | 0 | 302 |
| Tilted plane, falling across a corner | noise | 591 | 600 | 7 | 16 |
| Ridge that dips to one side | noise | 853 | 814 | 52 | 13 |
| Valley draining through one side | noise | 328 | 318 | 10 | 0 |
| Saddle, turned against the outline | noise | 603 | 627 | 7 | 30 |
| L-shape on a tilted plane | noise | 722 | 702 | 23 | 3 |
| Curved frontage, half circle | noise | 363 | 352 | 12 | 0 |
| Site with a pond left out of it | noise | 935 | 850 | 112 | 26 |
| Pipeline corridor, 600 m by 9 m | noise | 1,969 | 1,946 | 43 | 20 |
| Round hill, top near one side | noise | 1,109 | 1,089 | 66 | 46 |
| Flat pad above a bank | noise | 328 | 531 | 0 | 203 |
| Creek on one side, crest on the other | noise | 656 | 440 | 358 | 141 |

All twelve, clean ground: 8.2 % wrong.

All twelve, with noise: 16.8 % wrong.

## What the confidence figure is worth

Every run carries a confidence. This table takes all runs on the control sites, in all five conditions, and asks how many of their feet were right.

| Confidence of the run | Feet in such runs | Feet that were right |
| --- | ---: | ---: |
| 50 to 70 % | 0 | - |
| 70 to 90 % | 1,957 | 73.2 % |
| 90 to 97 % | 13,790 | 96.7 % |
| 97 to 100 % | 194,401 | 99.8 % |

## Projection error

The maths is done on a flat plane centered on the site, and lengths are taken on the ellipsoid. This is the largest difference between the two over the four sides of a square, for a small site and for the largest one allowed, with the raster's own UTM grid beside it.

| Latitude | Side | Site plane | UTM grid | Bow of a straight side |
| --- | ---: | ---: | ---: | ---: |
| 25 N | 984 ft | 0.000 ppm | 104 ppm | 0.0 in |
| 25 N | 4,000 ft | 0.005 ppm | 106 ppm | 0.5 in |
| 31 N | 984 ft | 0.000 ppm | 50 ppm | 0.0 in |
| 31 N | 4,000 ft | 0.005 ppm | 53 ppm | 0.7 in |
| 37 N | 984 ft | 0.000 ppm | 10 ppm | 0.1 in |
| 37 N | 4,000 ft | 0.005 ppm | 13 ppm | 0.9 in |
| 43 N | 984 ft | 0.000 ppm | 74 ppm | 0.1 in |
| 43 N | 4,000 ft | 0.005 ppm | 76 ppm | 1.1 in |
| 49 N | 984 ft | 0.000 ppm | 138 ppm | 0.1 in |
| 49 N | 4,000 ft | 0.005 ppm | 139 ppm | 1.3 in |

One ppm is a thousandth of a foot in 1,000 ft. The bow is how far a side drawn straight in degrees lies from one drawn straight on the plane, at its middle.

Worst case in one line: with noise, holes, trees and buildings together, 2.3 % of the feet are wrong and 19.1 % of the outline is handed to the estimator, against 0.0 % and 2.8 % on clean ground.
