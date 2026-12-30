import { describe, expect, it } from "vitest";
import { alertsAt, drawingOf, figuresAt, marksOf, newsUntil, routesAt, stormsOf, whenOf } from "./facts";
import type { Frames } from "./time";

const N = 6, weeks = ["2017-08-11", "2017-08-18", "2017-08-25", "2017-09-01", "2017-09-08", "2017-09-15"];
const none = Array.from({ length: N }, () => null);
/** Six weeks around a storm. Every figure after the fourth week would give the end away. */
const frames = {
  mode: "blind", product: "DISTILLATE", product_name: "Distillate fuel oil", unit: "MMbbl", dates: weeks, released: weeks.map((d) => new Date(Date.parse(d) + 5 * 86_400_000).toISOString().slice(0, 10)),
  clocks: weeks.map((d) => new Date(Date.parse(d) + 5.6 * 86_400_000).toISOString()),
  stocks: [{ id: "P3", key: "W.stocks_end.DISTILLATE.P3", values: [40, 41, 42, 43, 60, 80], change: [1, 1, 1, 1, 17, 20], deviation_pct: [-10, -8, -6, -4, 30, 70], average: [45, 45, 45, 45, 46, 47], usual_low: [38, 38, 38, 38, 39, 39], usual_high: [50, 50, 50, 50, 51, 52] }], totals: [],
  lines: [
    { measure: "production", label: "Production", region: "P3", unit: "kb/d", key: "W.refinery_production.DISTILLATE.P3", data_class: "REPORTED", parts: [], values: [2600, 2650, 2700, 1900, 1500, 1700] },
    { measure: "stock_change", label: "Stock change", region: "P3", unit: "kb/d", key: null, data_class: "DERIVED", parts: [], values: [143, 143, 143, 143, 2429, 2857] },
    { measure: "biofuel", label: "Biofuel production", region: "P3", unit: "kb/d", key: "x", data_class: "REPORTED", parts: [], values: none },
    { measure: "utilization", label: "Refinery utilization", region: "US", unit: "%", key: "W.utilization.CRUDE.US", data_class: "REPORTED", parts: [], values: [95, 96, 95, 80, 78, 83] },
  ],
  flow_unit: "kb/d", utilization: [], tightness: [{ region: "P3", data_class: "DERIVED", values: [20, 21, 25, 40, 70, 90] }], weather: [], prices: [{ id: "ULSD_USGC", name: "ULSD, Gulf Coast", unit: "$/gal", key: "D.price_spot.ULSD.USGC", kind: "price", data_class: "REPORTED", formula: null, parts: [], values: [1.6, 1.62, 1.65, 1.8, 1.75, 1.7], days: ["2017-08-14", "2017-08-21", "2017-08-28", "2017-09-01", "2017-09-11", "2017-09-18"] }],
  months: ["2017-05-31", "2017-06-30"], month_released: ["2017-07-31", "2017-08-31"], month_of_week: [0, 0, 0, 1, 1, 1],
  balances: [{ region: "P3", line: "production", label: "Production", unit: "kb/d", key: "M.DISTILLATE.P3.production", data_class: "REPORTED", values: [2800, 2850] }],
  movements: [
    { id: "a", kind: "domestic", origin: "P3", destination: "P1", origin_name: "Gulf Coast", destination_name: "East Coast", data_class: "REPORTED", values: [800, 900] },
    { id: "b", kind: "export", origin: "P3", destination: "MEXICO", origin_name: "Gulf Coast", destination_name: "Mexico", data_class: "DERIVED", values: [300, 1000] },
    { id: "c", kind: "domestic", origin: "P2", destination: "P4", origin_name: "Midwest", destination_name: "Rocky Mountain", data_class: "REPORTED", values: [50, 60] },
  ],
  alerts: [{ region: "P3", measure: "production", direction: "low", label: "Production", unit: "kb/d", text: "Gulf Coast production: far below normal." }, { region: "US", measure: "stocks", direction: "low", label: "Inventories", unit: "MMbbl", text: "US stocks: far below normal." }], alerts_at: [[], [], [1], [1, 0], [], []],
  alert_figures: { values: [[], [], [130], [131, 1900], [], []], usual: [[], [], [150], [151, 2700], [], []], fading: [[], [], [false], [true, false], [], []], data_class: "DERIVED" },
  events: [], storms: [], storm_source: "NOAA",
} as unknown as Frames;

