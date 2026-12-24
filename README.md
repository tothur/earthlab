# EarthLab

The Earth's ice sheets and coastlines from 21,000 years ago to today, on a globe that zooms to 1 km.
Stage 1 of a planned atlas (then: climate and vegetation, people, the future, the Carpathian Basin).

Test version: https://tothur.github.io/earthlab/ (not listed in search engines while the terms of ICE-7G are unclear, see below)

Run locally: `python3 -m http.server 8770 --directory earthlab`, then http://localhost:8770 (`?debug` adds `window.__dbg`).

- `index.html`, `viewer.js`, `story.js`: the viewer (three.js 0.160 from a CDN). `story.js` holds stages, names, views and stories.
- `data/`: what the viewer loads. `raw/`: inputs and working grids, not for publishing.
- `pipeline/fetch.sh` downloads the inputs (3.4 GB), `pipeline/build.sh` builds `data/`; every script explains its method at the top.
- `tests/test_flood.py` checks the flood fill; `pipeline/check.py` compares land bridges and areas with published values.

## How it works
Every pixel combines a fixed 1 km tile (ground, the level at which the ocean gets in, today's ice, colour) with three moving
1 degree fields from ICE-7G: change of ground against sea, ice thickness, signed distance to the ice margin. The shader decides
land, sea, lake or ice, so time moves without loading anything. `stateAt` in `viewer.js` mirrors the shader for the click panel.

## Data and licences
| Input | Use | Terms |
|---|---|---|
| ICE-7G_NA (VM7), W. R. Peltier, Univ. of Toronto | ice, sea level | free to download, papers to cite; **no licence stated: ask before publishing** |
| ETOPO 2022, NOAA NCEI | elevation | US government data |
| Blue Marble Next Generation, NASA | land colour | NASA imagery, credit requested |
| Yale Bright Star Catalogue; NASA SVS Deep Star Maps 2020 | sky | as in the Chicxulub viewer |

## Known limits
See "About" in the viewer: no Alpine or other mountain ice of the past, no sea ice, no ice-dammed lakes, no erosion or sediment,
today's land colours at all times.
