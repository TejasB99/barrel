import { describe, expect, it } from "vitest";
import type { Schema } from "@/api/client";
import { project } from "../engine/geo";
import { readMeasure } from "../measures";
import file from "../measures.fixture.json";
import { sumOf } from "./flow";
import { findPlaces, knownPlaces, nearest, type Place } from "./places";
import { regionCard } from "./region";
import { STATES } from "./states";
import { beside, besideLine } from "./Tip";

const answer = file.distillate as unknown as Schema<"RegionsResponse">, playback = file.playback as unknown as Schema<"Playback">;

describe("facts about a region", () => {
  const stocks = (id: string) => answer.regions.find((r) => r.id === id)!.stocks!;
  const more = { nowcast: file.nowcast as unknown as Schema<"NowcastResponse"> };
  const card = (code: string, week: number | null = null, id: Parameters<typeof readMeasure>[0] | null = null) => regionCard(code, { regions: answer, playback, measure: id && readMeasure(id, answer, more) }, week, id !== null)!;

  it("gives every digit that the API sent", () => {
    const { rows, title, subtitle } = card("P1B"), figure = (name: string) => Number(rows.find((r) => r.name === name)!.value.replace("\u2212", "-").replace(/[^\d.-]/g, ""));
    expect([title, subtitle]).toEqual(["Central Atlantic", "Reported for PADD 1B"]);
    expect(figure("Stocks")).toBeCloseTo(stocks("P1B").value!, 9);
    expect(figure("Change on the week")).toBeCloseTo(stocks("P1B").change!, 9);
  });

  it("puts the value that a screen shades the regions with first, and says when it is for the whole East Coast", () => {
    const given = { title: "One more barrel would save", unit: "$/bbl", regions: { P1: { value: 2.14, color: "#246272", text: "2.14" } } }, first = (code: string) => regionCard(code, { regions: answer, playback, measure: null }, null, true, given)!.rows[0];
    expect(first("P1")).toMatchObject({ name: "One more barrel would save", value: "2.14 $/bbl" });
    expect(first("P1B")).toMatchObject({ name: "One more barrel would save, all of PADD 1", value: "2.14 $/bbl" });
    expect(first("P3")!.name).toBe("Stocks");
  });

  it("names an estimate as one, with the week that it is for, and keeps the reported stocks beside it", () => {
    const { rows, evidence, note, source } = card("P3", null, "next");
    expect(rows[0]).toEqual({ name: "Expected stock change", value: "+0.57 MMbbl", detail: "to 45.4\u00a0MMbbl, estimate, week to 25 Dec 2026" });
    expect(rows[1]).toEqual({ name: "Stocks", value: "44.795\u00a0MMbbl" });
    expect([evidence, source]).toEqual(["estimated", "BARREL's weekly estimate; EIA, Weekly Petroleum Status Report"]);
    expect(note).toContain("reported");
    expect(card("P3").evidence).toBe("observed");
  });

  it("gives stocks once, with every digit, when they are the measure too", () => {
    expect(card("P3", null, "stocks").rows.map((r) => r.name)).toEqual(["Stocks", "Change on the week", "Against the five-year average"]);
  });

  it("says when a figure covers the whole East Coast", () => {
    const { rows } = card("P1B", null, "demand");
    expect(rows[0]!.name).toBe("Implied demand, all of PADD 1");
    expect(rows[0]!.detail).toContain("Sep 2026");
  });

  it("writes no data, and never a zero", () => {
    const empty = regionCard("P2", { regions: null, playback: null, measure: null }, null, false)!;
    expect(empty.rows).toEqual([{ name: "Stocks", value: "no data" }]);
  });

  it("follows the week that plays", () => {
    const week = playback.dates.length - 1, own = playback.stocks.find((s) => s.id === "P2")!;
    expect(card("P2", week).rows[0]!.value).toContain(String(Math.floor(own.values[week]!)));
    expect(card("P2", week).ref).toBeUndefined();
  });
});