describe("the table of what was known", () => {
  const rows = figuresAt(frames, "P3", 2), row = (id: string) => rows.find((r) => r.id === id)!;
  it("holds the figures of the week on screen, with the change since the week before", () => {
    expect([row("stocks").value, row("stocks").change, row("stocks").published]).toEqual([42, 1, "2017-08-30"]);
    expect([row("deviation").value, row("deviation").change]).toEqual([-6, 2]);
    expect([row("line:production").value, row("line:production").lineage]).toEqual([2700, "series:W.refinery_production.DISTILLATE.P3@2017-08-25"]);
  });
  it("takes months only when EIA had published them", () => {
    expect([row("month:production").value, row("month:production").period, row("month:production").change]).toEqual([2800, "2017-05-31", null]);
    expect(figuresAt(frames, "P3", 3).find((r) => r.id === "month:production")!.value).toBe(2850);
  });
  it("leaves out a line that was never reported, and says how a derived figure was worked out", () => {
    expect(rows.some((r) => r.id === "line:biofuel")).toBe(false);
    const change = row("line:stock_change").lineage;
    expect(typeof change === "function" && change().inputs.map((i) => [i.value, i.ref])).toEqual([[42, "series:W.stocks_end.DISTILLATE.P3@2017-08-25"], [41, "series:W.stocks_end.DISTILLATE.P3@2017-08-18"]]);
  });
  it("names the day of a price", () => expect([row("price:ULSD_USGC").period, row("price:ULSD_USGC").lineage]).toEqual(["2017-08-28", "series:D.price_spot.ULSD.USGC@2017-08-28"]));
  it("writes places short in the column and whole in the tooltip", () => expect([row("price:ULSD_USGC").name, row("price:ULSD_USGC").about]).toEqual(["ULSD, USGC", "ULSD, Gulf Coast. The last price that EIA had published."]));
  it("gives a score no decimals, and leads to its parts", () => expect([row("tightness").value, row("tightness").digits, row("tightness").lineage, row("tightness").data_class]).toEqual([25, 0, "score:tightness.DISTILLATE.P3@2017-08-25", "DERIVED"]));
  it("shows both figures behind the distance from the average", () => {
    const origin = row("deviation").lineage, c = typeof origin === "function" ? origin() : null;
    expect([c?.value, c?.unit, c?.inputs.map((x) => [x.value, x.ref])]).toEqual([-6, "%", [[42, "series:W.stocks_end.DISTILLATE.P3@2017-08-25"], [45, "series:W.stocks_end.DISTILLATE.P3@2017-08-25~avg"]]]);
  });
  it("ends the small line of every figure at the week on screen", () => {
    expect(row("stocks").path).toEqual([40, 41, 42]);
    expect(row("month:production").path).toEqual([2800]);
  });
});

