# Hex World: build rules for the map

Binding for everyone who works on the map. Read this page first, then the code in `frontend/src/map/engine/`.

## 1. What we are building

One map with four looks. **Hex World** is the default and the flagship: a dark scale model of the country at dusk, made of hexagonal tiles, with miniature plants that glow amber and product that moves in cyan. **Terminal** is the clean geographic map. **Fundamentals** shades reporting regions. **Flows** shows the transport network.

The home picture must say three things to someone who squints: the shape of the country, the glow of the Gulf Coast, the cyan movement out of it.

Think of a museum model lit by one low lamp, on a commodity trader's desk. Not a game. No banners, badges, resource icons, bright grass, cartoon trees or bouncing.

## 2. One engine

`frontend/src/map/engine/` exists and is tested. Extend it; do not replace it or change a contract without saying so in your report.

| File | Holds |
|---|---|
| `geo.ts` | Projection (EPSG:5070, km), Alaska and Hawaii insets, `LARGE` and `SMALL` hexagon grids, height scale |
| `camera.ts` | `MapCamera`: view, easing, zoom about the pointer, flights, `groundAt`, `screenOf`, `fit` |
| `engine.ts` | `MapEngine`: one instance for the whole application, draws on demand, blends modes and detail levels, hover and click |
| `gestures.ts` | Mouse, touch, wheel and keys |
| `shading.ts` | `shared` uniforms, `shade()` and `haze()`: one light for everything |
| `world.ts` | Terrain files, `World.ground(x, y)`, `World.regionAt(x, y)` |
| `layers.ts` | Every layer: name, group, evidence class, note for the legend, weight in each mode |
| `detail.ts` | What appears at which scale, and how large miniatures are |
| `types.ts` | `Layer`, `Frame`, `Hit`, `Label`, `Card` (tooltip facts), `Listed` (an entry of the "In view" list) |
| `../inputs.ts` | `Inputs`: everything on the map that comes from the API. The stage fetches and calls `set`; layers call `on` or `get` and never fetch. `ScenarioImpact`, `RegionMeasure`, `StormTrack`, `evidenceOf` |

three.js 0.188, WebGL 2, `ShaderMaterial` with the shared light. No MapLibre, no deck.gl, no map tiles, no glyph server, no key, no paid or hosted service. Everything the map needs is a static file.

**Coordinates.** Always convert with `project(lon, lat)`. One unit is one km. Real assets sit at their real position. Alaska (at 30% size) and Hawaii (at 115%) are moved into two frames off southern California, and a small caption says so.

**Heights** are eight times too tall. Everything that stands on the ground uses `ground()` and draws at `mix(z0, z1, uDetail) * uRelief`, so it stays on the surface when the hexagons change size and when the map goes flat.

## 3. Terrain files

Folder `data/geo/hex/`, served at `/geo/hex/`. Built by `tools/hexworld/`, from public-domain sources only (NLCD land cover, NOAA relief, the shapes already in `data/geo/`).

* `manifest.json`: see `Manifest` in `world.ts`. It lists sources with publisher, link, licence and date.
* `level0.bin`: every large hexagon of the grid (radius 24 km, about 1,500 km²), `level1.bin`: small hexagons (radius 8 km) that touch U.S. land, its lakes or the first 40 km of sea. Little-endian. Fields one after another in `fields` order, widest type first: `cell` u32, `elev` i16, `rough` i16, then `cover`, `relief`, `region`, `state`, `forest`, `urban`, `coast` as u8. Pad each field so the next one starts at a multiple of its size; field lengths follow from `count`, so choose the order so that no padding is needed, or make `count` a multiple of 4.
* Level 1 is sorted by chunk of 12 by 12 large hexagons. `chunks` gives start and count.
* `relief.webp`: grey hillshade on the map plane, exactly `EXTENT`, 2 km per pixel or finer, for the flat modes.
* A hexagon is land when at least half of it is land. A hexagon that holds a refinery or a port stays land when at least a fifth is land.
* `region` is the finest reporting region: P1A, P1B, P1C, P2, P3, P4, P5. It is the region of the state that covers most of the hexagon. For shading and clicks at a border the true state shape decides, not the hexagon.

## 4. Detail by scale

