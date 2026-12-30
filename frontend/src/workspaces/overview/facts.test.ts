import { describe, expect, it } from "vitest";
import { againstAverage, backgroundOf, bandFor, barLimit, causes, extrasFor, familyOf, gapOf, isAround, keyOf, linesFor, linesOf, othersOf, outside, rarity, roomBeside, sharesFor, shortly, toneOf, usualOf, watchId, wayOf, withHubs, xOf, yearBefore, type Extra, type Item, type Region } from "./facts";

const q = (value: number | null, unit = "MMbbl") => ({ value, unit, data_class: "REPORTED" as const });
const item = (id: string, more: Partial<Item> = {}) => ({ id, theme: "trade", theme_label: "Imports and exports", first_view: true, parts: [], ...more }) as Item;

describe("the brief on the first screen", () => {
  it("says how rare a move is, and never rounds a rare one to an ordinary one", () => {
    expect(rarity({ percent: 1.3436, odds: "About 1 week in 74", compared: 520 })).toBe("1 in 74");
    expect(rarity({ percent: 0.19, odds: "Not matched in 520 earlier weeks", compared: 520 })).toBe("0 in 520");
    expect(rarity({ percent: 38.9, odds: "About 1 week in 3", compared: 520 })).toBe("1 in 3");
    expect(rarity({ percent: 41, odds: "An ordinary week", compared: 520 })).toBe("ordinary");
  });

  it("groups lines by theme in the server's order, first the leading ones and then all of them", () => {
    const items = [item("a"), item("b", { theme: "prices" }), item("c", { first_view: false }), item("d", { theme: "prices", first_view: false })], themes = [{ id: "trade", label: "", items: ["a", "c"] }, { id: "prices", label: "", items: ["b", "d"] }];
    expect(linesOf({ items, themes }, (i) => i.first_view).map((i) => i.id)).toEqual(["a", "b"]);
    expect(linesOf({ items, themes }, () => true).map((i) => i.id)).toEqual(["a", "c", "b", "d"]);
  });

  it("counts the grades of a product as that product, whichever of them is on screen", () => {
    const parents: Record<string, string> = { ULSD: "DISTILLATE", DIST_HS: "DISTILLATE", RBOB: "GASOLINE_BC", GASOLINE_BC: "GASOLINE" }, family = (id: string) => familyOf(id, (x) => parents[x]);
    expect(["ULSD", "DISTILLATE", "DIST_HS", "RBOB", "GASOLINE", "JET"].map(family)).toEqual(["DISTILLATE", "DISTILLATE", "DISTILLATE", "GASOLINE", "GASOLINE", "JET"]);
  });

  it("shortens a sentence to what happened, and keeps every figure of it", () => {
    for (const [whole, short] of [
      ["US distillate exports fell 322 kb/d to 1,429 kb/d, when they usually show no clear rise or fall.", "US distillate exports fell 322 kb/d to 1,429 kb/d"],
      ["US gasoline exports fell 208 kb/d to 721 kb/d, more than the usual fall of 56 kb/d.", "US gasoline exports fell 208 kb/d to 721 kb/d"],
      ["US gasoline imports averaged 310 kb/d over four weeks, 49% below the usual 607 kb/d for the time of year.", "US gasoline imports averaged 310 kb/d over four weeks, 49% below usual"],
      ["Rocky Mountain refinery utilization was 103.2%, 9.7 points above the usual 93.5% for the time of year.", "Rocky Mountain refinery utilization was 103.2%, 9.7 points above usual"],
      ["Midwest gasoline production, without blending components, was 2,814 kb/d, 19% above the usual 2,357 kb/d for the time of year.", "Midwest gasoline production, without blending components, was 2,814 kb/d, 19% above usual"],
      ["NYH − USGC gasoline spread was unchanged at −12.34 c/gal in the week to 22 December.", "NYH − USGC gasoline spread was unchanged at −12.34 c/gal (22 Dec)"],
      ["Rocky Mountain jet fuel tightness score fell 10 points to 19 (very loose).", "Rocky Mountain jet fuel tightness score fell 10 points to 19 (very loose)"],
    ] as const) expect(shortly(whole)).toBe(short);
  });

  it("gives the background without the words that stand beside it", () => {
    const rare = "About 1 week in 8 had a change at least this far from usual for the time of year, over the last ten years.";
    expect(backgroundOf({ context: [rare, "They are 28% above the five-year average for this week, and above the five-year high of 1,273 kb/d."] })).toBe("28% above the five-year average, and above the five-year high of 1,273 kb/d.");
    expect(backgroundOf({ context: [rare, "It is the largest weekly rise since 12 June 2026.", "It is 6.5 points above the five-year average for this week."] })).toBe("The largest weekly rise since 12 June 2026. 6.5 points above the five-year average.");
    expect([backgroundOf({ context: [rare] }), backgroundOf({ context: [] })]).toEqual([rare, ""]);
  });

  it("sets beside each line what is usual: a change with its sign, and a level without one", () => {
    expect(usualOf({ id: "exports.DISTILLATE.US", kind: "change", usual: q(-7, "kb/d"), normal: null })).toEqual({ value: -7, text: "\u22127.0", unit: "kb/d" });
    expect(usualOf({ id: "utilization.CRUDE.P5", kind: "change", usual: q(0.3, "%"), normal: null })).toMatchObject({ text: "+0.3", unit: "pts" });
    expect(usualOf({ id: "alert.imports.GASOLINE.US", kind: "level", usual: null, normal: q(607, "kb/d") })).toMatchObject({ text: "607", unit: "kb/d" });
    expect(usualOf({ id: "alert.utilization.CRUDE.P4", kind: "level", usual: null, normal: q(93.5, "%") })).toMatchObject({ text: "93.5", unit: "%" });
    expect(usualOf({ id: "alert.change_4w.GASOLINE.P5", kind: "level", usual: null, normal: q(1.99) })).toMatchObject({ text: "+1.99", unit: "MMbbl" });
    expect(usualOf({ id: "price.WTI", kind: "change", usual: null, normal: null })).toBeNull();
    expect(usualOf({ id: "tightness.JET.P4", kind: "change", usual: q(4.4, "points"), normal: null }), "a score has no decimals").toMatchObject({ text: "+4", unit: "pts" });
  });

  it("finds the figure that stands behind an alert, for the watchlist", () => {
    const can = (id: string) => ["imports.GASOLINE.US", "stocks.GASOLINE.P5"].includes(id), part = { id: "stocks.GASOLINE.P5" } as Item["parts"][number];
    expect(watchId(item("alert.imports.GASOLINE.US"), can)).toBe("imports.GASOLINE.US");
    expect(watchId(item("alert.change_4w.GASOLINE.P5", { parts: [part] }), can)).toBe("stocks.GASOLINE.P5");
    expect(watchId(item("movement.CRUDE.P3>THA"), can)).toBeNull();
  });

  it("points up for more than usual, also when both changes are falls", () => {
    expect(wayOf({ kind: "change", value: q(1), normal: null, change: q(-1.2), usual: q(-3) })).toBe(1);
    expect(wayOf({ kind: "change", value: q(1), normal: null, change: q(-0.3), usual: null })).toBe(-1);
    expect(wayOf({ kind: "level", value: q(310), normal: q(607), change: null, usual: null })).toBe(-1);
  });

  it("colours only what is rare, by its direction", () => {
    expect([toneOf({ percent: 12 }, 1), toneOf({ percent: 5 }, 1), toneOf({ percent: 5 }, -1), toneOf({ percent: 0.2 }, -1), toneOf({ percent: 0.2 }, 1)]).toEqual([undefined, "high", "low", "lower", "higher"]);
  });

  it("puts every rarity on the scale, from each week to never", () => {
    expect(xOf(1)).toBe(0);
    expect(xOf(521)).toBe(1);
    expect(xOf(9999)).toBe(1);
    expect(xOf(10)).toBeLessThan(xOf(25));
  });

  it("leaves out lines that explain nothing", () => {
    const line = (label: string, effect: number | null) => ({ label, value: q(1, "kb/d"), change: null, average: null, effect, region: null, data_class: "DERIVED" as const });
    expect(causes({ effect_unit: "kb/d", lines: [line("Imports", -318), line("Adjustment", 0.2), line("Unknown", null)] }).map((l) => l.label)).toEqual(["Imports"]);
  });

  it("lists the whole country first, then the places where it was rare as well, then what moved with it", () => {
    const part = (region: string, percent: number) => ({ id: region, region, sentence: `${region} rose.`, unusual: { percent } }) as Item["parts"][number];
    expect(othersOf({ parts: [part("P1", 12), part("P2", 38), part("US", 60)], also: ["The score rose."] })).toEqual(["US rose.", "P1 rose.", "The score rose."]);
    expect(othersOf({ parts: [part("P1", 12), part("P3", 20), part("US", 60)], also: ["The score rose."] })).toHaveLength(3);
  });

  it("does not say that the balance explains a fall in imports", () => {
    expect([["level", "imports"], ["level", "stocks"], ["change", "imports"]].map(([kind, measure]) => isAround({ kind, measure } as Item))).toEqual([true, false, false]);
  });

  it("measures a rate in points and barrels in percent", () => {
    const of = (unit: string, deviation: number | null, deviation_pct: number | null) => ({ ...q(1, unit), deviation, deviation_pct });
    expect(gapOf(of("%", 6.5, 7.6))).toEqual({ value: 6.5, unit: "pts" });
    expect(gapOf(of("MMbbl", -6.5, -19.06))).toEqual({ value: -19.06, unit: "%" });
    expect(gapOf(of("MMbbl", null, null))).toBeNull();
  });
});

