# Building a workspace

Read `docs/DESIGN.md` first. This page lists every part you can use. `src/workspaces/balance` is a complete example, and `/src/dev/gallery.html` under `npm run dev` shows every chart and control with real data.

## Rules

1. Every figure goes through `Num`, `Delta`, `DataTable` or `format.ts`. Never call `toFixed` or `toLocaleString`.
2. Everything on screen sits in a `Panel`. The panel gives you the header, table view, CSV file and full screen.
3. Never import ECharts. Use `@/charts`. If a chart is missing, add a wrapper there in its own file and list it here.
4. Never write a colour. Pass a token name from `styles/tokens.css`, such as `"--current"`. Amber (`--accent`) means "selected" and nothing else. Text never takes a series colour.
5. Missing is `null` and prints `n/r`. Never turn it into zero. Use `n/a` for what no public source offers.
6. Give every figure its `ref` if the API sent one, so that a click opens its lineage.
7. Read product, region, date and mode from `useApp`. Keep your own settings in the address bar with `useParam`.
8. Never show old figures under a new name: see `useLabel`.

## A whole workspace

`src/workspaces/<name>/meta.ts` puts the screen in the navigation, the search box and the shortcut list. `index.tsx` is loaded when somebody opens it.

```tsx
// meta.ts                 G then "i" opens it. The icon is a path on a 16 by 16 grid, stroke only.
export default { id: "inventories", label: "Inventories", group: "Market", order: 50, key: "i", about: "Stocks against normal", icon: "M2 13V5M6 13V8M10 13V3M14 13V7" } satisfies WorkspaceMeta;
```
```tsx
// index.tsx
export default function Inventories() {
  const region = useApp((a) => a.region), at = useApp((a) => a.at), vocab = useVocab();
  const query = useApi("/api/seasonal", { key: `W.stocks_end.DISTILLATE.${region}`, at }), shown = useLabel(query, vocab.region(region)?.name ?? region);
  return (
    <Workspace title="Inventories" subtitle={shown}>
      <Panel title="Distillate stocks" unit="MMbbl" classes="REPORTED" stale={query.isPlaceholderData} source="EIA" date={query.data && period(query.data.at, "W")}>
        <Loaded query={query}>{(d) => <SeasonalChart label={`Distillate stocks, ${shown}`} data={d} />}</Loaded>
      </Panel>
    </Workspace>
  );
}
```

## Data and shared state

| Use | For |
|---|---|
| `useApi(path, query, { params, enabled, timeless, asOf, names })` | Read the API. Adds the point-in-time date. Keeps the last answer on screen while the next one loads (`isPlaceholderData`), except when the reader goes back in time: the old answer then knows too much and goes at once. `asOf` reads the answer as published by another date than the shared one. `names` keeps the old answer in any case, for names that do not change. Types: `Schema<"SeasonalChart">` from `@/api/client`. |
| `useLabel(query, label)` | The label that belongs to the answer on screen, until the new answer arrives. |
| `useRun(path)` | Run a calculation: `const run = useRun("/api/…"); run.mutate(body)`. |
| `remove(path, params)` | Delete something the user stored, such as an imported price series. From `@/api/client`. Clear the queries that used it afterwards. |
| `useParam("tab", "stocks")` | Like `useState`, but in the address bar. Name the choices: `useParam<"map" \| "table">("view", "map")`. `null` clears it. |
| `useApp((a) => a.product)` | Also `region`, `freq` ("M" or "W"), `at` (null = latest), `asOf`, `mode`, `refinery`, `scenario`, `hoverRegion`. |
| `useApp.getState()` | `set({ at })`, `open("map", { region: "P3" })`, `selectRegion(id)`, `selectRefinery(id)`, `hover(id)`, `explain(ref)`, `explainCalculation(c)`. |
| `useVocab()`, `usePeriod()`, `balanceGap(…)`, `laterDate(…)`, `inPlace(region)` | Names of products and regions; the latest and shown period; why there is no balance and what to offer; what to offer when figures start after the date on screen; "on the Gulf Coast". An offer is `{ label, patch }`: put `label` on a button that calls `set(patch)`. From `@/app/meta`. |
| `useForecast({ product, region })` | The months after the last report, in forecast mode, and the one on screen. `null` in the other modes. `note` says why there are none. From `@/app/forecast`. |
| `useScenarioHere({ product, region, at })` | The scenario that the reader shows across the application, for one market: its `result`, or `gap` with the reason why there are no figures and the nearest view that has them. `isCurrent` is false while a new answer is on its way: dim the old one. Null in the other modes. `useActiveScenario()` gives the result alone. From `@/app/scenario`. |
| `open("scenarios", { params: { outage: id } })` | The scenario lab with an outage of one refinery filled in. `open("scenarios", { scenario: "hurricane" })` opens a ready-made or saved one, and `{ params: { view: "reverse" } }` the reverse stress test. |
| `useWatchlist()`, `watchColumn(list, idOf)`, `<WatchButton list id label />` | The reader's watchlist, which the server keeps. The column puts a star in every row of a table, and the button is "Watch this" for one figure. A measure has the id of the server's catalogue, such as `stocks.DISTILLATE.P1`. Nothing appears for what cannot be followed. From `@/app/watch`. |
| `useFollow()`, `<Go link={item.link}>…</Go>` | Open the place that the server names beside a figure, on a click or as a real link in a text. From `@/app/links`. |
| `useShortcut("l", "Layers", run)` | A key that works while your component is on screen. The help sheet lists it. From `@/app/keys`. |

