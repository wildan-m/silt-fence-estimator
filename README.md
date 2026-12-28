# silt-fence-estimator

The estimating desk of an erosion-control contractor. A construction site has to hold back its muddy runoff with silt
fence along the stretches of its boundary where water leaves. The estimator types an address or coordinates and draws
or uploads the boundary. The tool reads the ground from public USGS elevation data, finds the stretches on the
downhill side and measures each one in feet. The estimator corrects the runs on the map and sends a quote priced by
the foot.

> [!NOTE]
> **Test data only.** The business, the people and every record in this repository and its
> recording are made up. None of it is real client data. The ground elevation is public USGS data.

## Walkthrough

![The desk of Toeline Erosion Control: a site is outlined on its own ground, measured, corrected, priced and quoted](docs/silt-fence-estimator-walkthrough.gif)

Thirteen steps: signing in, the list of sites, a new site from coordinates, its outline, the measured runs, a quote
held back by two undecided stretches, the decisions, the price, the issued quote, the customer's page, the record of
changes, the price list and the accuracy report. Every person, customer and record in the recording is fictional test
data. The ground is public USGS elevation.

## What it does

- **Measures.** Every meter of the outline is compared with the ground on both sides of the line. Each run has a
  length, the fall across it, a confidence and a reason in plain words.
- **Says when it cannot tell.** Where the ground is missing, flat or covered, the stretch is undecided: drawn
  differently, listed with its reason, counted apart. No quote goes out before a person has decided it.
- **Lets people correct it.** Runs are added, removed, split, joined and dragged on the map, or typed in the list
  with the keyboard alone. Totals follow. The measured result stays beside the edited one, with who changed what.
- **Prices and quotes.** By fence type, with stone outlets, gates, hard ground, mobilization and a minimum job price.
  A quote is a page and a PDF behind a link that cannot be guessed and that expires.

## How accurate it is

Measured, not claimed. Here it is run on 12 outlines where geometry gives the right answer, first on clean ground and
then with noise, holes, trees and buildings added:

| Sites | Right answer | Measured | Wrong feet | Undecided |
| --- | --- | --- | --- | --- |
| 12 control sites, clean ground | 8,851 ft | 8,852 ft | 0.0 % of the right answer | 2.8 % of the outline |
| 12 control sites, with noise | 8,851 ft | 8,633 ft | 2.7 % of the right answer | 3.5 % of the outline |
| 12 control sites, with holes in the data | 8,851 ft | 7,770 ft | 0.1 % of the right answer | 15.2 % of the outline |
| 12 control sites, with trees and buildings left in the data | 8,851 ft | 8,412 ft | 0.1 % of the right answer | 7.8 % of the outline |
| 12 control sites, with all three | 8,851 ft | 7,122 ft | 2.3 % of the right answer | 19.1 % of the outline |

Holes, trees and buildings make it undecided and not wrong, and that is the design: a wrong foot costs money without a
word, an undecided one costs a look. Noise is the weak spot. Ground that is there but slightly false looks like any
other ground.

On the 10 sites on real ground there is no right answer, only a second opinion: flow routing, which lets water run
over the elevation data and counts where it crosses the outline. It found 10,350 ft, the tool measured 9,011 ft, and
8,433 ft are the same feet. The worst site, flat pine land, differs by 41 percent, and the report says why.
Moving an outline on real ground 5 ft to one side changes its total by 2.1 % or less in half of 80 cases, and by
17.0 % at most.

The sites were committed before any threshold was chosen, and the thresholds were chosen on
[others](docs/tuning.md). [docs/accuracy.md](docs/accuracy.md) has every site, poor ones included. `uv run accuracy`
writes it, and CI fails when the committed file is not what the command gives. [docs/method.md](docs/method.md)
explains how a run is found, why each threshold has its value, and where the method fails.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node 24. uv brings Python 3.14.

```sh
uv sync
npm ci --prefix web
```

Then one command builds the front end if it is stale, creates and fills the database, and serves everything:

```sh
uv run silt-fence serve
```

Open <http://localhost:8150> and sign in with the office password `hold-the-line` and any name, for instance
`Estimator 1`. The name is written beside everything you save.

The 15 seeded sites work without a network. A new site needs one: addresses go to the US Census geocoder, ground
comes from the USGS elevation service. Both are free and need no key. To put the database back as it was, stop the
desk and run `uv run silt-fence seed --reset`.

## Why it is built this way

- **Every foot of the outline is always accounted for.** A plan is not a list of fences: it cuts the outline into
  stretches that touch end to end, each one fence, no fence or undecided. Nothing can fall between two runs, and the
  server checks the same rule again when a plan is saved.
- **Nothing is overwritten.** Measurements, versions of a plan and editions of the price list are only added. An issued
  quote holds its own copy of the outline, the runs, the prices and the drawing, so a new price or a moved line
  cannot change what a customer was told.
- **Two people on one site.** A save names the version it began from. The second person is told who was first, keeps
  their work on the screen, and chooses.
- **Money is whole cents.** A run is priced at its length rounded to the nearest foot, so the feet on the quote add
  up. Only the extra for hard ground can give a fraction of a cent. It is rounded once, halves up.
- **The map is the site's own ground.** Shading and contour lines are made from the elevation raster. There are no
  map tiles and no fonts or scripts from elsewhere, and the content security policy forbids them.
- **Outside services fail in the open.** Requests have timeouts, USGS is asked for one thing at a time, and answers
  are kept on disk. A failure is a sentence on the screen with a way to go on, not a spinner. See
  [docs/data-sources.md](docs/data-sources.md) for licenses, limits and caching.
- **One process.** FastAPI serves the API and the built front end, SQLite holds the data, two threads do the
  measuring. One office does not need more, and a backup is one file.

| Folder | What is in it |
| --- | --- |
| `src/silt_fence_estimator/method/` | The measuring: outline, plane, ground, slopes, runs. Knows nothing of the desk |
| `src/silt_fence_estimator/accuracy/` | Control sites, tuning sites, flow routing, the report |
| `src/silt_fence_estimator/sources/` | The USGS and Census clients with their disk cache |
| `src/silt_fence_estimator/desk/` | Sites, plans, prices, quotes, drawings, the API |
| `web/` | The screens: TypeScript, React, MapLibre GL |

## Tests

```sh
uv run ruff check && uv run ruff format --check && uv run mypy   # Python, strict types
npm run lint --prefix web && npm run build --prefix web          # TypeScript, strict types
uv run pytest                                                    # the method, the desk, failures of both services
npm test --prefix web                                            # editing rules and map geometry
npm run browser --prefix web                                     # measuring, editing and quoting in Chrome
uv run accuracy --check                                          # the committed report is what the code gives
```

The browser checks use the installed Chrome, a desk of their own on port 8151 and an accessibility scan of every
screen. No test needs the network: both services are answered by stubs.

## Deployment

- Copy [.env.template](.env.template) to `.env`. Change the office password, and set the public address to the
  `https://` one: it goes into the links to quotes and turns on secure cookies.
- Run it behind a reverse proxy that ends TLS, as one process and not as several workers: measuring runs inside it.
- `SILT_FENCE_DATA_DIR` needs a disk that stays. `desk.sqlite3` in it is everything, quotes and their PDFs included:
  back it up with `sqlite3 desk.sqlite3 ".backup copy.sqlite3"` while the desk runs. `cache/` can be thrown away.
- The server needs to reach `elevation.nationalmap.gov` and `geocoding.geo.census.gov`.

## Test data

Toeline Erosion Control, its customers, its people and its sites are fictional test data. The outlines follow no
property line. The ground under them is real: 16 clips of public USGS elevation, 1.3 MB, listed with their
survey dates in `src/silt_fence_estimator/data/ground/index.json`.

## License

Proprietary. All rights reserved. See [LICENSE](LICENSE).
