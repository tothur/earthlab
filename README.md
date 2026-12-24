# EarthLab

The Earth's ice and coastlines from 21,000 years ago to today, on a globe that zooms to 1 km.
Stage 1 of a planned atlas (then: climate and vegetation, people, the future, the Carpathian Basin).

Test version: https://tothur.github.io/earthlab/ (not listed in search engines while the terms of ICE-7G are unclear, see below)

Run locally: `python3 -m http.server 8770 --directory earthlab`, then http://localhost:8770 (`?debug` adds `window.__dbg`).

- `index.html`, `viewer.js`, `story.js`: the viewer (three.js 0.160 from a CDN). `story.js` holds stages, names, views and stories.
- `data/`: what the viewer loads. `raw/`: inputs and working grids, not for publishing.
- `pipeline/fetch.sh` downloads the inputs (4 GB), `pipeline/build.sh` builds `data/`; every script explains its method at the top.
- `tests/test_flood.py` checks the flood fill; `pipeline/check.py` compares land bridges and areas with published values.

## How it works
Every pixel combines a fixed 1 km tile (ground, the level at which the ocean gets in, today's ice, colour) with three moving
1 degree fields from ICE-7G, in North America ICE-NADI-1 (and, for the great northern ice sheets, mapped edges on a 6 km grid): change of ground against sea, ice thickness, signed distance to the ice margin. The shader decides
land, sea, lake or ice, so time moves without loading anything. `stateAt` in `viewer.js` mirrors the shader for the click panel.

## Data and licences
| Input | Use | Terms |
|---|---|---|
| ICE-7G_NA (VM7), W. R. Peltier, Univ. of Toronto | ice, sea level | free to download, papers to cite; **no licence stated: ask before publishing** |
| ICE-NADI-1, Lucas et al. 2026 (preprint), [Zenodo 24204118](https://zenodo.org/records/24204118) | ice and ground in North America | CC BY 4.0; outside North America it contains ICE-7G, which is not used from here |
| NADI-1, Dalton et al. 2023, [Zenodo 8161764](https://doi.org/10.5281/zenodo.8161764) | mapped ice edges, North America | CC BY 4.0 |
| DATED-1, Hughes et al. 2016, [PANGAEA 848117](https://doi.org/10.1594/PANGAEA.848117) | mapped ice edges, northern Europe | CC BY 3.0 |
| Seguinot et al. 2018, [Zenodo 7802275](https://doi.org/10.5281/zenodo.7802275) | Alpine icefield | CC BY 4.0 |
| GLACIMONTIS, Lima et al. 2026, [Zenodo 15600659](https://doi.org/10.5281/zenodo.15600659) | mapped mountain glaciers | CC BY 4.0; cite the original studies when using single ranges |
| ETOPO 2022, NOAA NCEI | elevation | US government data |
| Blue Marble Next Generation, NASA | land colour | NASA imagery, credit requested |
| Yale Bright Star Catalogue; NASA SVS Deep Star Maps 2020 | sky | as in the Chicxulub viewer |

## Known limits
See "About" in the viewer. The edges of the North American and Eurasian ice sheets are mapped (`pipeline/margins.py`), but thickness, ground and sea
stay those of the models, ICE-NADI-1 in North America (shifted to the sea level of ICE-7G) and ICE-7G elsewhere; Greenland, Iceland, Patagonia and Antarctica keep its rounded edges. The Alpine icefield is a simulation (Seguinot et al. 2018, CC BY 4.0) whose edge differs from the mapped one;
the other mountain glaciers are mapped maximum extents (GLACIMONTIS, CC BY 4.0) of different ages, without a retreat. No sea ice,
no ice-dammed lakes, no erosion or sediment, today's land colours at all times.