**Lineage.** A reference is text from the API, such as `balance:M.DISTILLATE.P1.imports@2026-09-30~avg` or `series:W.stocks_end.DISTILLATE.P1@2026-12-18`. References that start with `forecast:`, `nowcast:` or `score:` open the model, its ranges and its past misses. For a figure you work out in the browser, return a `Calculation` instead: title, value, unit, formula in words, and inputs with their own references. The `ref` of an input can also be a function that returns a `Calculation`, for an input that was itself worked out. `Num` and `Delta` take the same function as `lineage`. If the server worked the figure out and sent no reference, say so in `basis`. `text` prints a result that is not a number, such as "passed" for a rule. For a figure from a document or an assumption, give its `data_class` and its `sources` (`publisher`, `title`, `url`, `date`).

## Layout

```tsx
<Workspace title="Flows" subtitle="Distillate, Sep 2026" tools={<Button small>Reset</Button>} scroll>…</Workspace>
<PanelGrid columns="2fr 1fr" rows="1fr 220px">…panels…</PanelGrid>
<SplitPane id="flows" direction="column" initial={0.6} min={[200, 160]}>{top}{bottom}</SplitPane>
```
`SplitPane` remembers its position under `id`. `initial="content"` fits the first pane to what is in it, and `most={0.6}` keeps a long table from starting with more than that share. It takes exactly two children.

```tsx
<Panel title="Corridors" unit="kb/d" classes={["REPORTED", "ESTIMATED"]} note="Sep 2026" tools={<Segmented … />} source="EIA" date="Sep 2026" stale={loading}>…</Panel>
<Panel title="Notes" padded hug footer="Two sentences at most.">…text…</Panel>
```
In full screen a panel repeats the `subtitle` of its `Workspace`, because it covers the title of the screen. So put the product, region and date there, and not into `note`. `padded` adds space around text and forms. `hug` fits the content instead of filling the cell. `tools` move to a second line when the panel is narrow. `hideFooter` leaves the footer out where the panel beside it names the same source and date. Give both anyway, because the CSV file starts with the title, the label of its table, the source, the date and the data classes of the panel. So a panel with figures always names its `classes`: nobody sees the tags in a spreadsheet. `file="NYH ULSD, time of year"` names the file where the title alone would not say what it holds. For figures that no chart or table registers, call `usePanelData({ name, columns: [{ label, unit?, freq?, data_class? }], rows: () => [[…]] })` inside the panel, and it gets a CSV file and a table view.

## Figures