Scale means pixels per km at the centre. `detail.ts` holds these numbers; use them, do not write your own.

| Scale | View at 1,440 px | What the reader sees |
|---|---|---|
| under 0.35 | the country | Large tiles, mountains as soft ridges, forests as canopy, main rivers. Refining centres as one miniature each, with combined capacity. Regional stock gauges. The ten largest movements. Region names, a few cities. |
| 0.35 to 0.9 | several states | Refineries over 150,000 b/d on their own. Tree clumps, main pipelines, large ports, sea lanes with ships, state names. |
| 0.9 to 3 | one state | Every refinery. Terminals, rail, docks, platforms, single pumpjacks. Names and capacities. |
| 3 to 10 | a metropolitan area | Small hexagons. Units inside each plant are clear. Docks, tank farms, river names. |
| over 10 | a site | The selected plant with callouts for each unit and its reported capacity. Lights, steam, flare. |

Things appear by growing from the ground or fading in over a short range of scale, never by popping. Going from large to small hexagons takes a third of a second.

**Miniature size.** `unitKm(scale)` gives the footprint, in km, of a plant with 300,000 b/d. Everything else is a fixed ratio of it. Miniatures are far larger than life when zoomed out and shrink towards life as the reader zooms in. Refinery footprint follows the square root of reported crude capacity, so **area** follows capacity.

## 5. The look

Colours live in `src/map/palette.ts`. Start from these and tune by eye from screenshots.

| Thing | Start |
|---|---|
| Deep sea, shelf, shallow | `#0A1622`, `#0F2233`, `#16324A` |
| Farmland, grass, shrub, desert | `#34352A`, `#30362C`, `#38342B`, `#453A2B` |
| Broadleaf, evergreen, mixed forest | `#2A3A2C`, `#22332A`, `#27372B` |
| Wetland, urban, ice | `#24332F`, `#2E3236`, `#9AA7AF` |
| Hills, mountains, peaks | tint of the cover, slate `#3E444A`, slate with thin pale snow `#AEB8BE` |
| Canada and Mexico | `#1D2125`, relief only, no plants, no assets |
| Steel, pipework, tank wall, concrete pad | `#7C868D`, `#5E666C`, `#A9ADA8`, `#33383C` |
| Industrial light | `#FFB454`; hot core `#FFE2B0`; flare `#FF8A3C` |
| Product movement | `#35D0E6`; crude movement `#C4683A` |
| Alarm in scenarios | `#E5484D` |

* **Tiles**: solid hexagons with a fine bevel. The top face carries a quiet texture for its cover (plough lines, dune ripples, reeds). Each tile differs slightly in tone and turn, seeded by its cell number. Edges read as thin dark joints, not as a bright grid.
* **Sea**: navy, darker with depth, faint hexagon joints near the coast, a pale shallow rim, almost no movement.
* **Light**: one low sun in the north-west, cool sky, all through `shade()`. Haze towards the edge of the view through `haze()`.
* **Shadows**: every standing thing throws a soft flat shadow away from the sun, by drawing its shape pressed onto the ground. No shadow maps.
* **Lamps**: small emissive points plus additive sprites, and a faint amber pool on the ground around large plants. Light must look like light, not like a yellow outline.
* **Type**: IBM Plex Sans Condensed for names, IBM Plex Mono for figures. Never over busy ground without a dark halo.
* **Motion**: slow and small. Movement along lanes, ships, a nodding pumpjack, a flickering flare, thin steam. Nothing pulses to attract attention except a scenario outage beacon, once every two seconds.

`docs/DESIGN.md` still rules every panel, control, table and chart. Glow, texture, shadow and gradient are allowed **inside the map picture only**.

## 6. Miniatures

`src/map/miniatures/`. Original models, drawn in code from simple solids. No model, texture or picture comes from another project.

