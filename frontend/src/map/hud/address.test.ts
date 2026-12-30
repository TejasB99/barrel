import { describe, expect, it } from "vitest";
import { PLACES, viewOf, type PlaceId } from "../engine/places";
import { isOn, readLayers, readMode, readView, writeLayers, writeView } from "./address";

describe("view in the address bar", () => {
  it("opens every named place again, within the rounding", () => {
    for (const id of Object.keys(PLACES) as PlaceId[]) {
      const view = viewOf(id), back = readView(writeView(view))!;
      expect(Math.abs(back.x - view.x)).toBeLessThanOrEqual(0.0501);
      expect(Math.abs(back.y - view.y)).toBeLessThanOrEqual(0.0501);
      expect(back.scale / view.scale).toBeCloseTo(1, 3);
      expect(back.pitch).toBeCloseTo(view.pitch, 1);
    }
  });

  it("writes the same text after a round trip, so a link never drifts", () => {
    const text = writeView({ x: -1234.5678, y: 987.6543, scale: 1.234567, bearing: 371.26, pitch: 38.04 });
    expect(text).toBe("-1234.6_987.7_1.235_11.3_38");
    expect(writeView(readView(text)!)).toBe(text);
  });

  it("writes no negative zero", () => expect(writeView({ x: -0.01, y: 1000, scale: 1, bearing: -0.01, pitch: 0 })).toBe("0_1000_1_0_0"));

  it("refuses text that is not a view", () => {
    for (const text of ["", "1_2_3", "1_2_3_4_x", "1__3_4_5", "99999_1000_1_0_0", "0_1000_900_0_0", "0_1000_1_0_89"]) expect(readView(text)).toBeNull();
  });
});

describe("layers in the address bar", () => {
  it("holds only what differs from the default", () => {
    expect(writeLayers({ storms: true, rail: false, names: true })).toBe("-rail_storms");
    expect(writeLayers({})).toBe("");
  });
  it("reads its own text back and ignores what it does not know", () => {
    expect(readLayers("-rail_storms")).toEqual({ rail: false, storms: true });
    expect(readLayers("-tiles_unicorns_names")).toEqual({});
  });
  it("starts from the layers of a screen, and names only what the reader changed there", () => {
    const own = { storms: true };
    expect(readLayers("", own)).toEqual({ storms: true });
    expect(readLayers("-storms_-rail", own)).toEqual({ storms: false, rail: false });
    expect(writeLayers({ storms: true, rail: false }, own)).toBe("-rail");
    expect(writeLayers({ storms: false }, own)).toBe("-storms");
  });
  it("names a part of a layer like any other", () => {
    expect(writeLayers({ crudeLines: false, stateLines: false })).toBe("-stateLines_-crudeLines");
    expect(readLayers("-stateLines_-crudeLines")).toEqual({ crudeLines: false, stateLines: false });
  });
  it("falls back to the default", () => {
    expect(isOn({}, "refineries")).toBe(true);
    expect(isOn({}, "storms")).toBe(false);
    expect(isOn({ storms: true }, "storms")).toBe(true);
  });
});

it("knows the four modes and nothing else", () => {
  expect(readMode("flows")).toBe("flows");
  expect(readMode("satellite")).toBeNull();
  expect(readMode(undefined)).toBeNull();
});
