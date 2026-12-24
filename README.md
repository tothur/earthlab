# EarthLab

The Earth's ice, coastlines, vegetation and climate from 191,000 years ago to today, and its ice and sea level on the seven CMIP7 pathways to 2300, on a globe that zooms to 1 km (Antarctica: a 240 m picture).
Stages 1, 2 and 4 of a planned atlas (still to come: people, the Carpathian Basin).

Test version: https://tothur.github.io/earthlab/ (not listed in search engines while the terms of ICE-7G are unclear, see below)

Run locally: `python3 -m http.server 8770 --directory earthlab`, then http://localhost:8770 (`?debug` adds `window.__dbg`).

- `index.html`, `viewer.js`, `future.js`, `story.js`: the viewer (three.js 0.160 from a CDN). `future.js` is the panel with the pathways. `story.js` holds stages, names, views and stories.
- `manifest.webmanifest`, `icons/`, `sw.js`: the site as an app for the Home Screen. `sw.js` keeps an offline copy: the page, `meta.json` and `future.json` come from the network first, everything else is kept by its versioned address (`?v=`), so bump the version when a script changes; `sky_*` files have none and need a new name if they change. At most 1,500 map tiles are kept. `pipeline/icon.py` draws the icons.
- Layout (end of the styles in `index.html`): floating panels on large screens, a rail and a side panel on low wide ones (phones on their side, iPhone Duo open), a sheet from below on narrow ones. `layout()` in `viewer.js` moves the globe into the space left free. Sizes tested for the Duo are WebKit's: 382x580 to 951x620 CSS px.
- `data/`: what the viewer loads. `raw/`: inputs and working grids, not for publishing.
- `pipeline/fetch.sh` downloads the inputs (5.8 GB), `pipeline/build.sh` builds `data/`; every script explains its method at the top.
- `tests/test_flood.py` checks the flood fill; `tests/test_future.py` adds up the ice in the published future files and compares it with the CMIP7 numbers; `pipeline/check.py` compares land bridges and areas with published values.