* `kit.ts` builds and merges solids (cylinder, cone, dome, box, beam, pipe run, truss, ladder, stair, sphere on legs) with colour and baked shade at creases.
* Vertex attributes: `position` (unit footprint: the model fits in a circle of radius 1, z up, base at 0), `normal`, `color`, and `aux` = shade, lamp strength, motion kind, phase.
* Three forms of each model: near (up to 2,500 triangles), middle (up to 500), far (up to 90, still recognisable as a silhouette).
* `batch.ts` draws many copies of one model: position, ground heights, size, turn, and a state of lamps, alarm, ghost, highlight. It culls, chooses the form by size on screen, adds the flat shadow and the lamp sprites.
* Lamp positions are part of each model.
* `src/dev/miniatures.html` shows every model at the sizes in the table above, turning slowly, with its triangle count.

Models: crude column, vacuum column, catalytic cracker, coker with drums under a derrick, hydroprocessing reactors, reformer with furnace, alkylation with spheres, hydrogen furnace, sulfur plant with its small yellow store, asphalt tanks, flare, cooling tower, pipe rack, control building; storage tank with floating roof, tank with a gauge window, sphere; jetty with loading arms, quay with a crane, tanker in three sizes, barge tow; jacket platform, floating production platform; pumpjack; rail loading rack with tank cars; pipeline pump station; ethanol plant; salt-cavern site.

**A refinery is assembled from the units it reports.** No coker in the EIA capacity report means no coker on the map. Counts and sizes follow reported unit capacity. Arrangement, tank count, flare and buildings are illustrative, and the legend says so. A closed or idle plant stands dark.

## 7. What each real thing becomes

| Data | On the map | Size or level |
|---|---|---|
| EIA refinery capacity | Miniature refinery at its coordinates | Reported capacity, units as reported |
| Weekly regional stocks | One tank group with gauge windows for each region, plus Cushing for crude | Fill = place of today's stock inside the region's own range; tick at the five-year average |
| Regional movements (monthly) | Ribbon along a representative corridor | Width = volume |
| Imports and exports | Sea lane to a named gateway at the edge of the map | Width = volume; one ship for each fixed amount of trade |
| Pipelines | Fine line at the real route | Moving marks only where a source states the direction |
| Ports, docks, terminals, rail | Miniature at its coordinates | Reported tonnage, storage or loading capacity where available |
| Offshore platforms (BOEM) | Miniature at its coordinates | Equal size |
| Waterways that carry petroleum (Army Corps of Engineers) | Quiet line along the real channel, dots where it only crosses open water. Off at first | Width = tonnage of the year |
| Market hubs | Sage disc at the place. With a public spot price it also gives the price and the gap to the Gulf Coast, for WTI to Brent. The others say "no public price". Off at first | Larger with a price of its own |
| Crude output by state | Pumpjacks inside real field outlines | One pumpjack = a fixed amount of reported output |
| Storm tracks (NOAA) | Track line | Category |
| Documented events | Pale diamond, or a storm sign, at the plant, the landfall or the town. An event of a whole region stands below its tank | Equal size |
| Figures that are unusual for the time of year | Small triangle above the tank of the region: up and teal for high, down and red for low | Equal size |
| Weather alerts (National Weather Service) | Pale disc in the middle of the areas under alert | Warnings larger than watches |

## 8. Honesty rules

1. No hexagon has an economic number. Clicking a tile selects its **reporting region**, and the panel names the region ("Reported for PADD 1B, Central Atlantic").
2. Shading always covers whole reporting regions, with one colour for each region.
3. Three line styles, the same everywhere: **observed** is a solid ribbon, **estimated** is long dashes, **illustrative** is dots. The legend shows all three whenever a movement is on screen. Text, not only style, names the class in every tooltip.
4. Ships are pictures of volume. Every ship tooltip says "Illustrative. Not a real vessel."
5. Speed of movement carries no meaning, and the legend says so.
6. If data is missing for a region or month, its gauge, ribbon or shade shows "no data" and never zero.
7. Scenario results carry the word "Scenario" on the map, in the tooltip and in the legend. Observed values stay visible beside them.
8. Every tooltip gives value, unit, period and source. Clicking opens the lineage or the refinery panel.

## 9. Modes

`layers.ts` sets which layers each mode shows. A mode change blends for half a second and touches nothing else: camera, product, region, date and scenario stay.