describe("figures that BARREL works out", () => {
  const spread = { id: "ULSD_NYH_USGC", name: "NYH \u2212 USGC ULSD", unit: "c/gal", kind: "spread", key: null, data_class: "DERIVED", formula: "NYH ULSD \u2212 USGC ULSD", values: [2, 2, 1, -1.5, 1, 1], days: weeks,
    parts: [{ label: "NYH ULSD", key: "D.price_spot.ULSD.NYH", weight: 1, values: [0, 0, 0, 181.2, 0, 0] }, { label: "USGC ULSD", key: "D.price_spot.ULSD.USGC", weight: -1, values: [0, 0, 0, 182.7, 0, 0] }] };
  const pump = { id: "RETAIL_DIESEL", name: "Diesel at the pump, US average", unit: "$/gal", kind: "retail", key: "W.price_retail.RETAIL_DIESEL.US", data_class: "REPORTED", formula: null, parts: [], values: [2.6, 2.6, 2.6, 2.75, 2.8, 2.8], days: [] };
  const of = (prices: object[], region = "P3", more: object = {}) => figuresAt({ ...frames, prices, ...more } as unknown as Frames, region, 3), origin = (r: ReturnType<typeof of>[number] | undefined) => (typeof r?.lineage === "function" ? r.lineage() : r?.lineage);
  it("lists the prices inside a difference, on the day of the difference", () => {
    const c = origin(of([spread]).find((r) => r.id === "price:ULSD_NYH_USGC"));
    expect(typeof c === "object" && c && [c.formula, c.inputs.map((x) => [x.label, x.value, x.ref])]).toEqual(["NYH ULSD \u2212 USGC ULSD", [["Plus NYH ULSD", 181.2, "series:D.price_spot.ULSD.NYH@2017-09-01"], ["Minus USGC ULSD", 182.7, "series:D.price_spot.ULSD.USGC@2017-09-01"]]]);
  });
  it("dates a pump price with its Monday, and says that a weekly average is one", () => {
    const rows = of([pump, { ...frames.prices[0], days: [], data_class: "DERIVED" }]), diesel = rows.find((r) => r.id === "price:RETAIL_DIESEL")!, spot = rows.find((r) => r.id === "price:ULSD_USGC")!, c = origin(spot);
    expect([diesel.period, diesel.lineage]).toEqual(["2017-08-28", "series:W.price_retail.RETAIL_DIESEL.US@2017-08-28"]);
    expect([spot.data_class, spot.published, typeof c === "object" && c?.formula]).toEqual(["DERIVED", null, "Average of EIA's daily prices from 28 Aug 2017 to 1 Sep 2017"]);
  });
  it("adds the stocks that a crude trader follows, in their own region and in the country", () => {
    const hubs = { stocks: [...frames.stocks, { ...frames.stocks[0], id: "CUSHING", key: "W.stocks_commercial.CRUDE.CUSHING", values: [59, 58, 57, 56, 55, 54] }] };
    expect([of([], "US", hubs), of([], "P2", hubs), of([], "P3", hubs)].map((rows) => rows.find((r) => r.id === "hub:CUSHING")?.value)).toEqual([56, 56, undefined]);
    expect([drawingOf({ ...frames, ...hubs } as Frames, "P2", "hub:CUSHING", 3, true)!.title, drawingOf({ ...frames, ...hubs } as Frames, "P2", "hub:CUSHING", 3, true)!.place]).toEqual(["Cushing stocks", null]);
  });
  it("means one thing by a change, for the weather too, and names the region that the weather is about", () => {
    const sky = { weather: [{ region: "P1", data_class: "DERIVED", hdd: [0, 0, 0, 0, 0, 0], hdd_usual: [0, 0, 0, 0, 0, 0], cdd: [90, 91, 92, 80, 94, 95], cdd_usual: [85, 85, 85, 86, 85, 85] }] };
    expect(of([], "P1A", sky).filter((r) => r.section === "Weather").map((r) => [r.name, r.value, r.change, r.data_class])).toEqual([["Cooling degree days, East Coast", 80, -12, "DERIVED"], ["vs the usual week", -6, -13, "DERIVED"]]);
    expect(drawingOf({ ...frames, ...sky } as Frames, "P1A", "weather:cdd", 3, true)!.place).toBe("P1");
  });
});

describe("the chart", () => {
  const values = (d: ReturnType<typeof drawingOf>, id: string) => d!.lines.find((l) => l.id === id)?.values;
  it("ends at the week on screen in blind mode, and its scale gives nothing away", () => {
    const d = drawingOf(frames, "P3", "stocks", 3, true)!;
    expect(values(d, "value")).toEqual([40, 41, 42, 43, null, null]);
    expect(d.lines.some((l) => l.id === "later")).toBe(false);
    expect(d.scale[1]).toBeLessThan(60);
    expect(d.at).toBe("2017-09-01");
  });
  it("shows the usual range ahead, because earlier years are known", () => expect(values(drawingOf(frames, "P3", "stocks", 1, true), "usual")).toEqual([45, 45, 45, 45, 46, 47]));
  it("draws with hindsight what followed as a line of its own, on one fixed scale", () => {
    const early = drawingOf(frames, "P3", "stocks", 1, false)!, late = drawingOf(frames, "P3", "stocks", 4, false)!;
    expect(values(early, "value")).toEqual([40, 41, null, null, null, null]);
    expect(values(early, "later")).toEqual([null, 41, 42, 43, 60, 80]);
    expect(early.scale).toEqual(late.scale);
  });
  it("uses months for a monthly figure, up to the newest public one", () => {
    const d = drawingOf(frames, "P3", "month:production", 2, true)!;
    expect([d.lines[0]!.dates, d.lines[0]!.values, d.at]).toEqual([["2017-05-31", "2017-06-30"], [2800, null], "2017-05-31"]);
  });
  it("draws a route by month, from zero, and only where it touches the region", () => {
    const d = drawingOf(frames, "P3", "route:a", 3, true)!;
    expect([d.title, d.unit, d.lines[0]!.values, d.scale[0]]).toEqual(["Gulf Coast to East Coast", "kb/d", [800, 900], 0]);
    expect([drawingOf(frames, "P2", "route:a", 3, true), drawingOf(frames, "US", "route:c", 3, true)?.title]).toEqual([null, "Midwest to Rocky Mountain"]);
  });
  it("draws nothing for a figure that is not there", () => expect([drawingOf(frames, "P1B", "stocks", 2, true), drawingOf(frames, "P3", "line:exports", 2, true)]).toEqual([null, null]));
});

