# Map geometry: sources, methods and limits

Last checked: 29 December 2026.

BARREL draws its map from files on this computer. No map service, key or payment is needed. This page says where each file comes from, how it was made, how accurate it is and what is missing.

* Files: `data/geo/`, served at `/geo/`
* List of files, with source, licence, date, size and notes: `data/geo/manifest.json`
* Builder: `tools/build_geo.py`, with one helper module for each group of layers

`data/geo/storms.json` belongs to `tools/build_storms.py`. It records its own source and is not in the manifest.

## Rebuild the files

```
python tools/build_geo.py                     build what is missing or out of date
python tools/build_geo.py --only infra water  run these steps only
python tools/build_geo.py --refresh           ask every source for a newer copy, then rebuild
python tools/build_geo.py --check             compare every file with the manifest
```

The steps are `base`, `world`, `cities`, `infra`, `water` and `terrain`. A step is skipped when its code, its reference files and its downloads have not changed and its files are in place. Downloads are kept in `data/raw/geo_*` and `data/raw/aws_terrain`. With the downloads in place, all steps together take about two and a half minutes. Terrain takes more than half of that. A run with nothing to do takes about three seconds.

## Layers

| Layer | Features | Size | Source | Date of the data |
|---|---:|---:|---|---|
| `us_states`, `us_counties`, `padds`, `subpadds`, `us_borders` | 51, 3,143, 5, 7, 14 | 593, 2,382, 364, 377, 145 KB | Census Bureau county boundaries | 1 January 2021 |
| `neighbors` (Canada and Mexico) | 45 | 440 KB | Natural Earth 1:10 million | Version 5.1.1 |
| `world_land`, `world_borders`, `coastline` | 241, 6, 3 | 633, 176, 843 KB | Natural Earth and Census Bureau | Version 5.1.1 |
| `lakes`, `rivers` | 223, 235 | 373, 320 KB | Natural Earth 1:10 million | Version 5.0.0 |
| `cities` | 910 | 219 KB | Census Bureau, USGS, Natural Earth | Population on 1 July 2025 |
| `crude_pipelines`, `product_pipelines`, `hgl_pipelines` | 236, 329, 133 | 109, 134, 65 KB | EIA | January 2020 |
| `product_terminals` | 1,474 | 343 KB | EIA, with details from the Bureau of Transportation Statistics (BTS) | September 2021 |
| `crude_terminals` | 188 | 54 KB | BTS | February 2021 |
| `crude_rail_terminals` | 94 | 23 KB | EIA | 2017 to 2018 |
| `spr_sites` | 4 | 1 KB | EIA and Department of Energy | 2021 and March 2026 |
| `ethanol_plants`, `biodiesel_plants`, `renewable_diesel_plants` | 189, 45, 19 | 53, 12, 6 KB | EIA capacity list, with positions from EPA, EIA and USGS | 1 January 2026 |
| `waterways` | 539 | 208 KB | Army Corps of Engineers | Tonnage of 2023 |
| `petroleum_docks` | 1,180 | 376 KB | Army Corps of Engineers | November 2026; records of mixed age |
| `principal_ports` | 150 | 49 KB | Army Corps of Engineers | Tonnage of 2023 |
| `terrain` | 1,994 tiles | 37.6 MB | Terrain Tiles on AWS, from USGS, NASA and NOAA heights | Surveys of 2000 to 2010 |

The manifest also lists the files of the two other map tools: Hex World with its platforms and oil fields (`tools/hexworld/build.py`) and the storm history (`tools/build_storms.py`). Both tools write the manifest again when they finish.

**The dates come from the sources.** `tools/geo_editions.py` reads the edition from the copy itself: from the name of the shape file, the day a zip file was packed, or what a map service says about its data. A source that states no date gets the day of the copy, and the words say "Copied on". Only the Census files and EPA's records carry their year in the address, so their dates stand with the address.

**A list that we took out.** The first version also had 242 petroleum ports from a copy on the Department of Transportation's map service. The record states no licence, and the terms of its source, the FracTracker Alliance, bar commercial resale. The Corps' docks and principal ports take its place.

## Licences

* **United States government files** (Census Bureau, EIA, EPA, BTS, Department of Energy, Army Corps, USGS) are in the public domain under 17 U.S.C. 105. We credit each agency.
* **Natural Earth** is in the public domain. Its terms say: "No permission is needed to use Natural Earth."
* **Terrain** is made from public domain heights. Each height tile names its own sources in a header. We read the header of all 1,994 tiles: they name only SRTM and GMTED2010 (USGS and NASA) and ETOPO1 (NOAA). The makers of the tiles ask users to show an attribution text. It is in the manifest: `attribution` holds the part that applies here, and `attribution_full` holds their whole text.

## How the layers were made

**United States.** Counties, states, sub-PADDs and PADDs come from one set of county shapes. We simplified the counties as a group, so neighbours keep the same border, and then merged them. That is why the borders of all four layers match exactly. The state lists come from `core/taxonomy.py`.