describe("the regions", () => {
  it("finds the series behind a figure, and a year that starts in the same week", () => {
    expect(keyOf("series:W.stocks_end.DISTILLATE.P1@2026-12-18")).toBe("W.stocks_end.DISTILLATE.P1");
    expect(keyOf("balance:M.DISTILLATE.P1.imports@2026-09-30")).toBeNull();
    expect(keyOf(null)).toBeNull();
    expect(yearBefore("2026-12-18")).toBe("2025-12-19");
  });

  it("gives the bars one scale that holds the longest", () => {
    expect(barLimit([-3.4, -30.1, 6.1, null])).toBe(40);
    expect(barLimit([1, 2])).toBe(20);
    expect(barLimit([])).toBe(20);
  });

  it("adds what other regions send to what comes from abroad", () => {
    expect(outside({ receipts_share: 60.4, import_share: 16.1 })).toBeCloseTo(76.5);
    expect(outside({ receipts_share: null, import_share: 2.6 })).toBe(2.6);
    expect(outside({ receipts_share: null, import_share: null })).toBeNull();
  });

  it("puts Cushing under the Midwest and the reserve last, and leaves out a tank without a figure", () => {
    const region = (id: string) => ({ id, name: id, short: id }) as Region, hub = (id: string, name: string, value: number | null) => ({ id, name, kind: "hub", stock: q(value) }) as Parameters<typeof withHubs>[1] extends { gauges: (infer G)[] } | undefined ? G : never;
    const rows = withHubs(["US", "P1", "P2", "P3"].map(region), { gauges: [{ ...hub("P2", "Midwest", 105), kind: "region" }, hub("SPR", "Strategic Petroleum Reserve", 259), hub("CUSHING", "Cushing, Oklahoma", 25)] });
    expect(rows.map((r) => r.id)).toEqual(["US", "P1", "P2", "CUSHING", "P3", "SPR"]);
    expect(rows[3]).toMatchObject({ short: "Cushing", stocks: { value: 25 }, days_supply: null });
    expect(withHubs(["P2"].map(region), { gauges: [hub("CUSHING", "Cushing, Oklahoma", null)] }).map((r) => r.id)).toEqual(["P2"]);
    expect(withHubs([], undefined)).toEqual([]);
  });

  it("explains the distance from the average with the two figures behind it", () => {
    const of = { name: "East Coast (PADD 1)", stocks: { ...q(27.488), ref: "series:W.stocks_end.DISTILLATE.P1@2026-12-18", avg: 33.96, deviation_pct: -19.06, years: 5 } } as unknown as Region;
    const c = againstAverage(of, "Distillate");
    expect(c.value).toBe(-19.06);
    expect(c.formula).toBe("Stocks ÷ five-year average − 1");
    expect((27.488 / 33.96 - 1) * 100).toBeCloseTo(c.value!, 1);
    expect(c.inputs.map((i) => i.ref)).toEqual(["series:W.stocks_end.DISTILLATE.P1@2026-12-18", "series:W.stocks_end.DISTILLATE.P1@2026-12-18~avg"]);
  });
});

