import { expect, it } from "vitest";
import { age, axisStart, bar, checkName, covers, coversInShort, eiaName, extent, first, firstCell, gapOf, inWords, lasted, lean, longest, moveOf, owner, seriesName, sizes, span, standing, tidy, tiles, unfinished, type Cell, type Source } from "./facts";

const cell = (over: Partial<Cell>): Cell => ({
  product: "DISTILLATE", component: "exports", component_name: "Exports", region: "P4", status: "complete", key: "k", ref: "r",
  start: "1981-01-31", end: "2026-09-30", observations: 0, zeros: 0, missing: 0, silent: 0, gaps: [], reason: null, changes: [], ...over,
});

it("says how old a source is, and is not more exact than what is known", () => {
  const now = Date.parse("2026-12-29T18:00:00Z");
  expect([age("2026-12-29T17:52:00Z", now), age("2026-12-29T06:34:56Z", now), age("2026-12-26T06:00:00Z", now)]).toEqual(["8 min ago", "11 h ago", "3 d ago"]);
  const today = new Date(2026, 11, 29, 9).getTime();        // nine in the morning, wherever the reader is
  expect([age("2026-12-29", today), age("2026-12-28", today)]).toEqual(["today", "1 d ago"]);
  expect([lasted(12.4), lasted(414.4), lasted(-3)]).toEqual(["12 s", "6 min 54 s", "0 s"]);
});

it("marks only what needs a look or can go out of date", () => {
  const source = (over: Partial<Source>) => ({ id: "eia_pet", role: "dataset", status: "current", problem: null, ...over }) as Source;
  expect(standing(source({}), false)).toEqual({ word: "Current", mark: "ok" });
  expect(standing(source({}), true)).toEqual({ word: "Update due", mark: "partial", isDue: true });
  expect(standing(source({ problem: "HTTP 503", status: "older copy" }), true)).toEqual({ word: "Older copy", mark: "partial" });
  expect(standing(source({ id: "natural_earth", role: "map", status: "part of the map" }), true)).toEqual({ word: "Part of the map", mark: "none" });
});

it("says for every source what time it describes", () => {
  const source = (over: Partial<Source>) => ({ newest: null, historical_coverage: "1851 to 2025", map_layers: [], ...over }) as Source, layer = (edition: string | null) => ({ title: "Pipelines", edition });
  expect(covers(source({ newest: "27 Dec 2026", map_layers: [layer("2020")] }))).toBe("27 Dec 2026");
  expect(coversInShort(source({ newest: "Week to 18 Dec 2026, month of Sep 2026" }))).toBe("Week 18 Dec 2026, month Sep 2026");
  expect(covers(source({ map_layers: [layer("January 2020"), layer("January 2020"), layer("September 2021"), layer(null)] }))).toBe("January 2020; September 2021");
  expect(covers(source({ map_layers: [layer(null)] }))).toBe("1851 to 2025");
  expect(coversInShort(source({ map_layers: [layer("January 2020"), layer("2017 to 2018"), layer("1 January 2021")] }))).toBe("2017 to 2021, by layer");
  expect(coversInShort(source({ map_layers: [layer("Edition of November 2026; records are of mixed age"), layer("Edition of November 2026")] }))).toBe("Edition of November 2026");
  expect(coversInShort(source({ map_layers: [layer("Natural Earth 5.1.1"), layer("Natural Earth 5.0.0")] }))).toBe("2 editions, by layer");
  expect(coversInShort(source({ historical_coverage: "1895 to last month. BARREL uses it from 1991." }))).toBe("1895 to last month");
  expect(first("EIA's robots.txt closes every archive folder. The archive would have helped.")).toBe("EIA's robots.txt closes every archive folder");
  expect(first("Rules in force")).toBe("Rules in force");
});

it("calls publishers what the trade calls them", () => {
  expect(owner("National Oceanic and Atmospheric Administration, National Weather Service, Climate Prediction Center")).toBe("NOAA");
  expect(owner("U.S. Geological Survey and U.S. Department of Agriculture")).toBe("USGS and USDA");
  expect(owner("Mapzen, a Linux Foundation project")).toBe("Mapzen");
  expect(owner("Unclear. The record is on the DOT's map service and names EIA as the originator.")).toBe("Unclear");
});

it("gives the files of one source sizes in one unit", () => {
  const small = sizes([0.038, 0.0004, null]), large = sizes([55.5, 0.05]);
  expect([small.unit, small.text(0.038), small.text(0.0004), small.text(null)]).toEqual(["kB", "38", "1", ""]);
  expect([large.unit, large.text(55.5), large.text(0.05)]).toEqual(["MB", "55.50", "0.05"]);
  expect(sizes([55.5, 12]).text(55.5)).toBe("55.5");
});

it("tells a group that is still to come from one that had nothing new", () => {
  expect([unfinished(true, false, true), unfinished(true, false, false), unfinished(false, false, false), unfinished(false, true, false), unfinished(false, true, true)]).toEqual(["unchanged", "to do", "unchanged", "not reached", "unchanged"]);
});