describe("a movement that is a sum", () => {
  const edge = {
    kind: "export", origin_name: "Gulf Coast", destination_name: "South America", volume: { value: 489.5, unit: "kb/d", period: "2026-09-30" },
    keys: ["M.exports_to.DISTILLATE.P3.Brazil", "M.exports_to.DISTILLATE.P3.Chile"], members: [{ id: "BRA", name: "Brazil", value: 188 }, { id: "CHL", name: "Chile", value: null }],
  } as unknown as Schema<"FlowEdge">;

  it("lists its countries, each with its own source", () => {
    const sum = sumOf(edge)!;
    expect(sum.title).toBe("Gulf Coast to South America, Sep 2026");
    expect(sum.inputs).toEqual([
      { label: "Brazil", value: 188, unit: "kb/d", ref: "series:M.exports_to.DISTILLATE.P3.Brazil@2026-09-30" },
      { label: "Chile", value: null, unit: "kb/d", ref: "series:M.exports_to.DISTILLATE.P3.Chile@2026-09-30" },
    ]);
  });
  it("has nothing to add when the server names no parts", () => expect(sumOf({ ...edge, members: [] })).toBeNull());
});

describe("place of the facts", () => {
  const room = [800, 600] as const, box = [200, 120] as const, overlap = ([x, y]: readonly number[], t: { left: number; right: number; top: number; bottom: number }) => x! < t.right && x! + box[0] > t.left && y! < t.bottom && y! + box[1] > t.top;

  it("never covers the thing it describes while there is room beside it", () => {
    for (const [cx, cy] of [[400, 300], [40, 40], [760, 40], [40, 560], [760, 560]] as const) {
      const thing = { left: cx - 40, right: cx + 40, top: cy - 60, bottom: cy + 30 }, at = beside(thing, cy, [...box], [...room]);
      expect(overlap(at, thing)).toBe(false);
      expect(at[0]).toBeGreaterThanOrEqual(8);
      expect(at[0] + box[0]).toBeLessThanOrEqual(792);
      expect(at[1]).toBeGreaterThanOrEqual(8);
      expect(at[1] + box[1]).toBeLessThanOrEqual(592);
    }
  });

  it("stays above the legend while there is room, and never hides the thing to do so", () => {
    const foot = 44;
    for (const cx of [40, 400, 760]) {
      const thing = { left: cx - 40, right: cx + 40, top: 480, bottom: 540 }, at = beside(thing, 520, [...box], [...room], foot);
      expect(overlap(at, thing)).toBe(false);
      expect(at[1] + box[1]).toBeLessThanOrEqual(600 - foot - 8);
    }
    // A thing as wide as the picture leaves room only below it, over the legend.
    const wide = { left: 0, right: 800, top: 0, bottom: 455 }, at = beside(wide, 300, [...box], [...room], foot);
    expect(overlap(at, wide)).toBe(false);
  });
});

describe("place of the facts about a line", () => {
  const room: [number, number] = [1000, 700], size: [number, number] = [260, 240], steps = Array.from({ length: 81 }, (_, i) => i / 80);
  const covered = (line: readonly [number, number][], [x, y]: readonly [number, number]) => line.filter(([px, py]) => px > x && px < x + size[0] && py > y && py < y + size[1]).length;

  it("keeps clear of it, whichever way it runs", () => {
    const lines: [string, (t: number) => [number, number]][] = [["rising", (t) => [1000 * t, 650 - 600 * t]], ["falling", (t) => [1000 * t, 50 + 600 * t]], ["level", (t) => [1000 * t, 350]], ["upright", (t) => [500, 700 * t]]];
    for (const [name, way] of lines) {
      const line = steps.map(way), { at } = besideLine(line, way(0.5), size, room);
      expect([name, covered(line, at)]).toEqual([name, 0]);
      expect(at[0] >= 8 && at[0] + size[0] <= 992 && at[1] >= 8 && at[1] + size[1] <= 692).toBe(true);
    }
  });
  it("does not hop from place to place while the map moves a little", () => {
    const way = (t: number, dx: number): [number, number] => [1000 * t + dx, 650 - 600 * t], first = besideLine(steps.map((t) => way(t, 0)), way(0.5, 0), size, room);
    let { place } = first;
    for (let dx = 0; dx <= 60; dx += 5) {
      const next = besideLine(steps.map((t) => way(t, dx)), way(0.5, dx), size, room, 0, place);
      expect(next.place).toBe(first.place);
      ({ place } = next);
    }
  });
  it("never covers the point that the reader chose, not even in a corner", () => {
    for (const [x, y] of [[20, 20], [980, 20], [20, 680], [980, 680]] as const) {
      const { at } = besideLine([], [x, y], size, room);
      expect(x > at[0] && x < at[0] + size[0] && y > at[1] && y < at[1] + size[1]).toBe(false);
    }
  });
});

