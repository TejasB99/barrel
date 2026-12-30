import { describe, expect, it } from "vitest";
import { bodyOf, carry, gradeOf, marketOf, put, readAsk, settle, toUnit, writeAsk, type Ask } from "./ask";

const NONE: Ask = { ways: [], own: [], edits: [], waits: {} };

describe("the question in the address bar", () => {
  it("comes back the same", () => {
    const ask: Ask = {
      to: "new_york_harbor", grade: "RBOB", kb: 1200, days: 20, order: "2026-12-29", need: "2027-01-28", ways: ["pipeline", "marine"], rvp: 8.8,
      own: [{ place: "rotterdam", value: 128.5, unit: "$/bbl" }, { place: "saint_john", value: 305.25, unit: "c/gal" }, { place: "tuxpan", example: true }, { place: "augusta", series: "USER.med" }],
      edits: [{ option: "P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN", line: "transport", value: 3.1 }, { option: "CAE-P1-SHIP-SAINTJOHN-NEWYORK", line: "transit_days", value: 4 }], waits: { marine: 6 },
    };
    expect(readAsk(writeAsk(ask))).toEqual(ask);
  });

  it("leaves out what follows the starting values", () => {
    expect(writeAsk(NONE)).toEqual({});
    expect(writeAsk({ ...NONE, ways: ["pipeline", "marine", "rail", "truck"] })).toEqual({});
  });

  it("ignores the broken parts of a shortened link", () => {
    const ask = readAsk({ own: "rotterdam*12x**tuxpan**augusta*130", cost: "A*transport", wait: "plane*3**marine*x", kb: "many", need: "soon", by: "marine_plane" });
    expect(ask).toEqual({ ...NONE, ways: ["marine"], own: [{ place: "augusta", value: 130, unit: "$/bbl" }] });
  });
});

describe("the request", () => {
  it("starts from the shared product and region, and leaves the rest to the server", () => {
    const body = bodyOf(NONE, { to: marketOf("P5"), grade: gradeOf("DISTILLATE")! });
    expect(body).toMatchObject({ destination: "los_angeles", grade: "ULSD", modes: [], prices: [], edits: [], waits: [] });
    expect(body).not.toHaveProperty("volume_kb");
  });

  it("sends a price in the unit in which it was typed", () => {
    const { prices } = bodyOf(readAsk({ own: "rotterdam*305.25c**tuxpan*ex**augusta*=USER.med" }), { to: "new_york_harbor", grade: "ULSD" });
    expect(prices).toMatchObject([{ place: "rotterdam", value: 305.25, unit: "c/gal", example: false }, { place: "tuxpan", value: null, example: true }, { place: "augusta", value: null, price_id: "USER.med" }]);
  });

  it("knows no grade for a product that the model does not cover", () => {
    expect(gradeOf("CRUDE", "los_angeles")).toBeUndefined();
    expect(marketOf("P1A")).toBe("boston");
  });
});

describe("a change on another part of the screen", () => {
  const catalogue = { destinations: [{ id: "boston", region: "P1" }, { id: "chicago", region: "P2" }], products: [{ id: "DISTILLATE", grades: [{ id: "ULSD" }, { id: "HEATING_OIL" }] }, { id: "JET", grades: [{ id: "JET" }] }] } as never;
  const ask: Ask = { ...NONE, to: "chicago", grade: "HEATING_OIL", need: "2027-01-28", own: [{ place: "rotterdam", value: 128.5, unit: "$/bbl" }, { place: "tuxpan", example: true }], edits: [{ option: "A", line: "transport", value: 3 }], waits: { marine: 4 } };

  it("keeps a destination and a grade only while they fit", () => {
    expect(settle(ask, "DISTILLATE", "P2", catalogue)).toEqual({ to: "chicago", grade: "HEATING_OIL" });
    expect(settle(ask, "JET", "P1", catalogue)).toEqual({ to: "new_york_harbor", grade: "JET" });
    expect(settle({ ...NONE, to: "boston" }, "DISTILLATE", "P1A", catalogue).to).toBe("boston");       // New England is a part of the East Coast
    expect(settle(ask, "DISTILLATE", "US", catalogue).to).toBe("chicago");
    expect(settle(NONE, "CRUDE", "P1", catalogue).grade).toBeUndefined();
  });

  it("starts from the grade that may be sold at the place: California takes only its own", () => {
    expect(["new_york_harbor", "los_angeles"].map((place) => gradeOf("GASOLINE", place))).toEqual(["GASOLINE_CONV", "RBOB"]);
    expect(["phoenix", "san_francisco"].map((place) => gradeOf("DISTILLATE", place))).toEqual(["ULSD", "ULSD_CARB"]);
    expect(gradeOf("GASOLINE_CONV", "los_angeles")).toBe("GASOLINE_CONV");                                // the reader asked for that very grade
    expect(settle(NONE, "GASOLINE", "P5")).toEqual({ to: "los_angeles", grade: "RBOB" });
  });

  it("drops what belonged to the old product, region or day", () => {
    const still = { product: false, region: false, day: false };
    expect(carry(ask, { ...still, product: true })).toMatchObject({ own: [{ place: "tuxpan", example: true }], edits: [], to: "chicago", waits: { marine: 4 } });
    expect(carry(ask, { ...still, region: true })).toMatchObject({ own: ask.own, edits: [], to: undefined, grade: "HEATING_OIL" });
    expect(carry(ask, { ...still, day: true })).toMatchObject({ own: [{ place: "tuxpan", example: true }], edits: ask.edits, need: undefined, to: "chicago" });
  });
});

it("turns cents a gallon into dollars a barrel and back", () => {
  expect(toUnit(300, "c/gal", "$/bbl")).toBeCloseTo(126);
  expect(toUnit(126, "$/bbl", "c/gal")).toBeCloseTo(300);
});

it("replaces, adds and removes one item of a list", () => {
  const all = [{ id: "a", v: 1 }, { id: "b", v: 2 }], is = (id: string) => (x: { id: string }) => x.id === id;
  expect(put(all, is("b"), { id: "b", v: 3 })).toEqual([{ id: "a", v: 1 }, { id: "b", v: 3 }]);
  expect(put(all, is("c"), { id: "c", v: 3 })).toHaveLength(3);
  expect(put(all, is("a"), null)).toEqual([{ id: "b", v: 2 }]);
});