describe("events, news and storms", () => {
  const event = (id: string, from: number, more: object = {}) => ({ id, title: id, kind: "market", from_frame: from, to_frame: 5, first_public: null, updates: [{ frame: from, date: weeks[from], public: weeks[from], text: `${id} begins`, source: null, url: null }], ...more });
  const events = [event("storm", 2, { updates: [{ frame: 2, date: "2017-08-25", public: "2017-08-25", text: "Landfall", source: null, url: null }, { frame: 4, date: "2017-09-05", public: "2017-09-05", text: "Plants restart", source: null, url: null }] }), event("fire", 4, { kind: "refinery" }), event("old", 0)] as unknown as Frames["events"];
  const mark = (i: number, isBlind: boolean) => marksOf(events, i, isBlind, (n) => n * 100, 600, 2, () => 40);
  it("lists only news that was out, the newest first", () => {
    expect(newsUntil(events, 3, true).map((n) => n.text)).toEqual(["Landfall", "old begins"]);
    expect(newsUntil(events, 4, true).map((n) => n.text)).toEqual(["fire begins", "Plants restart", "Landfall", "old begins"]);
  });
  it("puts a fact under its own date with hindsight, and under the day it came out in blind mode", () => {
    const late = [event("storm", 2, { updates: [{ frame: 2, date: "2017-08-23", public: "2018-05-09", text: "First watch", source: null, url: null }, { frame: 2, date: "2017-08-25", public: "2017-09-11", text: "Runs before the storm", source: null, url: null }] })] as unknown as Frames["events"];
    expect(newsUntil(late, 2, false).map((n) => [n.text, whenOf(n, false)])).toEqual([["Runs before the storm", "2017-08-25"], ["First watch", "2017-08-23"]]);
    expect(newsUntil(late, 2, true).map((n) => whenOf(n, true))).toEqual(["2018-05-09", "2017-09-11"]);
  });
  it("says that an event became known, even when no fact came out that week", () => {
    const quiet = [event("storm", 2, { start: "2017-08-26", first_public: "2017-08-23", updates: [{ frame: 3, date: "2017-09-01", public: "2017-09-01", text: "Plants shut", source: null, url: null }] })] as unknown as Frames["events"];
    expect(newsUntil(quiet, 2, true).map((n) => [n.text, n.date])).toEqual([["First public report.", "2017-08-23"]]);
    expect(newsUntil(quiet, 3, false).map((n) => [n.text, n.date])).toEqual([["Plants shut", "2017-09-01"], ["It begins.", "2017-08-26"]]);
    expect(newsUntil(quiet, 1, true)).toEqual([]);
  });
  it("marks an event in blind mode only once it is known, and never how long it will last", () => {
    expect(mark(3, true).map((m) => [m.event.id, m.to])).toEqual([["storm", null]]);
    expect(mark(3, false).map((m) => [m.event.id, m.to])).toEqual([["storm", 5], ["fire", 5]]);
  });
  it("gives marks in the same weeks rows of their own", () => expect(new Set(mark(4, false).map((m) => m.lane)).size).toBe(2));
  it("puts an event without room for its name on the axis, and never on the name of another one", () => {
    const crowd = ["a", "b", "c", "d"].map((id) => event(id, 2)) as unknown as Frames["events"];
    expect(marksOf(crowd, 4, true, (n) => n * 100, 600, 2, () => 40).map((m) => m.lane)).toEqual([0, 1, null, null]);
  });
  it("cuts a storm's track at the frame, and keeps the same list while nothing changes", () => {
    const storms = [{ id: "AL09", name: "Harvey", from_frame: 2, points_shown: [1, 2, 2, 2], points: [[-94, 26, 50, "2017-08-24T12:00:00Z"], [-97, 28, 115, "2017-08-26T03:00:00Z"], [-93, 30, 40, "2017-08-30T09:00:00Z"]] }];
    const at = stormsOf({ ...frames, storms } as unknown as Frames);
    expect([at(1).length, at(2)[0]!.points.length, at(3)[0]!.points.length]).toEqual([0, 1, 2]);
    expect(at(4)).toBe(at(3));
  });
});