| Mode | Picture |
|---|---|
| Hex World | Everything in sections 4 to 7 |
| Terminal | True coastlines and borders on `#14181B` land with faint relief, one regional measure, refineries as circles by capacity, pipelines, terminals, counties when close |
| Fundamentals | Hexagons rise together as whole region plates, coloured by the chosen measure, with value and change written on each. Refineries stay as small marks |
| Flows | Quiet dark land; ribbons, lanes, pipelines, ports and nodes carry the picture |

The flat modes keep the reader's tilt. A **2D / 3D** button changes the tilt in any mode.

## 10. The component

```tsx
<MapStage preset="overview" | "full" | "flows" | "scenario" | "replay" | "specs" | "sourcing" | "network"
  height? measure? highlight? onSelect? />
```

* One engine for the application (`engineHost.ts`): the canvas moves between screens, so the camera survives and the world loads once.
* `overview` shows the picture, the mode selector and one line at the foot: what is out of the ordinary, and what the tanks and ribbons mean. Small frames show the picture and the mode selector only. `full` adds the layer panel, legend, time control, search and drawer.
* Mode, camera and switched layers live in the address bar (`map`, `at` for the date, `v` for the view) and the last mode is remembered on this computer.
* Controls follow `DESIGN.md`: mode selector at the top left, layers under it, legend at the lower left, zoom, tilt and north at the right, time along the bottom.
* Keys: `1` to `4` change mode, `L` layers, `R` home, `T` tilt, space plays time.
* A list "In view" gives keyboard and screen-reader users the same assets, sorted by capacity.
* Without WebGL 2, or when frames stay slow at the lowest quality, the map opens in Terminal and says why.

## 11. Speed

Measured on a laptop with Intel integrated graphics at 1920x1080, while other work was running: 0.5 million triangles 6.6 ms, 1.0 million 9.4 ms, 2.1 million 16.5 ms.

* At most 1.2 million triangles and 150 draw calls in any view, 12 ms of graphics time and 5 ms of script time a frame at 1920x1080.
* First complete picture within 2 seconds on that laptop, with at most 3 MB of files before it. It waits only for the programs of what it shows (`engine.prepare`). The terrain starts them before its files are here, from a tiny world with the same programs (`openTerrain`). Close up, large hexagons stay until the programs for the small ones are ready (`engine.isCoarse`).
* A still map without movement draws nothing. Ambient movement runs at 30 pictures a second and stops when the tab is hidden, when the reader pauses it, or when the system asks for less motion.
* Instancing for everything that repeats, culling by chunk, buffers changed only when data changes. No allocation in the frame loop.
* Quality falls by itself when frames are slow: pixel ratio, then shadows, then plants.

## 12. Free static hosting

The map runs from a plain web host, also in a sub-folder: no server code, no third-party request at run time. The public site (`tools/site/build_site.py`) stores the map files packed, in a folder whose name changes with their content. So fetch each one with `mapFile` or `mapUrl` from `src/api/files.ts`, never with an address of your own. A test looks for exceptions.

## 13. Testing the picture

* `src/dev/map.html` runs the engine alone. `window.engine` gives `camera`, `stats`, `freeze(seconds)`, `setMode`.
* `python tools/map_shots.py --round NAME [--views home,gulf,...] [--mode hex,...]` saves the standard views to `output/map/NAME/` and prints graphics time, triangles, draw calls and console errors for each.
* Test browsers must use the graphics chip: `--use-angle=d3d11 --ignore-gpu-blocklist --enable-gpu`. Without these flags Chromium draws in software, which is slow and proves nothing.
* Standard views are in `src/map/engine/places.ts`: home, gulf, houston, nyh, midwest, chicago, rockies, california, puget, permian, offshore, appalachia, insets.
* Look at every picture yourself. Compare it with section 1 and section 5, write down the three weakest things, fix them, and look again.

## 14. Done means

1. A stranger recognises the United States, its mountains, forests, deserts, rivers and coasts within a second, and says "this is about oil" within five.
2. Every refinery in the EIA report is on the map, at the right place, and opens its panel.
3. Forty known places (cities, river mouths, refineries) fall on the right hexagon, on land or water as in life.
4. The four modes switch without any movement of the camera, and shared state is identical before and after. A test proves it.
5. Region totals in tooltips equal the API to the last digit.
6. The budgets in section 11 hold in all standard views.
7. Every movement on screen has a class, and the legend explains it.
