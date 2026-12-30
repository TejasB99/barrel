# BARREL design system

Read this before you write any interface code.

## 1. The idea

BARREL is an instrument, not a dashboard. It should feel like a survey chart laid on a trading desk: graphite surfaces, hairline rules, condensed type, figures that line up. The data supplies the colour. Everything else stays quiet.

One element makes it recognisable: the **balance strip**. It sits under the top bar on every screen and states the accounting identity for the selected product and region:

`Opening 20.9  +  Supply 1,049  −  Disposition 1,029  =  Closing 21.5 MMbbl   Residual 0.0`

Each figure opens its lineage. In scenario mode the strip shows the shocked figures with the difference beside them. It says what the product believes: everything here connects to one balance.

## 2. Never

* No grid of large metric cards. No hero numbers with a small label underneath repeated four times.
* No gradients, glows, glass, drop shadows on panels, or corner radius above 3 px. The picture inside the map frame is the one exception: `HEX_WORLD_SPEC.md` sets its rules.
* No emoji. No decorative icons beside headings. No decorative charts.
* No all-caps headings. No marketing sentences, greetings, or explanations of what a chart is "for".
* No placeholder, "coming soon" or button that does nothing. If it is not finished, it is not on screen.
* No dual-axis charts. No rainbow scales. No number printed on every point.
* No loading spinner that blocks the screen: keep the old data visible and dim it slightly.

## 3. Colour tokens (dark only; the printed brief has its own light stylesheet)

| Token | Value | Use |
|---|---|---|
| `--bg-0` | `#0A0C0E` | water, page background |
| `--bg-1` | `#101316` | panels, chart surface |
| `--bg-2` | `#161A1E` | table headers, inputs, raised rows |
| `--bg-3` | `#1E2429` | hover, selected row |
| `--line-1` | `#232A30` | hairlines |
| `--line-2` | `#36414A` | strong separators, input borders |
| `--ink-1` | `#E6E9EB` | figures, headings |
| `--ink-2` | `#A9B2B9` | labels, body |
| `--ink-3` | `#7C8791` | captions, units, missing values |
| `--accent` | `#E0A33A` | selection, focus ring, active tab. Nothing else |
| `--current` | `#4CC3D2` | the current year or the observed line |
| `--below` | `#D4605A` | negative change, below normal, disruption |
| `--above` | `#3FA9B8` | positive change, above normal |

**Products** keep one colour everywhere. This set passed the colour-blind and contrast checks on `--bg-1` in this order: distillate `#1FA3B3`, gasoline `#C98A1E`, jet `#9B82EA`, crude `#C4683A`, ULSD `#3D8FE0`, ethanol and biofuels `#7E9B2F`, residual fuel `#C06BC0`.

**Deviation from normal** (diverging, for maps and heatmaps): deep `#B5443E`, `#8C3F3B`, `#5C3836`, neutral `#2A3036`, `#24505A`, `#2A7684`, `#38A3B5`. Low stocks are red, high stocks are teal. The middle is always grey.
**Magnitude** (sequential): `#1A2A30`, `#1E4350`, `#246272`, `#2C8496`, `#46A9BA`, `#86CDD8`.

**Refinery status** always has a shape as well as a colour: verified operating `#4FA36B` filled circle; verified partial outage `#E0A33A` half circle; verified shutdown `#D4605A` cross; unknown `#7C8791` ring. Unknown is the normal state. Never infer status.

**Data class** shows as a small letter tag with a tooltip: `R` reported, `D` derived, `E` estimated, `F` forecast, `S` scenario, `U` unavailable. Line style carries it too: solid for reported and derived, dashed for estimated, amber with a fan for forecast, `#E07A6E` for a scenario against `--current` for its baseline.

Text never takes a series colour. Put a coloured mark beside it.

## 4. Type

`IBM Plex Sans Condensed` for everything, 400, 500 and 600. `IBM Plex Mono` only for series identifiers and formulas. Bundle the fonts: no network requests. Figures use `font-variant-numeric: tabular-nums` and align right.

| Role | Size / line | Weight |
|---|---|---|
| Table and controls | 12 / 16 | 400 |
| Body, labels | 13 / 18 | 400 |
| Panel title | 13 / 18 | 600 |
| Workspace title | 17 / 22 | 600 |
| Lead figure, at most one per panel | 22 / 26 | 500 |
| Caption, axis | 11 / 14 | 400 |

Sentence case throughout. Units appear once, in the column or panel header, in `--ink-3`.

## 5. Numbers