describe("a blind replay", () => {
  const known = (id: string, from: number, updates: number[]) => ({ id, title: id, kind: "market", from_frame: from, to_frame: 5, start: weeks[from], first_public: weeks[from], updates: updates.map((frame) => ({ frame, date: weeks[frame], public: weeks[frame], text: `${id} ${frame}`, source: null, url: null })) });
  const whole = { ...frames, events: [known("storm", 2, [2, 4]), known("fire", 4, [4])], weather: [{ region: "P3", data_class: "DERIVED", hdd: [0, 0, 1, 2, 3, 4], hdd_usual: [1, 1, 1, 1, 1, 1], cdd: [90, 91, 92, 93, 94, 95], cdd_usual: [80, 80, 80, 80, 80, 80] }],
    utilization: [{ id: "P3", key: "W.utilization.CRUDE.P3", values: [95, 96, 96, 63, 61, 73] }],
    storms: [{ id: "AL09", name: "Harvey", from_frame: 2, points_shown: [1, 2, 3, 3], points: [[-94, 26, 50, "2017-08-24T12:00:00Z"], [-97, 28, 115, "2017-08-26T03:00:00Z"], [-93, 30, 40, "2017-08-30T09:00:00Z"]] }] } as unknown as Frames;
  /** The same replay, in which everything after week `i` and its month went another way. What earlier years make usual stays. */
  const otherwise = (i: number): Frames => {
    const month = whole.month_of_week[i]!, KEPT = ["average", "usual_low", "usual_high", "hdd_usual", "cdd_usual"];
    const bend = <T extends object>(rows: T[], upto: number): T[] => rows.map((row) => Object.fromEntries(Object.entries(row).map(([k, v]) => [k, Array.isArray(v) && !KEPT.includes(k) ? v.map((x, j) => (j <= upto ? x : typeof x === "string" ? "2099-01-01" : -777)) : v])) as T);
    return { ...whole, stocks: bend(whole.stocks, i), lines: bend(whole.lines, i), utilization: bend(whole.utilization, i), tightness: bend(whole.tightness, i), prices: bend(whole.prices, i), weather: bend(whole.weather, i), balances: bend(whole.balances, month), movements: bend(whole.movements, month),
      alerts_at: whole.alerts_at.map((on, j) => (j <= i ? on : [0, 1])), alert_figures: { ...whole.alert_figures, values: whole.alert_figures.values.map((v, j) => (j <= i ? v : [-777, -777])), usual: whole.alert_figures.usual.map((v, j) => (j <= i ? v : [-777, -777])), fading: whole.alert_figures.fading.map((v, j) => (j <= i ? v : [true, true])) }, clocks: whole.clocks.map((c, j) => (j <= i ? c : "2099-01-01T00:00:00Z")), released: whole.released.map((d, j) => (j <= i ? d : "2099-01-01")),
      events: [...whole.events.filter((e) => e.from_frame <= i).map((e) => ({ ...e, to_frame: 3, updates: e.updates.filter((u) => u.frame <= i) })), ...(i < 5 ? [known("war", 5, [5])] : [])],
      storms: whole.storms.map((x) => { const seen = x.points_shown[i - x.from_frame] ?? 0; return { ...x, points: x.points.map((at, j) => (j < seen ? at : [0, 0, 999, "2099-01-01T00:00:00Z"])), points_shown: x.points_shown.map((n, j) => (x.from_frame + j <= i ? n : 1)) }; }) } as unknown as Frames;
  };
  const seen = (f: Frames, i: number) => JSON.stringify([
    figuresAt(f, "P3", i).map(({ lineage, ...row }) => [row, typeof lineage === "function" ? lineage() : lineage]), routesAt(f, "P3", i), alertsAt(f, i), newsUntil(f.events, i, true), marksOf(f.events, i, true, (n) => n * 100, 600, 2, () => 40).map((m) => [m.event.id, m.from, m.to, m.lane]), stormsOf(f)(i),
    ["stocks", "deviation", "utilization", "tightness", "line:production", "price:ULSD_USGC", "month:production", "route:a", "weather:hdd", "weather:cdd_gap"].map((id) => drawingOf(f, "P3", id, i, true)),
  ]);
  it("shows the same at a week, whatever comes after it", () => {
    for (let i = 0; i < N; i++) expect(seen(otherwise(i), i)).toBe(seen(whole, i));
  });
  it("would notice a leak: with hindsight the same change shows", () => expect(JSON.stringify(drawingOf(otherwise(2), "P3", "stocks", 2, false))).not.toBe(JSON.stringify(drawingOf(whole, "P3", "stocks", 2, false))));
});