describe("the thing that a search looks for", () => {
  const hit = (kind: "refinery" | "port", id: string, x: number) => ({ hit: { kind, layer: "refineries" as const, id, x, y: 0, distance: 0 } }), all = [hit("refinery", "a", 0), hit("port", "b", 0.4), hit("refinery", "c", 9)];
  it("is the one with the id, wherever the map had to draw it", () => {
    expect(nearest(all, "refinery", [0, 0], "c")?.id).toBe("c");
    expect(nearest(all, "refinery", [0, 0], "d")).toBeNull();
  });
  it("is the nearest of its kind when it has no id, and nothing far away", () => {
    expect(nearest(all, "port", [0, 0])?.id).toBe("b");
    expect(nearest(all, "port", [50, 0])).toBeNull();
  });
});

describe("the search", () => {
  const place = (group: string, label: string, words = ""): Place => ({ value: `${group}/${label}`, label, group, words });
  const all = [
    place("Regions", "Gulf Coast (PADD 3)", "Gulf Coast P3 TX LA"), place("Refineries", "Texas International Terminals Galveston", "TX"), place("Refineries", "Valero Texas City", "TX"),
    place("States", "Arkansas", "AR"), place("States", "Kansas", "KS"), place("States", "Texas", "TX"), place("Cities and markets", "Texas City, TX"), place("Cities and markets", "Kansas City, MO"),
    place("Pipelines", "Colonial pipeline", "Colonial Pipeline Co"), place("Terminals", "Colonial Terminals Savannah, GA"), place("Terminals", "West Texas Gulf, TX"),
  ];
  const first = (query: string) => findPlaces(all, query)[0]?.label;

  it("puts the thing with exactly that name first", () => {
    expect(first("texas")).toBe("Texas");
    expect(first("Kansas ")).toBe("Kansas");
    expect(first("texas city")).toBe("Texas City, TX");
    expect(first("colonial")).toBe("Colonial pipeline");
    expect(first("gulf coast")).toBe("Gulf Coast (PADD 3)");
  });
  it("still finds everything else, and keeps each group in one piece", () => {
    const found = findPlaces(all, "texas"), groups = found.map((p) => p.group!);
    expect(found).toHaveLength(5);
    expect(groups.filter((g, i) => g !== groups[i - 1])).toHaveLength(new Set(groups).size);
    expect(findPlaces(all, "valero")).toHaveLength(1);
    expect(findPlaces(all, "nowhere")).toEqual([]);
  });
  it("says that a plant has no crude unit, instead of a capacity of zero", () => {
    const plant = (id: string, capacity_bcd: number) => ({ id, name: id, operator: "", site: "", state: "TX", lon: -95, lat: 30, capacity_bcd }), plants = { refineries: [plant("a", 0), plant("b", 45_000)] } as unknown as Schema<"Plants">;
    expect(knownPlaces([], plants).filter((p) => p.group === "Refineries").map((p) => p.hint)).toEqual(["45,000 b/d", "no crude unit"]);
  });
});

describe("states in the search", () => {
  it("cover their own cities, also in the insets", () => {
    const cities: [string, number, number][] = [["TX", -95.37, 29.76], ["CA", -118.24, 34.05], ["ME", -70.26, 43.66], ["WA", -122.33, 47.61], ["FL", -80.19, 25.76], ["AK", -149.9, 61.22], ["HI", -157.86, 21.31], ["DC", -77.04, 38.9]];
    for (const [code, lon, lat] of cities) {
      const [, x0, y0, x1, y1] = STATES[code]!, [x, y] = project(lon, lat);
      expect([code, x > x0 - 10 && x < x1 + 10 && y > y0 - 10 && y < y1 + 10]).toEqual([code, true]);
    }
  });
  it("are found by name, each with the region that reports it", () => {
    const regions = [{ id: "P3", name: "Gulf Coast (PADD 3)", short: "Gulf Coast", states: ["AL", "AR", "LA", "MS", "NM", "TX"] }] as unknown as Parameters<typeof knownPlaces>[0];
    const places = knownPlaces(regions, null);
    expect(places.filter((p) => p.group === "States")).toHaveLength(51);
    expect(places.find((p) => p.label === "Texas")).toMatchObject({ hint: "Gulf Coast", box: [-1000, 311, 237, 1518] });
  });
});