```tsx
<Num of={stats} showUnit />  <Num value={21.5} unit="MMbbl" lineage={ref} lead />  <Num value={null} unit="kb/d" missing="EIA withholds this figure." />
<Delta value={-10.5} unit="MMbbl" lineage={ref} />  <ClassTag of="ESTIMATED" />  <Sparkline label="Stocks, one year" values={v} reference={avg} />
```
`against={path}` draws a second line in a sparkline, one value for each of `values`, such as an expected path.
`<ClassTag of="YOURS" />`, also as the `classes` of a panel, marks prices from the reader's own file. The API files them under `REPORTED`, but BARREL cannot check them, so the tag says "Your file". Use it wherever a row has `kind: "import"`.
Give sparklines that are compared with each other the same `scale={[0, 100]}`. Otherwise each one fills its own height.
`Num` and `Delta` also take `digits` and `tip`. `text` prints other words for the figure, such as the server's own "27.5 MMbbl" inside a sentence. Use `lead` once in a panel at most. A figure takes the colour and weight of the text around it. In a sentence, put it in `<b>` and give `b` the colour `--ink-1`, so that the figure leads. Data classes are written in full: `REPORTED DERIVED ESTIMATED FORECAST SCENARIO UNAVAILABLE`.

From `format.ts`, for text: `num(v, unit)`, `some(v, unit)` for a volume that may be tiny ("<0.1", never "0.0"), `delta(v, unit)` with a sign, `withUnit(v, unit)`, `day`, `month`, `period(iso, freq)`, `shortDay`, `shortMonth`, `shortPeriod`, `span(start, end)` for "1 to 14 Jan 2027" and `shortSpan` for the same without the year, `moment(iso, zone?)`, `shortMoment(iso, zone?)` for a column of times, `countdown(ms)`, `ordinal(n)`, `scoreDigits(unit)` (the `digits` of a score: none), `inSentence(name)`, `atStart(phrase)`, `publisher(name)` ("EIA" for the whole name), `NOT_REPORTED`, `NOT_AVAILABLE`. The unit sets the decimals.

## Tables

```tsx
const columns: Column<Row>[] = [{ id: "name", header: "Region", width: 180, value: (r) => r.name }, { id: "stocks", header: "Stocks", unit: "MMbbl", width: 72, value: (r) => r.stocks.value, lineage: (r) => r.stocks.ref }];
<DataTable label="Stocks by region" columns={columns} rows={rows} rowKey={(r) => r.id} sortable selected={region} onSelect={(r) => selectRegion(r.id)} onHover={(r) => hover(r?.id ?? null)} />
```
* **Column:** `id header width value`, then as needed `unit` (text, or a function of the row), `hideUnit` (the panel already names the unit), `data_class` (such as `FORECAST`, where the columns differ: the CSV file says it in the heading), `group` (a heading over neighbours), `about` (header tooltip), `head` (your own content in place of the heading, such as the scale of a column of bars; the CSV file keeps the name), `align`, `pin: "right"`, `grow`, `digits` (a number, or a function of the row), `change` (sign and colour), `text`, `cell` (your own content), `rank` (what to sort by if the value gives the wrong order, such as High, Medium, Low), `lineage`, `onOpen` (with `canOpen` if some cells have nothing to open, and `apart` if a click must not choose the row as well), `tip`, `tone` (`low lower high higher`), `flag` (corner mark), `strong` (the current period: its figures and heading lead), `quiet` (it steps back: the periods before, or the average that others are measured against), `selected` (what the reader chose elsewhere, such as the period in the top bar: an amber line above the heading), `picture` (a small line without a figure of its own: not in the CSV file, and not to sort by).
* **Table:** `childrenOf` (rows, `null` while loading, or a sentence), `open` and `onOpenChange`, `sort`, `sectionOf` (a short name for rows that belong together, printed once in front of each run), `weight` (`total`, or `quiet` for a line beside the account or one without a barrel), `rowTip`, `empty`, `startRight` (newest columns first in view), `classOf` (the data class of a row, where the rows differ: the CSV file gets a column for it), `exportable={false}` if you offer your own file, `fileColumns` (every column, for the CSV file of a table that shows fewer when it is narrow), `wrapHead` (long headings take two lines, so columns can be as narrow as their figures).
* **What a click chooses:** `selected` with `onSelect` for a row. Add `follow` when a link or another panel can select a row that is out of sight. Where each cell is a subject of its own, such as a corridor in a table of origins and destinations, use `selectedCell={{ row, column }}` with `onOpen` on the columns, and leave out `onSelect`. `onOpen` on the first column then makes the name a link.
* **What points where:** `onHover` tells the rest of the screen which row the pointer is on, and `pointed={hoverRegion}` marks the row that the reader points at on the map or in a chart.
* The first column and the header stay in place. Words that do not fit their column show in full as a tooltip. Thousands of rows are fine. Memoise `columns` and `rows`.

