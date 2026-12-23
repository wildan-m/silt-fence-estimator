# Where the data comes from

Both services are public, free and used without a key. Each answer is kept on disk, so a place is asked for once.
What is written here is what the pages of each source say. Where they say nothing, that is written too.

## Elevation: USGS 3D Elevation Program

| | |
| --- | --- |
| Service | `https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer` |
| What is taken | One GeoTIFF of heights in meters for the site and 50 m around it, on its UTM grid, 1 m cells |
| License | Public domain. "Map services and data downloaded from The National Map are free and in the public domain." ([USGS](https://www.usgs.gov/faqs/what-are-terms-uselicensing-map-services-and-data-national-map)) |
| Credit | USGS asks for this sentence: "Map services and data available from U.S. Geological Survey, National Geospatial Program." Every quote carries it, on the page and in the PDF, with the years of the survey. The plan on the desk names the survey, the program and the years |
| Resolution | 1 m where a lidar survey has been published. The service mixes in coarser data where it has not |
| Precision | 6 cm between neighbors on a smooth surface and 10 cm overall for quality level 2 ([Lidar Base Specification](https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-tables)) |
| Limits stated | 8,000 x 8,000 cells per request, in the service description. No request limit is published |
| Caching stated | The service answers with `cache-control: max-age=43200`, twelve hours. Nothing forbids keeping a copy: the data is public domain |

What the client does about it:

- It asks only for sources of 1 m or finer. A place without them gets "USGS has no 1 m elevation data for this place
  yet" and not a smooth, wrong slope from 10 m data.
- The request is laid on whole meters of the UTM grid, so the service hands out its own cells instead of new ones
  worked out between them. Compared with the published file for one place, the heights were the same to 1 cm.
- One request at a time, a 75 second timeout, and two more tries, 2 and 6 seconds later, when the service answers
  with a server error or not at all. It is told to slow down once: a 429 is shown to the estimator, not retried.
- Heights are stored as whole centimeters. A clip for a ten acre site is about 100 KB.

## Addresses: US Census Bureau geocoder

| | |
| --- | --- |
| Service | `https://geocoding.geo.census.gov/geocoder/locations/onelineaddress`, benchmark `Public_AR_Current` |
| What is taken | The matched address and its longitude and latitude |
| License | A work of the US government. The service pages state no terms of use |
| Precision | A point worked out along the address range of a street, on NAD 83 ([API page](https://geocoding.geo.census.gov/geocoder/Geocoding_Services_API.html)). It can be off by a lot or two, so it centers the map and is never used as a boundary |
| Limits stated | 10,000 addresses per batch file. Nothing about single requests |
| Caching stated | Nothing. Answers are kept for 30 days |

Only the address goes out: no site name, no customer, and a user agent that names the program and nobody else.

## Files that ship with this repository

`src/silt_fence_estimator/data/ground/` holds 16 clips of USGS elevation, 1.3 MB together, for the accuracy report
and the seeded sites. `index.json` beside them lists for each one the grid, the survey projects and their dates, the
day it was fetched, the credit line and the license. `tools/fetch_ground.py` fetches them again. The outlines drawn on
them are fictional and follow no property line.

Fonts: Barlow Condensed and Barlow Semi Condensed 1.408, SIL Open Font License 1.1. The PDF uses the files in
`src/silt_fence_estimator/data/fonts/`, with the license text beside them. In all four the fixed-width figures of the
font stand in for the default ones, so that columns of feet and dollars line up. Names and notes are printed in Barlow
Semi Condensed Regular, which is here in full, 526 characters. The other three print the desk's own words and are cut
to Latin. The desk refuses a name with a character that the PDF cannot print, and says which one it is. The screens
take the same two families from the Fontsource packages, and the desk serves them itself.
