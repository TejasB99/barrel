import { describe, expect, it } from "vitest";
import type { Scenario, ScenarioResult } from "@/app/scenario";
import { EMPTY } from "./data";
import { homeOf, putAssumption, putResponse, putShock, reach, takeShock } from "./edit";
import { readOwn, writeOwn } from "./Reverse";

const timing = { label: "", enabled: true, start: "2027-01-01", days: 14, recovery: "immediate", recovery_days: 0 };
const spec = (more: object = {}) => ({
  name: "A", horizon_days: 120, responses: null, overrides: [], shocks: [{ id: "s1", type: "corridor_cut", origin: "ANY", destination: "P1", product: "DISTILLATE", size: 100, unit: "kb/d", ...timing }, { id: "s2", type: "refinery_outage", region: "P3", refinery_id: "r9", capacity_kbd: null, share_pct: 100, utilization_pct: null, ...timing }], ...more,
}) as unknown as Scenario;
const suggested = { id: "imports-p1", type: "imports", region: "P1", product: "DISTILLATE", partner: null, enabled: true, delay_days: null, ramp_days: null, limit_kbd: null, max_days: null };
const result = { responses: [{ id: "imports-p1", spec: suggested }] } as unknown as ScenarioResult;
const sizeOf = (s: Scenario) => (s.shocks![0] as { size: number }).size;

describe("where a value lives", () => {
  it("finds the field of a shock or a response, and leaves the rest to the list of changes", () => {
    const find = (id: string) => homeOf(id, spec(), result)?.field;
    expect(["shock.s1.size", "shock.s1.days", "shock.s2.share", "response.imports-p1.limit"].map(find)).toEqual(["size", "days", "share_pct", "limit_kbd"]);
    // The published capacity of a chosen refinery, a yield, and a shock that is gone.
    expect(["shock.s2.size", "yield.P3.GASOLINE", "shock.s9.size", "loss.passed_on"].map(find)).toEqual([undefined, undefined, undefined, undefined]);
  });
  it("writes a size into the shock and a yield into the changes", () => {
    const one = putAssumption(spec(), result, "shock.s1.size", { central: 150 }), two = putAssumption(one, result, "yield.P3.GASOLINE", { central: 50 });
    expect([sizeOf(two), two.overrides]).toEqual([150, [{ id: "yield.P3.GASOLINE", central: 50 }]]);
    expect(putAssumption(two, result, "yield.P3.GASOLINE", { low: null, central: null, high: null }).overrides).toEqual([]);
  });
  it("makes the suggested responses the reader's own when one of them changes", () => {
    expect(putAssumption(spec(), result, "response.imports-p1.delay", { central: 5 }).responses).toEqual([{ ...suggested, delay_days: 5 }]);
  });
});

describe("a range around a value", () => {
  const ranged = putAssumption(spec(), result, "shock.s1.size", { low: 90, high: 120 });
  it("stays while the value is inside it, and goes when the value or its unit leaves it", () => {
    expect(ranged.overrides).toEqual([{ id: "shock.s1.size", low: 90, high: 120 }]);
    expect(putShock(ranged, result, "s1", { size: 110 }).overrides).toHaveLength(1);
    expect(putShock(ranged, result, "s1", { days: 20 }).overrides).toHaveLength(1);
    expect(putShock(ranged, result, "s1", { size: 200 }).overrides).toEqual([]);
    expect(putShock(ranged, result, "s1", { size: 100, unit: "%" }).overrides).toEqual([]);
  });
  it("goes with its shock", () => expect(takeShock(ranged, "s1")).toMatchObject({ overrides: [], shocks: [{ id: "s2" }] }));
  it("gives way to a central value outside it", () => {
    const own = putAssumption(spec(), result, "yield.P3.JET", { low: 9, high: 11 });
    expect(putAssumption(own, result, "yield.P3.JET", { central: 12 }).overrides).toEqual([{ id: "yield.P3.JET", low: 9, high: null, central: 12 }]);
  });
});

it("keeps fields that depend on each other in step", () => {
  expect(putShock(spec(), result, "s1", { recovery: "linear" }).shocks![0]).toMatchObject({ recovery: "linear", recovery_days: 14 });
  expect(putShock(spec(), result, "s1", { recovery: "immediate" }).shocks![0]).toMatchObject({ recovery_days: 0 });
  const route = putShock(spec(), result, "s1", { origin: "P3" });
  expect(putShock(route, result, "s1", { destination: "P3" }).shocks![0]).toMatchObject({ origin: "ANY", destination: "P3" });
  expect(putResponse(spec(), result, "imports-p1", { enabled: false }).responses).toEqual([{ ...suggested, enabled: false }]);
});

it("shows enough days for a shock that lies far ahead, and never more than BARREL can project", () => {
  const days = (start: string, more: object = {}) => reach(putShock(spec(), result, "s1", { start, ...more }), "2026-12-18").horizon_days;
  expect([days("2027-01-01"), days("2027-06-01"), days("2027-06-01", { days: 60 }), days("2027-12-01", { days: 90 })]).toEqual([120, 208, 254, 364]);
});

it("keeps changed assumptions of a reverse question in the address", () => {
  const list = [{ id: "reverse.target", low: 95, central: null, high: 105 }, { id: "response.imports-p1.delay", low: null, central: 0, high: null }];
  expect(writeOwn(list)).toBe("reverse.target*95**105!response.imports-p1.delay**0*");
  expect(readOwn(writeOwn(list))).toEqual(list);
  expect([readOwn(""), readOwn("x***"), readOwn("x*a*b*c")]).toEqual([[], [], []]);
});

it("shares lost output with buyers in a scenario of the reader's own, as the ready-made ones do", () => expect(EMPTY.share_loss).toBe(true));
