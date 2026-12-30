import { describe, expect, it } from "vitest";
import { active, queryOf, slateOf } from "./filters";

describe("filters of the directory", () => {
  it("become the question for the server", () => {
    expect(queryOf({ unit: "FCC.COKER", main: "DISTILLATE", eia: "idle", min: "100", q: "gulf" }, { padd: ["P3"] })).toEqual({ padd: ["P3"], unit: ["FCC", "COKER"], main_product: ["DISTILLATE"], eia_class: "idle", min_kbd: 100, q: "gulf" });
    expect(queryOf({ st: "NJ" }, { state: ["NJ", "PA", "DE"] })).toMatchObject({ state: ["NJ"] });
  });
  it("leave out sizes that are no numbers", () => {
    const q = queryOf({ min: "abc", max: "-4" }, {});
    expect([q?.min_kbd, q?.max_kbd]).toEqual([undefined, undefined]);
    expect(queryOf({ min: "0", max: "50.5" }, {})).toMatchObject({ min_kbd: 0, max_kbd: 50.5 });
  });
  it("name what is switched on", () => expect(active({ q: "", st: "TX", max: "50" })).toEqual(["st", "max"]));
});

describe("the bar of yields", () => {
  it("adds up to the crude, or stays empty", () => {
    expect(slateOf({ gasoline_pct: 45, jet_pct: 10, diesel_pct: 32 })).toEqual({ gasoline: 45, jet: 10, diesel: 32, rest: 13 });
    expect(slateOf({ gasoline_pct: 60, jet_pct: 10, diesel_pct: 35 })!.rest).toBe(0);
    expect(slateOf({ gasoline_pct: null, jet_pct: null, diesel_pct: null })).toBeNull();
  });
});