describe("movements and alerts", () => {
  it("shows the newest public month, seen from the region: what came in, then what went out", () => {
    expect(routesAt(frames, "P3", 3)!.routes.map((r) => [r.way, r.name, r.value, r.change])).toEqual([["Shipped to", "East Coast", 900, 100], ["Exported to", "Mexico", 1000, 700]]);
    expect(routesAt(frames, "P1", 2)!.routes.map((r) => [r.way, r.name, r.value])).toEqual([["Received from", "Gulf Coast", 800]]);
  });
  it("names both ends for the whole country, the largest first", () => expect(routesAt(frames, "US", 2)!.routes.map((r) => r.name)).toEqual(["Gulf Coast to East Coast", "Midwest to Rocky Mountain", "Gulf Coast to Mexico"]));
  it("uses the whole East Coast for one of its parts", () => expect(routesAt(frames, "P1B", 2)!.routes.map((r) => r.name)).toEqual(["Gulf Coast"]));
  it("leaves out a route that carried nothing in the month", () => {
    const stops = { ...frames, movements: [{ ...frames.movements[0], id: "stopped", values: [40, null] }, { ...frames.movements[0], id: "begins", values: [null, 40] }] } as unknown as Frames;
    expect(routesAt(stops, "P3", 3)!.routes.map((r) => [r.id, r.value, r.change])).toEqual([["route:begins", 40, null]]);
  });
  it("lists the alerts of the country first, with what each figure read, what is usual, and how long it has stood", () => {
    expect(alertsAt(frames, 3).map((a) => [a.region, a.line, a.name, a.value, a.usual, a.weeks, a.isOlder])).toEqual([["US", "stocks", "Stocks", 131, 151, 2, false], ["P3", "line:production", "Production", 1900, 2700, 1, false]]);
    expect(alertsAt(frames, 3).map((a) => a.isFading)).toEqual([true, false]);
    expect(alertsAt(frames, 3)[1]!.lineage).toBe("series:W.refinery_production.DISTILLATE.P3@2017-09-01");
  });
  it("draws the refinery rate of the whole country, which stands among the lines", () => expect(drawingOf(frames, "US", "utilization", 3, true)!.lines[0]!.values.slice(0, 4)).toEqual([95, 96, 95, 80]));
  it("shows an alert at Cushing in the Midwest, with the line of its own tanks", () => {
    const hub = { ...frames, alerts: [{ region: "CUSHING", measure: "change_4w", direction: "high", label: "Four-week stock change", unit: "MMbbl", text: "Cushing" }], alerts_at: [[], [], [], [], [0], []], alert_figures: { values: [[], [], [], [], [15], []], usual: [[], [], [], [], [1], []], fading: [[], [], [], [], [false], []] }, stocks: [{ ...frames.stocks[0], id: "CUSHING", key: "K" }] } as unknown as Frames, a = alertsAt(hub, 4)[0]!;
    expect([a.home, a.line, typeof a.lineage === "function" && a.lineage().inputs.map((x) => [x.value, x.ref])]).toEqual(["P2", "hub:CUSHING", [[60, "series:K@2017-09-08"], [40, "series:K@2017-08-11"]]]);
  });
});
