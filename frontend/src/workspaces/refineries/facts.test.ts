import { describe, expect, it } from "vitest";
import file from "./answers.fixture.json";
import type { Economics, Result } from "./data";
import { DRAWN, POOL } from "./diagram/plan";
import { flowsAt, tablesOf, undrawn } from "./facts";
import { barrel, isUnknown, marginCalculation, minus, quoted, sheetOf, signed } from "./margin";

const result = file.run as unknown as Result, e = file.economics as unknown as Economics;
const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);

describe("what runs through a place", () => {
  it("comes out again, but for the change of volume in the unit", () => {
    for (const u of result.units.filter((x) => x.exists && x.id !== "SULFUR")) {
      const flows = flowsAt(result, u.id), total = (way: string) => sum(flows.filter((f) => f.way === way).map((f) => f.now));
      expect(total("Out") - total("In") - u.gain_kbd, u.name).toBeCloseTo(0, 0);
    }
  });
  it("shares add up to 100% on either side, with the largest first", () => {
    for (const place of ["CDU", "COKER", "HCU", POOL]) for (const way of ["In", "Out"]) {
      const flows = flowsAt(result, place).filter((f) => f.way === way && f.now > 0);
      expect(sum(flows.map((f) => f.share)), `${place} ${way}`).toBeCloseTo(100, 6);
    }
    const out = flowsAt(result, "CDU").filter((f) => f.way === "Out").map((f) => Math.max(f.now, f.usual));
    expect(out).toEqual([...out].sort((a, b) => b - a));
  });
  it("shows a unit that is out with its usual streams and nothing now", () => {
    const flows = flowsAt(result, "FCC");
    expect(sum(flows.map((f) => f.now))).toBeCloseTo(0, 6);
    expect(sum(flows.map((f) => f.usual))).toBeGreaterThan(50);
  });
  it("names the thin streams that the diagram leaves out", () => {
    const share = undrawn(result, DRAWN) / sum(result.streams.map((x) => x.kbd));
    expect(share).toBeGreaterThan(0);
    expect(share).toBeLessThan(0.06);
  });
  it("gives every table of the panel as many cells as columns", () => {
    for (const t of tablesOf(result)) for (const row of t.rows()) expect(row).toHaveLength(t.columns.length);
  });
});

describe("the margin sheet", () => {
  const rows = sheetOf(e), of = (id: string) => rows.find((r) => r.id === id)!, amounts = (part: string, kinds: string[]) => sum(rows.filter((r) => r.part === part && kinds.includes(r.kind)).map((r) => signed(r, r.worth) ?? 0));
  it("is one sum from top to bottom", () => {
    expect(amounts("Sells", ["product"])).toBeCloseTo(of("product_worth").worth!, 2);
    expect(of("product_worth").worth! + amounts("Buys", ["crude", "feed", "input"])).toBeCloseTo(of("gross_margin").worth!, 1);
    expect(of("gross_margin").worth! + signed(of("variable_cost"), of("variable_cost").worth)!).toBeCloseTo(of("contribution_margin").worth!, 6);
    expect(of("contribution_margin").worth! + signed(of("fixed_cost"), of("fixed_cost").worth)!).toBeCloseTo(of("cash_margin").worth!, 6);
  });
  it("gives renewable fuel credits a line of their own, and the sum stays right", () => {
    const line = (id: string) => e.lines.find((l) => l.id === id)!, extra = 11.5, usual = 11.7, owes = { ...line("energy"), id: "credits", name: "Of these costs: renewable fuel credits", now: extra, usual, now_day: 100 };
    const more = (id: string, sign: number) => ({ ...line(id), now: line(id).now + sign * extra, usual: line(id).usual + sign * usual, now_day: line(id).now_day + sign * 100 });
    const later = { ...e, lines: [...e.lines.filter((l) => !["variable_cost", "contribution_margin", "cash_margin", "credits"].includes(l.id)), more("variable_cost", 1), more("contribution_margin", -1), more("cash_margin", -1), owes], costs: [...e.costs.filter((c) => c.id !== "credits"), { ...e.costs[0]!, id: "credits", name: "Renewable fuel credits (RINs)" }] } as Economics;
    const sheet = sheetOf(later), at = (id: string) => sheet.find((r) => r.id === id)!, amount = (id: string) => signed(at(id), at(id).worth)!;
    expect(amount("credits")).toBe(-extra);
    expect(amount("gross_margin") + amount("credits") + amount("other_variable")).toBeCloseTo(amount("contribution_margin"), 6);
    const c = marginCalculation(later, "contribution_margin"), [gross, ...taken] = c.inputs.map((i) => i.value!);
    expect(gross! - sum(taken)).toBeCloseTo(c.value!, 6);
    // Without a source there is no figure for that time, and the sheet says so.
    expect([isUnknown(at("credits")), isUnknown(sheetOf({ ...later, costs: later.costs.map((x) => (x.id === "credits" ? { ...x, source: null, yours: false } : x)) }).find((r) => r.id === "credits")!)]).toEqual([false, true]);
    // The result comes before the inputs, so that it stays in view.
    expect(sheet.findIndex((r) => r.id === "cash_margin")).toBeLessThan(sheet.findIndex((r) => r.id === "operating"));
  });
  it("lists no product that the plant does not make, unless the reader gives it a yield", () => {
    const [first, ...others] = e.products, bare = { ...e, products: [{ ...first!, kbd: 0, worth: 0, usual_worth: 0 }, ...others] }, has = (own: Record<string, number>) => sheetOf(bare, own).some((r) => r.id === first!.id);
    expect([has({}), has({ [first!.id]: 5 })]).toEqual([false, true]);
  });
  it("marks a price and a cost of the reader's own, and keeps the usual ones", () => {
    const gasoline = of("GASOLINE"), way = of("transport");
    expect(gasoline.kind === "product" && [gasoline.price.kind, gasoline.price.value, gasoline.price.usual > 90]).toEqual(["yours", 100, true]);
    expect(way.kind === "input" && [way.cost.yours, way.cost.value, way.worth]).toEqual([true, 2, 2]);
  });
  it("explains a total with the lines that make it", () => {
    const c = marginCalculation(e, "gross_margin"), [worth, ...taken] = c.inputs.map((i) => i.value!);
    expect(worth! - sum(taken)).toBeCloseTo(c.value!, 6);
    expect(sum(marginCalculation(e, "product_worth").inputs.map((i) => i.value!))).toBeCloseTo(of("product_worth").worth!, 1);
  });
  it("writes a loss with a true minus sign, and leaves other dashes alone", () => {
    expect(minus("The cash margin is -$2.80 or $1.85 in place of -$1.98. Low-sulfur fuel.")).toBe("The cash margin is \u2212$2.80 or $1.85 in place of \u2212$1.98. Low-sulfur fuel.");
  });
  it("changes dollars a barrel to cents a gallon and back", () => {
    expect(quoted(100, "cents")).toBeCloseTo(238.095, 3);
    expect(barrel(quoted(87.31, "cents"), "cents")).toBeCloseTo(87.31, 9);
    expect(quoted(87.31, "bbl")).toBe(87.31);
  });
});