## Controls

```tsx
<Button onClick={run}>Run scenario</Button>  <Button quiet small icon="reset">Reset</Button>  <IconButton icon="close" label="Close" onClick={close} />
<FileLink url={buildUrl("/api/balance/export.csv", { product })} tip="Ten years, with units">CSV</FileLink>  <TextButton onClick={show}>Show monthly</TextButton>
<Segmented label="Unit" value={unit} onChange={setUnit} options={[{ value: "bbl", label: "$/bbl" }, { value: "gal", label: "$/gal", disabled: true, tip: "No public price" }]} small />
<Tabs label="View" value={tab} onChange={setTab} options={[{ value: "board", label: "Board" }, { value: "arb", label: "Arbitrage" }]} />
<Select label="Region" prefix="Region" value={region} onChange={setRegion} options={[{ value: "P1", label: "East Coast (PADD 1)", group: "PADDs", hint: "1A to 1C" }]} />
<Combobox label="Find a refinery" placeholder="Name, site or operator" value={id} onChange={setId} options={options} clearable />
<NumberField label="Freight" value={freight} onChange={setFreight} unit="$/bbl" original={2.1} source="Assumption: typical spot rate" min={0} max={20} step={0.05} digits={2} />
<NumberBox small label="Freight, $/bbl" value={freight} onChange={(v) => setFreight(v ?? usual)} changed={freight !== usual} min={0} step={0.05} digits={2} width={44} />
<Slider label="Capacity lost" value={share} onChange={setShare} unit="%" original={50} source="Set by you" min={0} max={100} />
<Checkbox checked={skip} onChange={setSkip}>Leave out 2020</Checkbox>  <Legend items={[{ id: "a", label: "Observed", colour: "--current", mark: "line" }]} onToggle={toggle} />
<Calendar unit="week" value={at} min="2015-01-02" max={latest} onPick={setAt} />  <Kbd>L</Kbd>  <Icon name="search" size={14} />
```
* `NumberField` and `Slider` always show the default, its source and a way back. That is what makes an assumption visible.
* `<NumberBox … />` is the bare box, for a cell of a table or a row of inputs. The words beside it name the figure, say what it was and offer the way back. `value={null}` leaves it empty, with a `placeholder`, and `onChange(null)` says that the reader emptied it. In a `DataTable`, put it in `cell`: the box keeps its own keys.
* `<Slider compact … />` fits on one line of a table. The table then names each row, says once where the defaults come from, and has one button that brings them all back.
* Options may have `group`, `hint`, `colour`, `brief` (short name on the button), `words` (extra search words) and `disabled`.
* Legend marks: `line dash band faint square dot ring`.

## States and floating parts

```tsx
<Loaded query={query} rows={8} empty={(d) => !d.rows.length && <Empty title="No outages reported">EIA lists none for this month.</Empty>}>{(d) => <Table data={d} />}</Loaded>
{query.error && <ErrorNote error={query.error} onRetry={() => void query.refetch()} />}  <Skeleton rows={6} />  <Empty title="…" action={<Button>Show East Coast</Button>}>Why, and what would fill it.</Empty>
<Dialog title="Import prices" width={560} onClose={close} footer={<Button onClick={save}>Import</Button>}>…</Dialog>  toast("Saved barrel_prices.csv");  toast("The file has no date column.", { bad: true });  toast("The standard list is back.", { action: { label: "Undo", run: undo } });
<Popover anchor={ref} onClose={close} label="Layers">…</Popover>  <Tooltip text="Monthly, from EIA">{element}</Tooltip>
<MethodNotes parts={[{ title: "Method", lines: [data?.method] }, { title: "Limits", lines: data?.limitations }]} />   // the button "Method and limits" for the title bar or a panel, in the server's words
```
`ErrorNote` leaves out "Try again" when the server says that something does not exist. Then give it an `action`, a button to the nearest view that works. If the server names a page that shows what is missing (`error.see`), the note links to it. `<See at={error.see} />` is that link alone, for a sentence of your own: it stays empty when there is no page. When a request that failed works again, the shell repeats every other request that failed, so one "Try again" is enough. Any element can carry `data-tip="…"`. Use `data-tip-cut="full text"` on text that may be shortened: it appears only when the text did not fit. `dimmed(true)` is the class for content that is about to be replaced. `className="fades"` on a box of text that scrolls lets the lower edge fade while there is more below. `const [ref, size] = useSize<HTMLDivElement>()` measures the room inside an element, rounded down, so that what you draw at that size never calls for a scroll bar.