it("writes what the build found in the signs and names of the screen", () => {
  expect(eiaName("Gulf Coast (PADD 3) Receipts by Tanker and Barge from East Coast (PADD 1) of Crude Oil, Monthly")).toBe("Gulf Coast Receipts by Tanker and Barge from East Coast of Crude Oil");
  expect(tidy("By September 2026 capacity had changed by -32 kb/d in P1; -143 kb/d in P5.")).toBe("By September 2026 capacity had changed by −32 kb/d in PADD 1; −143 kb/d in PADD 5.");
  expect(tidy("P1 928.3 against 928 kb/d (+0.03%); P2 4,282.7 against 4,283 kb/d (-0.01%)")).toBe("PADD 1: 928.3 against 928 kb/d (+0.03%); PADD 2: 4,282.7 against 4,283 kb/d (−0.01%)");
  expect(tidy("13,145 days from 1991-01-01 to 2026-12-27. Months left out: 2002-06")).toBe("13,145 days from 1 Jan 1991 to 27 Dec 2026. Months left out: Jun 2002");
  expect([checkName("regional stocks sum to the US total (W)"), checkName("no schema drift")]).toEqual(["Regional stocks sum to the US total, weekly", "No change in the structure of EIA's file (schema drift)"]);
  expect(tidy("99.90% of 9648 region-product-months since 2010, 1956796 rows of v20261229T212042Z")).toBe("99.90% of 9,648 region-product-months since 2010, 1,956,796 rows of v20261229T212042Z");
});

it("puts regional series on one time axis and leaves the older US history out of it", () => {
  expect(axisStart([cell({ region: "US", start: "1945-01-31" }), cell({}), cell({ start: "1986-01-31" })])).toBe(1980);
  expect(axisStart([cell({ region: "US", start: "2004-01-31" })])).toBe(2000);
  expect(axisStart([cell({ start: null, status: "none" })])).toBe(1980);
});

it("draws every hole, also one that is thinner than a pixel", () => {
  const axis = { from: Date.UTC(1980, 0, 1), to: Date.UTC(2030, 0, 1) }, b = bar(cell({ gaps: [{ start: "1990-03-31", end: "1990-03-31", periods: 1 }, { start: "2000-01-31", end: "2009-12-31", periods: 120 }] }), "M", axis, 100);
  expect(b.start).toBeCloseTo(2, 1);
  expect(b.end).toBeCloseTo(93.5, 1);
  expect(b.holes[0]![1]).toBe(1);
  expect(bar(cell({ changes: [{ date: "2005-01-01", label: "", what: "", source: "", url: "" }] }), "M", axis, 100).changes[0]).toBeCloseTo(50, 1);
  expect(b.holes[1]![1]).toBeCloseTo(20, 1);
  expect(extent("2026-12-18", "W").map((t) => new Date(t).toISOString().slice(0, 10))).toEqual(["2026-12-12", "2026-12-19"]);
});

it("gives each month and each week one place of its own", () => {
  const months = tiles(cell({ start: "2025-11-30", end: "2026-03-31", gaps: [{ start: "2025-12-31", end: "2026-01-31", periods: 2 }] }), "M", "2026-05-31");
  expect(months.map((t) => [t.iso, t.slot, t.state])).toEqual([
    ["2025-11-30", 10, "figure"], ["2025-12-31", 11, "blank"], ["2026-01-31", 0, "blank"], ["2026-02-28", 1, "figure"], ["2026-03-31", 2, "figure"], ["2026-04-30", 3, "silent"], ["2026-05-31", 4, "silent"],
  ]);
  const weeks = tiles(cell({ start: "1982-08-20", end: "2026-12-18" }), "W", "2026-12-18"), places = new Set(weeks.map((t) => `${t.year}/${t.slot}`));
  expect(places.size).toBe(weeks.length);
  expect(Math.max(...weeks.map((t) => t.slot))).toBe(52);
});

it("says from when to when, what is missing, and why", () => {
  expect([span(cell({})), span(cell({ status: "ended", start: "2006-02-28", end: "2020-12-31" })), span(cell({ status: "none", start: null, end: null }))]).toEqual(["Jan 1981", "2006 to 2020", "n/a"]);
  expect(span(cell({ status: "ended", start: "2010-01-31", end: "2010-11-30" }))).toBe("2010 only");
  expect(inWords(cell({ missing: 349 }), "M")).toBe("Jan 1981 to Sep 2026. 349 months without a figure.");
  expect(inWords(cell({ start: "1990-01-05", end: "2026-12-18" }), "W")).toBe("5 Jan 1990 to 18 Dec 2026. No week is missing.");
  const change = (date: string) => ({ date, label: "Biodiesel counted in", what: "", source: "", url: "" });
  expect(inWords(cell({ changes: [change("2011-01-01"), change("2021-01-01")] }), "M")).toBe("Jan 1981 to Sep 2026. No month is missing. EIA changed what it holds in Jan 2011 and Jan 2021.");
  expect(inWords(cell({ start: "1990-11-09", end: "2026-12-18", changes: [change("2016-08-26")] }), "W")).toBe("9 Nov 1990 to 18 Dec 2026. No week is missing. EIA changed what it holds on 26 Aug 2016.");
  expect(inWords(cell({ status: "none", start: null, end: null, reason: "For the US only." }), "W")).toBe("For the US only.");
  const gaps = [{ start: "1990-03-31", end: "1990-03-31", periods: 1 }, { start: "1990-10-31", end: "1992-02-29", periods: 17 }];
  expect(longest(cell({ gaps }), "M", 5)).toEqual(["Oct 1990 to Feb 1992, 17 months", "Mar 1990"]);
});