describe("the room under the map", () => {
  it("brings the columns back in the order of their weight, and skips those without figures", () => {
    const every = () => true, ids = (room: number, offered: (x: Extra) => boolean = every) => [...extrasFor(room, offered)];
    expect(ids(0)).toEqual([]);
    expect(ids(102)).toEqual(["days", "use"]);
    expect(ids(180)).toEqual(["days", "use", "outside"]);
    expect(ids(400)).toEqual(["days", "use", "outside", "utilization", "year"]);
    expect(ids(120, (x) => x !== "use")).toEqual(["days", "outside"]);
    expect(ids(40, (x) => x === "outside")).toEqual([]);
  });

  it("answers at 1440 pixels where a product is used and who depends on others", () => {
    const width = Math.floor(sharesFor(1256).regions * 1256);
    expect([...extrasFor(roomBeside(width, 50, true), () => true)]).toEqual(["days", "use", "outside", "utilization"]);
  });

  it("gives the lists what they need, and the regions the rest between their least and their most", () => {
    const px = (width: number) => { const { regions, changes } = sharesFor(width); return [Math.round(regions * width), Math.round(changes * (width - regions * width - 1))]; };
    expect(px(1256)[0]).toBe(615);          // 1440 wide with the navigation
    expect(px(916)[0]).toBe(398);           // the same beside an open panel
    expect(px(1736)).toEqual([685, 660]);   // 1920 wide
    expect(px(2376)[0]).toBe(685);
  });

  it("leaves the map more than half of the window at each size, with the navigation open", () => {
    // Window, and the workspace without the line of prices: 184 px of navigation, 68 px of bars above and 28 px below.
    for (const [w, h] of [[1440, 900], [1920, 1080], [2560, 1440]] as const) {
      const height = h - 68 - 28, map = (w - 184) * (height - bandFor(height) - 1);
      expect(map / (w * h), `${w} by ${h}`).toBeGreaterThan(0.5);
      expect(linesFor(height)).toBe(h === 900 ? 9 : 12);
    }
  });

  it("keeps the foot of the map in a low window, and gives up lines of the lists for it", () => {
    // A laptop at 125% has 1536 by 730 pixels for a page. The map shows its foot from 380 pixels.
    for (const [h, lines] of [[730, 8], [657, 5], [768, 9]] as const) {
      const height = h - 68 - 28;
      expect(linesFor(height), `${h} pixels`).toBe(lines);
      expect(height - bandFor(height) - 1).toBeGreaterThanOrEqual(380);
    }
  });
});
