import { describe, expect, it } from "vitest";
import type { Schema } from "@/api/client";
import { dateOf, impactOf, runsOf, stormsNow, tracksUntil, weekOf, type ScenarioResult } from "./data";
import file from "./scenario.fixture.json";

// A real answer of the API, cut down to the parts that the map reads.
const result = file.result as unknown as ScenarioResult, plants = { refineries: file.plants } as unknown as Schema<"Plants">;

describe("impactOf", () => {
  const impact = impactOf(result, "DISTILLATE", plants);

  it("takes runs from the plants that the scenario names", () => {
    expect(impact.name).toBe("A plant, a storm and a pipeline");
    // 60% of one plant, and all of the plant in the path of the storm. The third outage is switched off.
    expect(impact.outages).toEqual({ "port-arthur-motiva-tx": 0.6, "galveston-bay-tx": 1 });
  });

  it("gives stocks with and without the scenario on the last day", () => {
    const cell = result.overlay.cells.find((c) => c.region === "P1" && c.product === "DISTILLATE")!;
    expect(impact.stocks.P1!.scenario).toBe(cell.end_level);
    expect(impact.stocks.P1!.scenario - impact.stocks.P1!.base).toBeCloseTo(cell.end_change, 9);
    expect(impactOf(result, "JET", plants).stocks.P1).not.toEqual(impact.stocks.P1);
  });

  it("gives the movements of the product on screen, not of another", () => {
    expect(impact.movements["P3>P1"]).toEqual({ base: 829.2153794127785, scenario: 596.2938414715006 });
    expect(impactOf(result, "CRUDE", plants).movements["P3>P1"]).toEqual({ base: 234.11899641577054, scenario: 210.70709677419347 });
    expect(impactOf(result, "PROPANE", plants).movements).toEqual({});
  });

  it("leaves out the usual movements where a screen asks for the changes, but not for a product that the scenario leaves alone", () => {
    expect([impact.alone, impactOf(result, "DISTILLATE", plants, true).alone, impactOf(result, "PROPANE", plants, true).alone]).toEqual([false, true, false]);
  });

  it("names the days of the shock for the movements, also where a screen shows the stocks of another day", () => {
    expect(impact.during).toEqual(["2027-01-01", "2027-01-21"]);
    const later = impactOf({ ...result, overlay: { ...result.overlay, end: "2027-02-05" } }, "DISTILLATE", plants);
    expect([later.day, later.during]).toEqual(["2027-02-05", impact.during]);
  });

  it("points at no pipeline, port or terminal, because the result names none", () => expect(impact.limits).toEqual([]));

  it("counts a unit outage by the crude that is not run", () => {
    const unit = { ...result, scenario: { shocks: [{ id: "u", type: "unit_outage", refinery_id: "beaumont-tx", unit: "FCC" }] }, production: [{ shock: "u", crude_rate: 153 }] } as unknown as ScenarioResult;
    expect(impactOf(unit, "DISTILLATE", plants).outages["beaumont-tx"]).toBeCloseTo(153_000 / 612_000, 9);
    // Without the plants nobody knows the share, so the map claims nothing.
    expect(impactOf(unit, "DISTILLATE").outages).toEqual({});
  });
});

describe("storms", () => {
  const track = (id: string, times: string[], wind_kt: (number | null)[]) => ({ properties: { id, name: id, times, wind_kt }, geometry: { coordinates: times.map((_, i): [number, number] => [-90 + i, 25 + i]) } });
  const season = { metadata: { source: "NOAA", first_season: 2000, last_season: 2025 }, features: [track("HARVEY", ["2017-08-24T00:00Z", "2017-08-26T00:00Z", "2017-08-30T00:00Z"], [60, 115, null]), track("IDA", ["2021-08-28T00:00Z"], [70])] };

  it("draws the season on screen, and no further than the date on screen", () => {
    expect(tracksUntil(season, "2017-08-25").map((s) => [s.name, s.points.length])).toEqual([["HARVEY", 1]]);
    expect(tracksUntil(season, "2017-08-26")[0]!.points.at(-1)).toEqual([-89, 26, 115, "2017-08-26T00:00Z"]);
    expect(tracksUntil(season, "2017-08-20")).toEqual([]);
    expect(tracksUntil(season, "2026-12-18")).toEqual([]);
  });

  it("leaves out a point without wind speed", () => expect(tracksUntil(season, "2017-12-31")[0]!.points).toHaveLength(2));

  it("shows an active storm only when its place and wind are known", () => {
    const storm = { id: "AL01", name: "Ana", lon: -80, lat: 25, wind_kt: 50, observed_at: "2026-06-01T12:00Z", retrieved_at: "2026-06-01T13:00Z" };
    const answer = { storms: { records: [storm, { ...storm, id: "AL02", wind_kt: null }], source: "NHC" } } as unknown as Schema<"Hazards">;
    expect(stormsNow(answer)).toEqual([{ id: "AL01", name: "Ana", active: true, points: [[-80, 25, 50, "2026-06-01T12:00Z"]], source: "NHC" }]);
  });
});

describe("dates of the history", () => {
  const data = { dates: ["2016-01-01", "2016-01-08", "2016-01-15"] } as Schema<"Playback">;

  it("treats the last week as the latest, so the map follows new releases", () => {
    expect(dateOf(data, 2)).toBeNull();
    expect(dateOf(data, 0.4)).toBe("2016-01-01");
    expect(weekOf(data, null)).toBe(2);
  });

  it("finds the week of any day", () => {
    expect(weekOf(data, "2016-01-08")).toBe(1);
    expect(weekOf(data, "2016-01-14")).toBe(1);
    expect(weekOf(data, "2015-06-30")).toBe(0);
    expect(weekOf(data, "2030-01-04")).toBe(2);
  });
});

it("lights refineries only where EIA reports their utilization", () => {
  const answer = { regions: [{ id: "P1", utilization: { value: 93.4 } }, { id: "P1A", utilization: null }, { id: "P2", utilization: { value: null } }] } as unknown as Schema<"RegionsResponse">;
  expect(runsOf(answer)).toEqual({ P1: 93.4 });
});