We use the 2021 county file on purpose. It is the last one with Connecticut's eight counties, which federal fuel rules name. From 2022 the Census Bureau replaced them with nine planning regions.

**Canada, Mexico and the world.** Natural Earth's border with the United States differs from the Census border by up to 4 km. We fitted the neighbours to the Census line, so no gap shows.

**Pipelines, terminals and rail.** EIA has closed its live map services: they answer "Token Required". We did not try to get round that. EIA still offers older copies of the same layers as open downloads under `www.eia.gov/maps/map_data/`, and we use those. The routes are EIA's own generalised lines. We added, joined and moved none. Names were tidied: when a misspelling was corrected, the original is kept in `source_name` or `source_operator`.

EIA gives no capacity for terminals. For 638 of the 1,474 product terminals, the BTS list names the same company within 1 km. We took capacity, products and transport links from there. Of these, 608 have a capacity. A blank means unknown, not zero.

Thirteen points in EIA's files are plainly wrong, for example two Louisiana terminals that had been swapped. `data/geo/reference/position_fixes.json` lists each one with the reason.

**Biofuel plants.** The list and the capacities are EIA's, for 1 January 2026. That list has no coordinates. We took 193 positions from EPA facility records, 49 from EIA's 2021 plant map and 5 from USGS aerial images. Six plants could only be placed at the centre of their town, and are marked `position = town`. Where EPA and EIA differed by more than 1 km, aerial images settled it. `data/geo/reference/biofuel_plant_sites.json` records each choice.

**Waterways and ports.** The Army Corps publishes every navigable link and the tonnage on it. We kept links that carried at least one million short tons of petroleum in 2023, about 20 thousand barrels a day. The Corps publishes ports as legal areas, often a whole county. We placed each port at the middle one of its own docks.

**Docks.** We kept docks whose stated purpose names crude oil or a petroleum product. The Corps' text also holds clerks' notes and phone numbers. We publish only the facts: crude or products, received or shipped, depth and berth length.

**Terrain.** We computed the shading from open height tiles. Shade at a tile's edge uses the heights of the next tile, so no seams show. Black pixels are shade, white pixels are light, and the opacity carries the strength. The sea floor is fainter than land. Shallow sea is slightly lighter, which shows the edge of the Gulf shelf. Lakes are blank.

## Accuracy

| Check | Result |
|---|---|
| County shapes | No two overlap and no gap exists between neighbours (GEOS coverage test) |
| State outlines against the source, lower 48 | 95% of points within 0.5 km, worst 2.5 km |
| County lines against the source, lower 48 | 95% within 0.6 km, 99% within 1.1 km |
| Alaska | 95% within 4 km |
| Pipelines | EIA's own limit: not for use beyond a scale of 1:1,000,000 |
| Biofuel plants, EPA against EIA positions | Median difference 0.31 km. All differences over 1 km were checked on aerial images |
| Ethanol, biodiesel and renewable diesel totals | 18,439, 1,970 and 4,970 million gallons a year, equal to EIA's own totals |
| Records received against each map service's own count | Equal for every service |
| Port tonnage | Houston 309.5 million short tons in 2023, equal to the published figure |
| Terrain seams | The change in shade across tile edges is the same as inside tiles |

## What is missing

* **Pipeline capacity.** No open source gives it for every line.
* **Pipelines built or sold since January 2020.** Operators are those of January 2020. Several have changed hands since.
* **A complete list of crude oil storage.** The BTS list has ten sites at Cushing with 35.4 million barrels. Enbridge's terminal there is missing. Do not add these capacities up. For storage totals use EIA's working storage report.
* **Crude oil rail terminals after 2018.** EIA has published no newer open file. Many of these sites may be idle.
* **Port volumes by product.** The Corps gives total cargo by port, and petroleum by waterway link. Use `principal_ports` for the size of a port and `petroleum_docks` for its trade in petroleum.
* **Current names of some docks.** The Corps checks its records at different times. Some still name a former owner.

## Rules for drawing the map

1. Hide countries with `detailed = true` in `world_land` wherever `us_states` and `neighbors` are drawn.
2. Do not stroke lakes with `kind = great_lake`. The `coastline` layer has their shores.
3. Draw waterways with `path = representative` fainter or dashed. They cross open water, and ships need not follow them.
4. Do not add tonnage or capacity along a line. Neighbouring waterway links count the same cargo again.
5. Say on the map that pipeline routes are generalised, and give their date.
6. Mark plants with `position = town` as approximate.
7. Sort city labels by `rank`, and show each from its `min_zoom`.
8. Show the `attribution` texts from the manifest in the map's credits.

## Sources we looked at and did not use

| Source | Why not |
|---|---|
| EIA Energy Atlas map services | Closed to the public |
| Copies of EIA layers on other organisations' ArcGIS pages | Origin and terms unclear |
| EPA's facility search sites (`geopub.epa.gov`, `frs-public.epa.gov`) | Their robots.txt does not allow automated use. EPA's open data service does |
| Natural Earth's map of rivers in North America | It adds small streams, not commercial waterways |