## Charts

All of them take `label` (required: a sentence for screen readers, the table and the file), `height` (default: fill the panel) and `link` (charts with the same name share a crosshair). Resizing, tooltips, table view, CSV, full screen and reduced motion are built in. Dates are period ends, as the API sends them. Memoise the data you pass. The labels of a scale all get the decimals of the finest one: 0.9 and 1.0.

```tsx
<LineChart label="Stocks in two regions" lines={data.lines} events={[{ date: "2021-02-13", end: "2021-02-19", label: "Freeze" }]} at={at} onPickDate={(d) => set({ at: d })} />
  // lines: { id, name, unit, dates, values, data_class?, colour?, dash?, width?, step?, points?, over?, digits? }[] (points: a dot for each value and no line; over: drawn over the others where they coincide, for the baseline that a scenario leaves and comes back to; digits: decimals in the tooltip, 0 for a score; part: the name of the whole, where several lines are parts of one quantity, such as published figures inside and outside a range: they share a row of the tooltip and a column of the table)   bands: { id, name, dates, low, high }[]   from, to, zero, scale, focus, onHover(id), legend={false} if the words beside it name the lines
  // until: the last date that was public on the date on screen. Gaps after it read "not public yet", and the table and the file end there
  // for charts above each other: the same gutter={44} on each lines up their dates, and dates={false} leaves them out of one
<SeasonalChart label="Distillate stocks, East Coast" data={answer} onPickDate={pick} />
  // data: the answer of /api/seasonal, or seasonOf(periods, values, freq, unit, at)   compact (small multiples), scale={sharedScale(allValues)}, zero
  // moves { name, unit, values, usual, average? } (builds and draws on the same weeks, under the lines)   gap (mark the distance to the average)
  // ahead { name, values, low, high, kinds?, estimates?, chosen? } (periods that are not reported yet, in amber with their 80% range. Start `values` at the last reading. `estimates` marks the months that have ended: their part of the line is dashed)
  // extra { name, values } (one more year, in amber, or white beside a forecast)   shade="percentiles" (10th to 90th and 25th to 75th instead of lowest to highest)   compact name="Midwest" (a small chart; the name goes into its tooltip)
<FanChart label="Stocks, 13 weeks ahead" unit="MMbbl" history={{ dates, values }} forecast={{ dates, median, low80, high80, low95, high95 }} />
  // season { dates, low, high, name? }, outcome { dates, values }, scenario { dates, values, name? }, scale, zero, onPickDate
  // name="Baseline: last value" (what the middle line is), compare={[{ id, name, dates, values, colour?, dash? }]} (the usual level, or somebody else's forecast), at (the date that the panels beside it are about)
<BarChart label="Imports by origin" unit="kb/d" horizontal categories={names} series={[{ id: "now", name: "Sep 2026", values, data_class: "REPORTED" }]} onPick={(category, series) => …} />
  // freq (when categories are dates), stacked, diverging (one series whose sign matters), line (a net line over the bars), at, scale={[0, 100]} for shares
  // zeros (a thin line on the axis for a reported zero, so that it differs from a period without a figure)
  // behind={[{ id: "week", name: "Weekly report", values }]} (figures that explain a bar and are not drawn: the tooltip, the table and the file list them)
<Waterfall label="Opening to closing stocks" unit="MMbbl" steps={[{ id: "open", label: "Opening", value: 20.9, type: "total" }, { id: "imports", label: "Imports", value: 2.9, type: "step" }]} />
  // step type: total, step, residual; details for the tooltip   smallest (hide steps that round to zero), selected, onPick(id)
  // In a low panel the smallest steps share one line, "3 smaller lines", so the names never touch and the sum still closes. A step of 15% of the largest or more is never among them. The table and the file name them all
  // leastHeight(steps, smallest): the pixels that the chart needs for the steps that matter, for the `min-height` of the box around it
<Sankey label="Where distillate came from and went" unit="kb/d" nodes={[{ id: "p3", name: "Gulf Coast" }, { id: "p1", name: "East Coast" }]} links={[{ id: "a", from: "p3", to: "p1", value: 728, estimated: true }]} />
  // node colour, note; link colour, note, details (the tooltip under the volume; without them it gives the share of both places), basis ("Derived", for the table), quiet (a large flow that is only the background)   selected, onPick({ kind: "node" | "link", id }), onHover(pick or null)
  // mark (outline the selected link and leave the others alone, for screens where one is always selected), highlight={new Set(["a"])} (links under the pointer in another panel)
  // share on a link: a percentage you worked out, printed after the first or last place and listed in the table; null for what is no part of the whole, such as a stock change
  // headings={["Came from", "", "Went to"]}, one for each column of nodes, or a function of how many columns there are
<Heatmap label="Stocks against average" unit="%" scale="deviation" limit={30} meaning="against the five-year average" columns={weeks} freq="W" rows={[{ id: "P1", label: "East Coast", values }]} />
  // scale "magnitude" runs from small to large   selected { row, column }, onPick(row, column), onHoverRow, highlight (outline one row), beside={week} (the figures of one column at the end of the rows, where cells are too small to hold their own), details(row, column), none="n/a" (for cells that nobody publishes), quiet(row, column) (cells that stay grey whatever their figure, such as a correlation that chance can reach)
  // middle={50} limit={50} digits={0} for percentiles: the grey middle moves to 50 and figures have no sign   without freq the columns are names, on two lines if they do not fit side by side
<Scatter label="Freight and flow" x={{ label: "Freight", unit: "$/bbl" }} y={{ label: "Flow", unit: "kb/d" }} points={[{ id: "2026-09", label: "Sep 2026", x: 2.1, y: 684, group: "now", named: true }]} />
  // groups { id, label, colour }[], fits { id, label, slope, start }[], selected, onPick(id), onHover(id)
<Tornado label="What moves the lowest stock most" unit="MMbbl" base={21.5} rows={[{ id: "days", label: "Length of outage", low: { input: "7 days", result: 22.4 }, high: { input: "30 days", result: 17.9 } }]} />
  // widest first   selected, onPick(id)
<StripChart label="Stocks and regime" line={{ id: "stocks", name: "Stocks against normal", unit: "%", dates, values }} strips={[{ id: "regime", name: "Regime", spans: [{ start: "2026-01-02", end: "2026-04-10", state: "Low stocks, falling", text: ["Low stocks, falling", "Low stocks"], colour: "--dev-3" }] }]} onPickDate={pick} />
  // a line over rows of states on one time axis. The first text that fits is printed   from, at, legend, details(date) for more tooltip lines
<PathChart label="Price after similar weeks" unit="%" steps={[0, 1, 2, 4, 8]} stepName="weeks after" paths={[{ id: "2011-12-16", name: "After 16 Dec 2011", values: [0, -0.1, 6.7, 3.8, 9.5] }]} middle={{ id: "middle", name: "Similar weeks, middle", values }} />
  // against { name, low, high, middle }: the usual range behind the paths   each="One earlier month" (what a thin line is)   focus, onPick(id), onHover(id), scale, legend={false}
<Histogram label="Lowest stock in 1,000 runs" unit="MMbbl" of="runs" values={lows} marks={[{ label: "Median", value: 19.2 }]} bins={24} />
```
A `BarChart` of more than 24 months marks the years instead of single months. Every chart except `FanChart` and `SeasonalChart` takes `empty`, the sentence to show when there is nothing to draw. Lines in different units do not share a chart: use two panels. More than 6,000 points switch to canvas by themselves.