it("opens with the worst hole of the region on screen", () => {
  const all = [cell({ component: "imports", missing: 14 }), cell({ missing: 349 }), cell({ region: "P1", missing: 1 }), cell({ region: "P1A", status: "none", start: null, end: null })];
  expect(firstCell(all, "P4")?.component).toBe("exports");
  expect(firstCell(all, "P1")?.region).toBe("P1");
  expect(firstCell(all, "P1A")?.region).toBe("P4");
  expect(firstCell([], "P1")).toBeUndefined();
});

it("does not open with the demand for a product that has none, nor with a line far down the table", () => {
  const crude = [cell({ product: "CRUDE", missing: 129, observations: 420, zeros: 146 }), cell({ product: "CRUDE", component: "product_supplied", missing: 252, observations: 287, zeros: 285 })];
  expect(firstCell(crude, "P4")?.component).toBe("exports");
  const gasoline = [cell({ product: "GASOLINE", component: "stocks_end" }), cell({ product: "GASOLINE_FIN", component: "imports", missing: 203 }), cell({ product: "GASOLINE_BC", component: "imports", missing: 357 })];
  expect(firstCell(gasoline, "P4")?.product).toBe("GASOLINE_FIN");
  expect(firstCell(gasoline.map((c) => ({ ...c, missing: Math.min(c.missing, 1) })), "P4")?.product).toBe("GASOLINE");
  expect(firstCell([cell({ component: "product_supplied", observations: 549, missing: 3 }), cell({ missing: 1 })], "P4")?.component).toBe("product_supplied");
});

it("names the direction of the weekly report only when there is one", () => {
  expect(lean(-68.8, 120.4, "kb/d")).toBe("On average it was 68.8 kb/d too low.");
  expect(lean(1.25, 1.5, "%")).toBe("On average it was 1.3 points too high.");
  expect(lean(-0.1, 3, "MMbbl")).toBe("It was too high about as often as too low.");
});

it("shows the figures behind a gap, and they add up", () => {
  const row = { product: "DISTILLATE", component: "exports", component_name: "Exports", region: "US", unit: "kb/d", typical: 40, typical_pct: 4, lean: -10, largest: -50, largest_period: "2022-09-30", weekly_ref: "w", monthly_ref: "m",
    periods: ["2022-08-31", "2022-09-30"], weekly: [1030, 950], monthly: [1000, 1000], difference: [30, -50] };
  const all = (["typical", "share", "lean", "largest"] as const).map((x) => gapOf(row, x, "US", "Averaged."));
  expect(all.map((c) => [c.value, c.unit])).toEqual([[40, "kb/d"], [4, "%"], [-10, "kb/d"], [-50, "kb/d"]]);
  const [weekly, monthly] = all[3]!.inputs;
  expect([weekly!.value! - monthly!.value!, weekly!.ref, monthly!.ref]).toEqual([-50, "w", "m"]);
  expect(100 * all[1]!.inputs[0]!.value! / all[1]!.inputs[1]!.value!).toBeCloseTo(4);
  const moved = moveOf({ key: "k", name: "n", freq: "D", period: "2026-12-22", unit: "$/gal", value: 4.1, previous: 3.6, change: 0.5, usual_low: -0.07, usual_high: 0.08, earlier_changes: 192, ref: "r", data_class: "DERIVED", other_classes: {} }, "Diesel");
  expect([moved.inputs[0]!.value! - moved.inputs[1]!.value!, moved.inputs[1]!.label]).toEqual([expect.closeTo(0.5), "The trading day before"]);
});

it("turns the id of a series into words, and leaves an unknown one alone", () => {
  const known = (names: Record<string, string>) => (id: string) => names[id];
  const name = { component: known({ stocks_end: "Ending stocks" }), product: known({ DISTILLATE: "Distillate fuel oil" }), region: known({ P1: "East Coast", P3: "Gulf Coast" }) };
  expect(seriesName("W.stocks_end.DISTILLATE.P1", name)).toBe("Ending stocks, distillate fuel oil, East Coast");
  expect(seriesName("M.move_marine.DISTILLATE.P1.P3", name)).toBe("Gulf Coast to East Coast by tanker and barge, distillate fuel oil");
  for (const key of ["W.unknown.DISTILLATE.P1", "M.move_all.DISTILLATE.P1.P9", "D.price_spot.ULSD_CARB.LA"]) expect(seriesName(key, name)).toBe(key);
});
