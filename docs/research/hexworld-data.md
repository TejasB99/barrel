# Hex World terrain: sources, rules and limits

Last checked: 29 December 2026.

The hexagon map draws its ground from files on this computer. This page says where they come from, how a hexagon gets its class, how accurate the result is and what is missing.

| File | What it holds | Size |
|---|---|---:|
| `data/geo/hex/level0.bin` | 17,365 large hexagons (24 km from middle to corner), the whole drawn area | 260 KB |
| `data/geo/hex/level1.bin` | 61,311 small hexagons (8 km), the country, its lakes, 40 km around them, and both insets | 920 KB |
| `data/geo/hex/manifest.json` | Names, field list, blocks, rules, and the sources of every file in this table | 18 KB |
| `data/geo/hex/relief.webp` | Grey hill shading for the flat modes, 2 km for each pixel | 382 KB |
| `data/geo/hex/heights.webp` | Heights for drawing the mountains, 2 km for each pixel | 255 KB |
| `data/geo/infra/offshore_platforms.geojson` | 688 platforms in federal waters | 225 KB |
| `data/geo/infra/oil_fields.geojson` | 29 plays and 32 basins | 78 KB |

## Rebuild and test

```
./.venv/Scripts/python.exe -X utf8 tools/hexworld/build.py                everything, about half a minute
./.venv/Scripts/python.exe -X utf8 tools/hexworld/build.py --only levels  after a change of the rules
./.venv/Scripts/python.exe -X utf8 tools/hexworld/build.py --fresh        measure again from the downloads, about three minutes
./.venv/Scripts/python.exe -X utf8 tools/hexworld/check.py                eleven tests, a few seconds
./.venv/Scripts/python.exe -X utf8 tools/hexworld/preview.py OUT.png      a flat picture, to judge the rules by eye
```

Every limit is in `rules.py`, and the rules for narrow shapes are in `shores.py`. Change them there and run the first test again. Build the base map (`tools/build_geo.py`) first if its shapes have changed.

## Sources

All are in the public domain and need no key. `data/reference/dataset_registry.json` holds the licence of each one, and `data/geo/manifest.json` its edition and its credit.

| Used for | Source | Date of the data |
|---|---|---|
| Ground cover | National Land Cover Database (USGS), resampled by its own server: 1 km, Alaska 1.5 km, Hawaii 0.5 km | 2021, Alaska 2016, Hawaii 2001 |
| Bare ground in the West, which tells desert from sagebrush | Rangeland monitoring series RCMAP (USGS) | 2025 |
| Heights and depths | Terrain Tiles on AWS, the same tiles as the flat map. Show their attribution text | Surveys of 2000 to 2010 |
| Coast, states, lakes, Canada and Mexico | `data/geo/base` (Census Bureau, Natural Earth) | 2021 |
| Petroleum ports | Docks and principal ports of the Army Corps of Engineers, in `data/geo/water` | November 2026 |
| Platforms | Bureau of Ocean Energy Management (BOEM) | 29 December 2026 |
| Plays and basins | EIA map files | December 2021, May 2011 |

## Rules

Everything is first put on one grid of 1 km pixels. Each hexagon counts its pixels, and the rules read the counts.

**Land or water.** A hexagon is land when at least half of it lies inside the official coast, less than half is open water and at least 30% is dry. A refinery always keeps its hexagon. A petroleum port or a city of 50,000 people keeps it from one fifth of dry land. A port stands at the middle one of its docks for petroleum, and in every hexagon with three or more of them, because the docks of one port can line a river for a hundred kilometres. Then five rules look after shapes that are narrower than a hexagon:

1. A port or city gives way where it would plug a bay. New Haven would close Long Island Sound.
2. A channel stays open where water really runs through.
3. A neck of land stays whole where land really runs through.
4. An island gets as many hexagons as its area is worth.
5. A peninsula reaches its last hexagon with a fair share of land.

Water with no way to the sea on the map counts as a lake.

**Ground cover** is the largest class after grouping. A hexagon is a city from 14% developed land (large) or 25% (small). Open land is desert from 60% bare ground: the Mojave has 76% and the Sonoran 77%, the Permian Basin 49%, Wyoming's Red Desert 44% and Idaho's sagebrush 17%.

**Relief** is the height difference within a square of 7 km, taken at the middle of the hexagon's land, so a valley floor beside a range stays flat. Hills start at 85 m and mountains at 250 m. For comparison: Flint Hills 60, Cumberland Plateau 77, Ozarks 94, Driftless Area 138, Black Hills 262, Pennsylvania's ridges 285, Smokies 628. Peaks are mountains that rise above the trees.

**Region and state** are those with the most land. A refinery's own PADD region wins its hexagon from one tenth of the ground, so Memphis stands in PADD 2. Sea, the Great Lakes and foreign land have no region.

## Accuracy

| Check | Result |
|---|---|
| Projection against the 40 points of the browser's test | Worst error 0.07 m |
| Region areas against the Census Bureau's land and inland water | Large hexagons within 2.7%, small ones within 1.1% |
| Region areas against land alone | Up to 7.8% too large (New England), because small lakes are drawn as land |
| 67 known places, 21 bays, 12 peninsulas | All correct |
| 130 refineries | All on land. Right state on small hexagons. Right region on large ones, except Newell, West Virginia, where 99% of the hexagon is Ohio |
| 516 U.S. cities with 50,000 people or more | On water: 6 on large hexagons, 8 on small ones. San Francisco is one of the 8, because its small hexagon is the Golden Gate |
| Outlines of plays and basins | Area within 3% of EIA's own figure |

## Platforms and oil fields

**Platforms.** The file holds structures that BOEM marks as major and that have no removal date, and every structure in at least 1,000 feet of water. The second rule is needed because BOEM's mark is missing on 15 of the newest deepwater platforms, such as Jack/St. Malo and Anchor. BOEM cuts names at 15 characters. We repaired three. The file does not say whether a platform produces today.

**Oil fields.** The file holds the plays whose output EIA reports each month, the Monterey plays, and all basins that EIA draws. `output_area` is the id of the producing area in `/api/map/basins`. We matched it by name. `oil_series` and `gas_series` name EIA's monthly series. **Several outlines share one series, so never add them up.**

## What is missing

* **Outlines for Alaska, Nevada and Florida**, and for the Austin Chalk and Mississippian plays. EIA draws none.
* **Platforms in state waters.** BOEM does not cover them.
* **Water on large hexagons in San Francisco Bay and south of Admiralty Inlet.** These waters are too narrow. Small hexagons show them.
* **Barrier islands** such as the Outer Banks. They are too narrow even for a small hexagon, which is 14 km wide.

## Sources we looked at and did not use

| Source | Why not |
|---|---|
| USGS ScienceBase | Its robots.txt bars automated clients. Do not use it from a script |
| USGS `certmapper.cr.usgs.gov` (oil and gas assessment outlines) | It refuses access (error 403) |
| EIA drilling and gas pages under `/oil_gas/` and `/reports/` | EIA's robots.txt bars them |
