import { describe, expect, it } from "vitest";
import { changesIn, chunks, editsIn, formatMoney, formatRun, moneyBody, NO_MONEY, parseMoney, parseRun, parseSubject, portable, readLong, runBody, subjectText, USUAL, writeLong, type Money, type Run } from "./settings";

const run: Run = { rate: { unit: "kbd", value: 620.5 }, crude: "medium_sour", running: { FCC: 0, COKER: 50 }, limits: { REFORMER: 80 }, shift: -20, gain: 0.5, own: { "fcc.gasoline": 52, "blend.octane_min": 84.25 } };
const money: Money = { prices: { GASOLINE: 102.5, COKE: -3 }, yields: { DISTILLATE: 40 }, costs: { transport: 2.1, variable_pct: 30 }, days: 21 };

describe("a run in the address", () => {
  it("comes back as it was", () => {
    expect(parseRun(formatRun(run))).toEqual(run);
    expect(parseRun(formatRun({ ...run, rate: { unit: "pct", value: 95.5 } })).rate).toEqual({ unit: "pct", value: 95.5 });
    expect(parseMoney(formatMoney(money))).toEqual(money);
  });
  it("is empty for the usual run", () => {
    expect([formatRun(USUAL), formatMoney(NO_MONEY)]).toEqual(["", ""]);
    expect([parseRun(""), parseMoney("")]).toEqual([USUAL, NO_MONEY]);
  });
  it("leaves out parts that make no sense and keeps the others", () => {
    expect(parseRun("pct-90*nonsense*on.FCC-x*max.-3*shift--40*on.COKER-0")).toEqual({ ...USUAL, rate: { unit: "pct", value: 90 }, shift: -40, running: { COKER: 0 } });
    expect(parseMoney("p.GASOLINE-abc*c.rent-4*days-2.5*y.JET-10")).toEqual({ ...NO_MONEY, yields: { JET: 10 } });
  });
  it("splits a long text between two parts, and puts it together again", () => {
    const own = Object.fromEntries(Array.from({ length: 60 }, (_, i) => [`unit.assumption_${i}`, i + 0.125])), text = formatRun({ ...USUAL, own }), params = writeLong({ tab: "process", run4: "old", runner: "x" }, "run", text);
    expect(chunks(text).every((c) => c.length <= 280)).toBe(true);
    expect(Object.keys(params).filter((k) => k.startsWith("run")).length).toBeGreaterThan(4);
    expect(params).toMatchObject({ tab: "process", runner: "x" });
    expect(parseRun(readLong(params, "run")).own).toEqual(own);
    expect(writeLong(params, "run", "")).toEqual({ tab: "process", runner: "x" });
  });
  it("counts what differs from the usual run", () => {
    expect([changesIn(USUAL), changesIn(run), editsIn(NO_MONEY), editsIn(money)]).toEqual([0, 9, 0, 6]);
  });
  it("keeps percentages for another plant and drops barrels", () => {
    expect(portable(run)).toEqual({ ...run, rate: undefined, limits: {} });
    expect(portable({ ...run, rate: { unit: "pct", value: 90 } }).rate).toEqual({ unit: "pct", value: 90 });
  });
});

describe("the plant of the model", () => {
  it("is a refinery, a region or a type", () => {
    for (const id of ["bayway-nj", "RD_3B", "P3", "US", "type-complex"]) expect(subjectText(parseSubject(id)!)).toBe(id);
    expect([parseSubject("P3")!.kind, parseSubject("RD_EC")!.kind, parseSubject("type-simple"), parseSubject("bayway-nj")!.kind, parseSubject("")]).toEqual(["region", "region", { kind: "type", id: "simple" }, "refinery", null]);
  });
  it("asks the server for exactly one plant", () => {
    expect(runBody({ kind: "refinery", id: "bayway-nj" }, 50, USUAL)).toMatchObject({ refinery: "bayway-nj", running_pct: {}, shift_pct: 0 });
    expect(runBody({ kind: "type", id: "simple" }, 50, run)).toMatchObject({ type: "simple", size_kbd: 50, crude_kbd: 620.5, crude: "medium_sour", limits_kbd: { REFORMER: 80 }, extra_gain_pct: 0.5 });
    const body = moneyBody({ kind: "region", id: "P3" }, 50, { ...USUAL, rate: { unit: "pct", value: 90 } }, money);
    expect(body).toMatchObject({ region: "P3", utilization_pct: 90, transport: 2.1, variable_pct: 30, days: 21, prices: money.prices, yields: money.yields });
    expect(body).not.toHaveProperty("crude_kbd");
  });
});