## How it works
Every pixel combines a fixed 1 km tile (ground, the level at which the ocean gets in, today's ice, colour) with three moving
1 degree fields from ICE-7G, in North America ICE-NADI-1 (and, for the great northern ice sheets, mapped edges on a 6 km grid): change of ground against sea, ice thickness, signed distance to the ice margin. The shader decides
land, sea, lake or ice, so time moves without loading anything. `stateAt` in `viewer.js` mirrors the shader for the click panel.

Vegetation, land colour, temperature and rain are further 1 degree fields (`pipeline/evidence.py`, `pipeline/vegetation.py`): today's natural
vegetation, changed where models or pollen say so. `python pipeline/vegetation.py test` hides pollen sites in 5 degree blocks and scores the map on
them, against "nothing ever changed" and the models alone; the numbers go into `data/meta.json` and the About panel. Traps in the inputs: the pollen
table (Biomization, table 4) has its latitude and longitude headings swapped, and the "gridded" runs of Li et al. exist only at grid cells with pollen.

The page opens without a loading screen: `pipeline/first.py` (run last) cuts the opening moment out of the finished sheets, the globe is drawn from that, and
the other 42 steps follow behind it. A time chosen before they arrive is remembered.

Antarctica (south of 60 S) has its own fields on a polar plane: `pipeline/raised.py` holds grounding lines and dated thicknesses traced from the RAISED maps,
`pipeline/south.py` joins them with the PISM run and today's measured ice, `pipeline/lima.py` cuts the Landsat mosaic into tiles. In the viewer these tiles
share one array texture (`lima`), because a tablet guarantees only 16 textures to a shader and all 16 are now in use. `southAt` in JavaScript mirrors the shader.
PISM alone misses the dated thicknesses by 160 to 350 m on average; `south.py` prints this, and the misfit after the correction.

The future (`pipeline/future.py`): the clock `ka` runs below zero, a thousandth for a year. No CMIP7 maps of the ice exist yet, so the amounts are CMIP7's
(MAGICC warming, SLEIP sea level, the mean of the emulators' medians) and the shapes come from older ice-sheet runs at the stage with the same loss. Ice lost
since today sits in extra layers of the array that holds Antarctica's surface (`tSs`), Greenland and Antarctica in turn, because no texture slot is free; only the chosen pathway is
loaded. `lossAt` in JavaScript mirrors `futAt` in the shader. Elevations are whole metres, so while the sea climbs through a metre its cells fill by degrees.
Traps in the inputs: the thickness maps of Lin et al. are 85 x 1026 cells of a Gaussian grid, northernmost row first; some SLEIP emulators give every tenth
year only and three end in 2100, so each is interpolated before averaging.

The older epoch (`pipeline/old.py`, `pipeline/old_land.py`, inputs from `pipeline/fetch_old.sh`): 191,000 to 21,000 years ago is a second set of the same
fields, `data/old_*.webp` (16 MB), fetched when the clock first goes there. `setOf(k)` picks the set in JavaScript, `useSet()` points the shader at it. Its layer for 21 ka is a
copy of the first layer of the younger set, so the change cannot be seen, and its last one is today. Steps are uneven (`meta.old.times`). `tests/test_old.py` checks the join and the ice against the sea level.
Traps in the inputs: Batchelor's 45 ka file holds today's glaciers of the whole world; the grids of Scherrenberg et al. come without their projection (fitted: oblique stereographic, see `SIM`);
Krapp et al. have the Eemian cooler than today.

## Data and licences
| Input | Use | Terms |
|---|---|---|
| ICE-7G_NA (VM7), W. R. Peltier, Univ. of Toronto | ice, sea level | free to download, papers to cite; **no licence stated: ask before publishing** |
| ICE-NADI-1, Lucas et al. 2026 (preprint), [Zenodo 24204118](https://zenodo.org/records/24204118) | ice and ground in North America | CC BY 4.0; outside North America it contains ICE-7G, which is not used from here |
| NADI-1, Dalton et al. 2023, [Zenodo 8161764](https://doi.org/10.5281/zenodo.8161764) | mapped ice edges, North America | CC BY 4.0 |
| DATED-1, Hughes et al. 2016, [PANGAEA 848117](https://doi.org/10.1594/PANGAEA.848117) | mapped ice edges, northern Europe | CC BY 3.0 |
| Batchelor et al. 2019, [OSF 7jen3](https://osf.io/7jen3/) | ice outlines, MIS 6 to 30 ka | **no licence stated** |
| Scherrenberg et al. 2024, [Zenodo 11634769](https://zenodo.org/records/11634769) | how the northern ice grew and shrank before 126 ka | CC BY 4.0 |
| Larson et al. 2026 (preprint), [Zenodo 23483289](https://zenodo.org/records/23483289) | Greenland in the Eemian | CC BY 4.0 |
| GSM histories, run nn60057, [Zenodo 15811336](https://zenodo.org/records/15811336) | Antarctica, 191 to 21 ka | CC BY 4.0 |
| Krapp et al. 2021, [Zenodo 24906555](https://zenodo.org/records/24906555) | vegetation, temperature, rain, 191 to 21 ka | CC BY 4.0 |
| Spratt & Lisiecki 2016, [NOAA](https://www.ncei.noaa.gov/pub/data/paleo/contributions_by_author/spratt2016/spratt2016.txt) | sea level, 191 to 21 ka | cite the paper, the resource and the date accessed |
| LIMA, [USGS](https://lima.usgs.gov/), with NASA, BAS and NSF | picture of Antarctica, 240 m | public domain |
| PISM ensemble, run 6165 (best fit), Albrecht et al. 2020, [PANGAEA 909728](https://doi.org/10.1594/PANGAEA.909728) | Antarctic ice through time | CC BY 4.0 |
| RAISED Consortium, Bentley et al. 2014, [Fig. 2](https://doi.org/10.1016/j.quascirev.2014.06.025) | grounding lines at 20, 15, 10 and 5 ka, dated thicknesses | CC BY 3.0 |
| Seguinot et al. 2018, [Zenodo 7802275](https://doi.org/10.5281/zenodo.7802275) | Alpine icefield | CC BY 4.0 |
| GLACIMONTIS, Lima et al. 2026, [Zenodo 15600659](https://doi.org/10.5281/zenodo.15600659) | mapped mountain glaciers | CC BY 4.0; cite the original studies when using single ranges |
| Beyer, Krapp & Manica 2020, pastclim version, [Zenodo 7388091](https://zenodo.org/records/7388091) | vegetation changes, rain | CC BY 4.0 |
| Li, Dallmeyer & Herzschuh 2026, [Zenodo 24688429](https://zenodo.org/records/24688429) | pollen sites (LegacyPollen 2.0), six model runs, natural vegetation of today | CC BY 4.0 |
| Ellsworth et al. 2026, [Zenodo 25425537](https://zenodo.org/records/25425537): HadCM3 run of Hopcroft & Valdes 2022 | green Sahara | CC BY 4.0 |
| LGMR, Osman et al. 2021, [NOAA 33112](https://www.ncei.noaa.gov/access/paleo-search/study/33112) | temperature and its spread | public domain according to data.gov; cite the paper |
| SLEIP phase 1, CMIP7 pathways, [Zenodo 25379256](https://zenodo.org/records/25379256) | future sea level and its parts | CC BY 4.0; the paper is a preprint |
| MAGICC 7.6 runs of the CMIP7 pathways, [Zenodo 23875147](https://zenodo.org/records/23875147) | future warming | CC BY 4.0; not reviewed |
| Lin et al., ISMIP6-2300 statistics, [Zenodo 24238754](https://zenodo.org/records/24238754) | where Antarctica thins | CC BY 4.0 |
| GrISLENS, Verjans et al. 2025, [Arctic Data Center](https://arcticdata.io/data/10.18739/A2VX0651F/) | where Greenland thins, to 2203 | public domain (CC0); cite the paper |
| PISM Greenland, Aschwanden et al. 2019, [Arctic Data Center](https://doi.org/10.18739/A2F76668X) | where Greenland thins, further on | public domain (CC0); cite the paper |
| HadCRUT.5.1.0.0, Met Office | measured warming | Open Government Licence v3 |
| ETOPO 2022, NOAA NCEI | elevation | US government data |
| Blue Marble Next Generation, NASA | land colour | NASA imagery, credit requested |
| Yale Bright Star Catalogue; NASA SVS Deep Star Maps 2020 | sky | as in the Chicxulub viewer |

## Known limits
See "About" in the viewer. The future: middle estimates only, Antarctica the great unknown (High pathway, 2300: 1.3 to 12.7 m of sea level rise); mountain glaciers do not shrink on the map; flooding ignores dikes, tides, storms and regional differences. The edges of the North American and Eurasian ice sheets are mapped (`pipeline/margins.py`), but thickness, ground and sea
stay those of the models, ICE-NADI-1 in North America (shifted to the sea level of ICE-7G) and ICE-7G elsewhere; Greenland, Iceland and Patagonia keep its rounded edges. Antarctica: Weddell Sea scenario B of the RAISED maps (the large ice sheet), a straight line across the gap in the middle Ross Sea at 15 and 10 ka, only today's ice shelves, East Antarctica after the model. The figures for sea level and ice volume stay those of ICE-7G. The Alpine icefield is a simulation (Seguinot et al. 2018, CC BY 4.0) whose edge differs from the mapped one;
the other mountain glaciers are mapped maximum extents (GLACIMONTIS, CC BY 4.0) of different ages, without a retreat. No sea ice,
no ice-dammed lakes, no erosion or sediment. Vegetation: only 52 to 65 % of hidden pollen sites are right between 16 and 12 ka (51 to 59 % if nothing
had changed), about the same as "no change" since 11 ka outside North Africa, 52 % at 21 ka. The green Sahara before 10 ka is an estimate. No farming yet.