**The map:** `<MapStage preset="overview" />` from `@/map/MapStage` reads the shared state by itself. A screen that plays weeks of its own gives it `history={{ data, storms, asOf }}` (`OwnHistory` in `@/map/data`): every dated figure on the map then comes from there, at the week of `useClock`, and the map asks for no later one. A screen with a filtered list of refineries gives it `preset="refineries"` and `plants={ids}`, a set of ids: the map then shows only those.
* **Send the reader to a place:** `useErrand.setState({ place: { value: "state/PA", label: "Pennsylvania", box } })` from `@/map/hud/errand`, then `useApp.getState().open("map")`. The map flies there as soon as it stands. `STATES` in `@/map/hud/states` has the boxes, and `hud/places.ts` finds every other place.
* **Trips to one market:** `preset="sourcing"` with `routes={…}` (`SourcingRoute[]` in `@/map/inputs`) draws the trips that a screen compares. A preset whose picture belongs to one screen has `own: true` in `LOOKS`: then no button leads to the full map, which would open without it.
* **The answer of a model:** `scenario={…}` takes the result of a scenario, or a ready `ScenarioImpact` for the date on screen. `word` is what the map prints beside a changed figure. `alone: true` draws only the movements that change, on a width scale of their own. `preset="network"` shows nothing else over a `measure` of the screen, with fewer barrels in red.
* **Areas of a law:** `preset="specs"` with `areas={…}` (`AreaMap` in `@/map/inputs`) colours groups of counties, writes a short figure on each, and outlines the chosen one. While `lit` is set, the others step back. The colour `null` is the hatch: not known. `onSelect` gets a hit of the kind `area`.
* **What it opens on:** `places={[{ lon, lat }]}` frames these places instead of the whole country, also after a click on Home.
**Colours for data:** `productColour("JET")` for products, `seriesColour(i)` for anything else, `deviationColour(v, limit)` and `magnitudeColour(v, max)` for cells.
**Same season:** `normal(sameSeason(periods, values, freq, at))` gives the five-year average and range by the server's rule, or `null` if fewer than three years were reported.

