import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { layout, type Side } from "./columns";
import type { Line } from "./data";
import type { ExtraGroup } from "./extensions";
import { summarise } from "./facts";

// The browser measures names on a canvas. Here every letter counts as half its height.
beforeAll(() => { vi.stubGlobal("document", { createElement: () => ({ getContext: () => null }) }); });
afterAll(() => { vi.unstubAllGlobals(); });

const periods = Array.from({ length: 72 }, (_, i) => new Date(Date.UTC(2020, 9 + i + 1, 0)).toISOString().slice(0, 10)), values = periods.map((_, i) => 100 + i);       // Oct 2020 to Sep 2026
const line: Line = { id: "imports", label: "Imports", unit: "kb/d", data_class: "REPORTED", kind: "flow", sign: 1, values, summary: summarise(periods, values, "M"), about: "", expandable: false, ref: (p) => `balance:M.DISTILLATE.P1.imports@${p}` };
const side = (region: string): Side => ({ balance: { product: "DISTILLATE", region, freq: "M", at: periods.at(-1)!, periods }, name: region, find: () => line });
const ids = (sides: Side[], width: number, show = "fit") => layout(sides, [line], show, width, []).map((c) => c.id);

describe("columns of the workbook", () => {
  it("gives the comparisons their room first and fills the rest with whole months", () => {
    const all = ids([side("P1")], 1256);
    expect(all.slice(-8)).toEqual(["previous", "current", "change", "year_ago", "yoy", "avg", "vs_avg", "share"]);
    expect(all.slice(0, 2)).toEqual(["line", "2025-12-31"]);
    expect(layout([side("P1")], [line], "fit", 1256, []).reduce((sum, c) => sum + c.width, 0)).toBeLessThanOrEqual(1256);
    expect(ids([side("P1")], 1256, "24")).toHaveLength(1 + 24 + 8);
  });
  it("marks an average that mixes two definitions and says what EIA changed", () => {
    const note = "The average mixes two definitions. Since January 2022, EIA shows transfers on a line of their own.", mixed: Line = { ...line, summary: { ...line.summary, avg_note: note } };
    const shown = (l: Line) => layout([{ ...side("P1"), find: () => l }], [l], "fit", 1256, []).filter((c) => c.flag?.(l)).map((c) => [c.id, c.tip?.(l)]);
    expect(shown(mixed)).toEqual([["avg", note], ["vs_avg", note]]);
    expect(shown(line)).toEqual([]);
  });
  it("names them by what they show, so the cursor keeps its place in another region and in a narrower table", () => {
    const wide = ids([side("P1")], 1256), narrow = ids([side("P3")], 916);
    expect(narrow.length).toBeLessThan(wide.length);
    expect(narrow.filter((id) => !wide.includes(id))).toEqual([]);
  });
  it("never uses a name twice when two regions stand side by side", () => {
    const both = ids([side("P1"), side("P3")], 1256);
    expect(new Set(both).size).toBe(both.length);
    expect(both.at(-1)).toBe("difference");
    expect(ids([side("P2"), side("P3")], 1256)).toEqual(both);
  });
  it("names the year of the first month and of every January where the heading above is the name of a region", () => {
    const heads = layout([side("P1"), side("P3")], [line], "fit", 2376, []).filter((c) => /^a\.\d/.test(c.id)), months = heads.map((c) => c.header);
    expect(months.slice(0, 5)).toEqual(["Sep 2025", "Oct", "Nov", "Dec", "Jan 2026"]);
    expect(months.slice(5).every((m) => m.length === 3)).toBe(true);
    for (const width of [1256, 1736, 2376]) expect(layout([side("P1"), side("P3")], [line], "fit", width, []).reduce((sum, c) => sum + c.width, 0)).toBeLessThanOrEqual(width);
    expect(layout([side("P1")], [line], "fit", 1736, []).filter((c) => /^\d/.test(c.id)).every((c) => c.header.length === 3)).toBe(true);        // one side has the years above
  });
  it("gives a column from another workspace room for its own heading and for the one above", () => {
    const extra = (group: string, ...headers: string[]): ExtraGroup[] => [{ group, columns: headers.map((header, i) => ({ id: `${i}`, header, data_class: "FORECAST", value: () => 1 })) }], letters = (text: string) => text.length * 5.5 + 17;
    const [oct, nov] = layout([side("P1")], [line], "fit", 1256, extra("Forecast", "Oct 2026", "Nov")).slice(-2);
    expect(oct!.width).toBeGreaterThanOrEqual(letters("Oct 2026"));
    expect(nov!.width).toBe(62);
    const alone = layout([side("P1"), side("P3")], [line], "fit", 1900, extra("East Coast, forecast", "Oct"), extra("Gulf Coast, forecast", "Oct")).slice(-2);
    expect(alone.map((c) => c.id)).toEqual(["a.added.0", "b.added.0"]);
    for (const c of alone) expect(c.width).toBeGreaterThanOrEqual(letters(c.group!));
  });
  it("keeps the current month of both sides in view beside a scenario, and gives up the share of the average for it", () => {
    const scenario = (group: string): ExtraGroup[] => [{ group, columns: ["Scenario", "Change"].map((header) => ({ id: header, header, data_class: "SCENARIO", value: () => 1 })) }];
    const two = (width: number) => layout([side("P1"), side("P3")], [line], "fit", width, scenario("East Coast, scenario"), scenario("Gulf Coast, scenario")), hasShare = (width: number) => two(width).some((c) => c.id === "a.share" || c.id === "b.share");
    expect(two(1256).reduce((sum, c) => sum + c.width, 0)).toBeLessThanOrEqual(1256);
    expect([hasShare(1256), hasShare(1736)]).toEqual([false, true]);
    expect(two(1256).filter((c) => c.strong).map((c) => c.id)).toEqual(["a.current", "b.current", "difference"]);
  });
});
