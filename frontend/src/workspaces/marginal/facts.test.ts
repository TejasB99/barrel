import { describe, expect, it } from "vitest";
import type { Option } from "./data";
import { gapText, pickedOf, placesOf, routesOf, scaleFor, scaleOf, segments, shortRoute, spareText } from "./facts";

const amount = (value: number | null) => ({ value, unit: "$/bbl", data_class: "SCENARIO", ref: null, period: null, note: null });
const option = (id: string, landed: number | null, more: Partial<Record<keyof Option, unknown>> = {}) => ({
  id, source: id, route: `Tanker from ${id}`, mode: "marine", rank: landed === null ? null : 1, problems: [], origin_price: amount(landed === null ? null : landed - 5), landed: amount(landed), landed_low: landed && landed - 1, landed_high: landed && landed + 2,
  path: [{ id, name: id, lat: 30, lon: -90 }, { id: "market", name: "Market", lat: 40, lon: -74 }], parts: [], lines: [], buy_below: null, timing: { status: "in_time", spare_days: 9, arrive: "2027-01-19" }, volume: { status: "fits", spare: amount(500) }, ...more,
}) as unknown as Option;

describe("the build-up bar", () => {
  it("starts at the origin price and ends at the landed cost", () => {
    const parts = [{ part: "origin", label: "", value: 100 }, { part: "transport", label: "", value: 3 }, { part: "terminal", label: "", value: 0.4 }, { part: "handling", label: "", value: 0.1 }, { part: "quality", label: "", value: -0.5 }, { part: "loss", label: "", value: 0 }];
    const bar = segments({ parts }, 100);
    expect(bar.map((x) => x.id)).toEqual(["transport", "terminal", "rest"]);
    expect(bar[0]).toMatchObject({ from: 100, to: 103 });
    expect(bar.at(-1)!.to).toBeCloseTo(103);
  });

  it("puts every option and the local price on one scale with round marks", () => {
    const scale = scaleFor({ options: [option("a", 139.56), option("b", 142.46)], local: { price: amount(142.3) } as never })!;
    expect(scale.min).toBeLessThan(134.56);
    expect(scale.max).toBeGreaterThan(144.46);
    expect(scale.ticks).toEqual([136, 138, 140, 142, 144]);
    expect(scale.at(scale.max)).toBe(1);
    expect(scaleFor({ options: [option("a", 139.56), option("late", 20, { rank: null })], local: null })!.min).toBeGreaterThan(130);
    expect(scaleOf([0, 12_000], 5)!.ticks).toEqual([0, 5000, 10_000]);
    expect(scaleOf([])).toBeNull();
  });
});

describe("words", () => {
  it("says how much time is left", () => {
    const at = (status: string, spare_days: number | null) => spareText({ status, spare_days } as Option["timing"]);
    expect([at("in_time", 9), at("at_risk", 1), at("late", -3), at("unknown", null)]).toEqual(["9 days spare", "1 day spare, may slip", "3 days late", "no date"]);
  });

  it("leaves out the destination that the title names, keeps the end of a pipeline in another town, and names the flag", () => {
    expect(["Tanker to New York Harbor on a US ship", "Tanker to New York Harbor on a foreign ship under the waiver", "Colonial Pipeline to Linden, NJ", "Tanker to New York Harbor"].map((r) => shortRoute(r, "New York Harbor")))
      .toEqual(["Tanker, US flag", "Tanker, foreign flag with waiver", "Colonial Pipeline to Linden, NJ", "Tanker"]);
  });

  it("calls a difference of nothing the same", () => expect([gapText(0.001), gapText(-2.74), gapText(null)]).toEqual(["same", "\u22122.74", "n/r"]));
});

describe("the map", () => {
  const answer = { options: [option("best", 139.56), option("late", 150, { rank: null, problems: ["It arrives after the day you need it."] })], needs_price: [option("ME-JUBAIL-CAPE", null), option("far", null, { problems: ["Too late."] })] };
  it("never draws an option without a price as ranked", () => {
    const routes = routesOf(answer, "best");
    expect(routes.map((r) => r.state)).toEqual(["next", "closed", "open", "closed"]);
    expect(routes[0]).toMatchObject({ isChosen: true, note: "139.56, lands 19 Jan" });
    expect(routes[2]).toMatchObject({ by: "cape", note: "needs your price" });
  });

  it("says beside the cost that the price was typed or made up", () => {
    const at = (basis: string) => routesOf({ options: [option("rotterdam", 133.9, { lines: [{ basis }] })], needs_price: [] }, undefined)[0]!;
    expect([at("Your figure"), at("Hypothetical example")].map((r) => [r.note, r.value])).toEqual([["133.90 at your price", "133.90 $/bbl at your price"], ["133.90 at an example price", "133.90 $/bbl at an example price"]]);
    expect(at("Public source")).toMatchObject({ note: "133.90, lands 19 Jan", value: "133.90 $/bbl" });
  });

  it("opens on the trips that can do the job, as far as they lie on the map", () => {
    const far = option("jubail", null, { path: [{ id: "jubail", name: "Jubail", lat: 27, lon: 49.6 }, { id: "market", name: "Market", lat: 40, lon: -74 }] });
    expect(placesOf({ options: [option("a", 139)], needs_price: [far, option("b", null, { problems: ["Too late."], path: [{ id: "b", name: "b", lat: 47, lon: -122 }, { id: "market", name: "Market", lat: 40, lon: -74 }] })] })).toEqual([{ lat: 30, lon: -90 }, { lat: 40, lon: -74 }, { lat: 40, lon: -74 }]);
  });

  it("falls back to the best option when the chosen one has gone", () => {
    expect(pickedOf(answer, "gone")!.id).toBe("best");
    expect(pickedOf({ options: [], needs_price: answer.needs_price }, "")!.id).toBe("ME-JUBAIL-CAPE");
  });
});