## Files the shell finds by itself

| File in `src/workspaces/<name>/` | Default export | Effect |
|---|---|---|
| `search.ts` | `{ group, load }: SearchSource` | Its items appear in the search box. Types in `@/app/search`. |
| `RegionSection.tsx` | component with `{ product, region }` | A section in the region panel. `export const first = true` puts it before the published figures. |
| `balance-columns.ts` | hook, `UseExtraColumns` | Columns at the right of the workbook, for a forward month or a scenario. Types in `@/workspaces/balance/extensions`. |
| `strip.ts` | hook, `(BalanceQuery) => StripScenario \| null` | Scenario figures in the balance strip. Types in `@/app/strip`. |
| `refineries/RefineryPanel.tsx` | component with `{ id }` | The refinery view in the right-hand panel. |

`modes: ["scenario"]` in `meta.ts` adds a mode to the switch in the top bar. It is set already for `forecasts` and `scenarios`.

## The public site

BARREL also runs as [a website without a server](../../../ARCHITECTURE.md#the-public-website). A screen needs little for that:

* `useApi`, `post` and `useRun` work as always. The answers come from saved files or from the engine in the reader's browser. If a screen asks for something new when it opens, add the request to `tools/site/requests.json`, or every visitor waits for the engine. `python tools/site/visit.py output/site` names what is missing.
* A file that the server makes: `<FileLink url={buildUrl(…)}>` from `@/app/FileLink`, not a link of your own. A file of the map: `mapFile("base/rivers.geojson")` or `mapUrl("hex/relief.webp")` from `@/api/files`.
* `SNAPSHOT` from `@/api/snapshot` is true there. Leave out what needs a server or the reader's own copy of BARREL, such as the refresh button. `onlyOnSite: true` in `meta.ts` marks a screen that only the website has.
* On a phone (up to 760 px wide) the screen scrolls, and panes and panels stand below each other. `PanelGrid`, `SplitPane`, `Panel` and `DataTable` do that by themselves. A grid of your own needs a rule for `@media (max-width: 760px)`.

## Check your work

```
npm run types                                                      types from the server
npx tsc --noEmit        npx vitest run
python ../tools/heavy.py -- npm run build
python ../tools/heavy.py -- python ../tools/shots.py --out DIR --size 1440x900 --size 1920x1080 --size 2560x1440 "/inventories?r=P1"
```
`shots.py` starts the server, waits for the data, saves the pictures and lists console errors, failed requests, overflow, cut text and controls that cover each other. `--script steps.py` runs `run(page, shot)` first, so you can press every button. `--scrollbars` shows the scroll bars that a reader has and a browser without a window hides. Then open the pictures and look at them. If the type check stops at a file that somebody else is still writing, `npx vite build` builds without it.