| Quantity | Format |
|---|---|
| Flows | kb/d, no decimals from 100 up, one below 100 |
| Stocks | MMbbl, one decimal, two below 10 |
| Percent, days | one decimal |
| Prices | $/bbl two decimals, $/gal four, c/gal two |
| Change | explicit sign: `+1.2`, `−0.8` with a true minus sign (U+2212) |
| Not reported by EIA | `n/r` in `--ink-3`, with the reason in a tooltip |
| Not available from public sources | `n/a` |

Never print a zero for a missing value. All formatting goes through `ui/format.ts`.

## 6. Layout

```
┌ top bar 40 px: BARREL · product · region · date · Historical|Forecast|Scenario · search · data freshness · settings ┐
├ balance strip 28 px ──────────────────────────────────────────────────────────────────────────────────────────────────┤
│ nav 184 px  │  workspace                                                              │  context panel 340 px (region, │
│ (44 px when │  panels on a grid with 1 px gaps drawn as hairlines,                    │  refinery or lineage; closes)  │
│ collapsed)  │  no floating cards                                                       │                                │
└─────────────┴───────────────────────────────────────────────────────────────────────────┴────────────────────────────────┘
```

* Panels touch. Hairlines divide them. A panel has a 28 px header: title, class tags, unit, then actions on the right (table view, CSV, full screen).
* Table rows are 24 px. Header row and first column stay in place when scrolling.
* Works at 1440x900 without horizontal scrolling. Uses the extra room at 1920x1080 and 2560x1440: more columns and taller charts, not larger type.
* Splitters are draggable and remember their position.
* The context panel opens beside the workspace, never over it, at 1440 px and wider.

## 7. Charts

Built on ECharts through the wrappers in `src/charts/`. Workspaces never call ECharts directly.

* Seasonal chart: current year `--current` 2 px; previous year `--ink-2` 1.25 px; five-year average `--ink-3` dashed; five-year range band; ten-year range band, fainter. Label lines at their right end.
* Every chart: crosshair and tooltip, units in the header, source and date in the footer, table view, CSV, full screen.
* Grid lines `--line-1`, horizontal only. Axis text 11 px `--ink-3`. No chart border. No chart title inside the plot.
* Forecast fan: 80% band at 0.20 opacity, 95% band at 0.10, median 2 px amber. A thin vertical rule marks the last observation.
* Transitions 200 ms or less, and none when the system asks for reduced motion.
* Clicking a table row or chart point selects the matching place on the map.

## 8. Map

The map has four modes: Hex World (default), Terminal, Fundamentals and Flows. `HEX_WORLD_SPEC.md` is binding for all of them. The rest of this section describes **Terminal** mode, and its colours for measures and flows apply in every mode.

Water `--bg-0`, land `#14181B` with a faint hillshade, state lines `#2A3238` hairline, PADD borders `#55626C` 1.25 px, coastline `#3A454D`. Labels 11 px `--ink-2` with a dark halo, fading in by zoom. Refineries are circles whose **area** is proportional to crude capacity. Flow width is proportional to volume. Observed flows are solid with small moving dashes; modelled flows are dashed and labelled. Route lines between regions are schematic and say so. The legend lists only the layers that are on.

## 9. Interaction

* Product, region, date, mode, refinery and scenario are shared state and live in the address bar, so any view can be bookmarked.
* Every figure with a lineage reference is clickable. The cursor and a dotted underline on hover show it.
* Keys: `/` search, `[` and `]` step one period, `L` layers, `R` reset the map, `F` full-screen panel, `?` shortcuts, `Esc` close, `G` then a letter to change workspace.
* Focus is always visible. All controls work from the keyboard. Icons without text have a label.

## 10. Words

Plain English. Name things as a trader would: "Net receipts", "Implied demand", "Days of supply". Buttons say what happens: "Run scenario", "Export CSV". Errors say what went wrong and what to do. Empty states say why there is nothing and what would fill it. Never claim more than the data shows: "Stocks are 19% below the five-year average", not "The market is critically short".

## 11. Code structure

```
frontend/src/
  api/        client.ts, hooks.ts, schema.d.ts (generated by `npm run types` from the server's OpenAPI file)
  app/        shell, top bar, nav, balance strip, context panel, store.ts, url.ts, keys.ts
  ui/         components and format.ts
  charts/     ECharts wrappers and theme
  map/        MapStage, layers, legend
  workspaces/<name>/meta.ts    id, label, group, order, icon, key
  workspaces/<name>/index.tsx  default export, loaded on demand
```

The shell discovers workspaces with `import.meta.glob`. A folder without `index.tsx` does not appear in the navigation. Nobody edits a shared file to add a workspace.
