import { describe, expect, it } from "vitest";
import { bandEdges, chance, classesOf, compared, differs, furthest, isNew, PART_NAMES, PARTS, placeOn, reachOf, readWeights, reported, spansOf, usable, wholeRank, writeWeights, type Length } from "./facts";

describe("weights in the address", () => {
  it("come back as they were written", () => {
    const weights = { inventories: 35, cover: 25, momentum: 20, supply: 10, outflow: 10 };
    expect(writeWeights(weights)).toBe("inventories:35,cover:25,momentum:20,supply:10,outflow:10");
    expect(readWeights(writeWeights(weights))).toEqual(weights);
  });
  it("count a part that is left out as nothing", () => {
    expect(readWeights("cover:40")).toEqual({ inventories: 0, cover: 40, momentum: 0, supply: 0, outflow: 0 });
    expect(Object.keys(readWeights("cover:40")!)).toEqual(PARTS);
  });
  it("keep two decimals", () => expect(writeWeights({ inventories: 100 / 3 })).toMatch(/^inventories:33\.33,cover:0,/));
  it("are ignored when somebody types nonsense", () => {
    for (const text of ["", "cover", "cover:", "cover:-1", "cover:101", "cover:x", "price:10", "cover:1:2", "toString:5"]) expect(readWeights(text), text).toBeNull();
  });
  it("are the user's own only where they differ from the documented ones in their proportions", () => {
    const documented = { inventories: 35, cover: 25, momentum: 20, supply: 10, outflow: 10 };
    expect(differs(documented, documented)).toBe(false);
    expect(differs({ ...documented, supply: 10.01 }, documented)).toBe(false);          // the server rounds to two decimals
    expect(differs({ inventories: 27.78, cover: 27.78, momentum: 22.22, supply: 11.11, outflow: 11.11 }, documented)).toBe(true);
  });
  it("need one part that counts", () => {
    expect(usable(readWeights("cover:0")!)).toBe(false);
    expect(usable(readWeights("cover:1")!)).toBe(true);
  });
});

it("offers only the time spans that show less than the whole record", () => {
  const lengths: Length[] = [["2y", "2 years", 735], ["5y", "5 years", 1830]], long = ["2010-01-01", "2026-12-18"], short = ["2019-01-04", "2021-02-26"];
  expect(spansOf(long, lengths, "5y")).toMatchObject({ value: "5y", from: "2021-12-14" });
  expect(spansOf(long, lengths, "5y").options.map((x) => x.label)).toEqual(["2 years", "5 years", "Since 2010"]);
  expect(spansOf(short, lengths, "5y")).toEqual({ value: "all", from: undefined, options: [{ value: "2y", label: "2 years" }, { value: "all", label: "Since 2019" }] });
  expect(spansOf(undefined, lengths, "2y").from).toBeUndefined();
});

it("takes a date after the last report for the latest week", () => {
  expect(["2027-03-31", "2026-12-18", "2026-10-31", null].map((at) => reported(at, "2026-12-18"))).toEqual([null, null, "2026-10-31", null]);
  expect(reported("2027-03-31", undefined)).toBe("2027-03-31");
});

it("calls an alert new only in the week that raised it", () => {
  const alert = { kind: "seasonal" as const, active: true, fading: false, start: "2026-12-18", at: "2026-12-18" };
  expect(isNew(alert)).toBe(true);
  expect(isNew({ ...alert, start: "2026-12-11" })).toBe(false);
  expect(isNew({ ...alert, active: false })).toBe(false);
  expect(isNew({ ...alert, fading: true })).toBe(false);
});

it("puts every alert on one scale and keeps the far ones at its edge", () => {
  expect([[], [-3.1, 2], [7.7, null], [-9], [31.7]].map(reachOf)).toEqual([4, 4, 8, 10, 12]);
  expect([0, 8, -8, 20].map((v) => placeOn(8, v))).toEqual([50, 97, 3, 97]);
});

it("never calls a model certain", () => expect([99.998, 99.4, 0.03, 41.2, null].map(chance)).toEqual([">99%", "99%", "<1%", "41%", "n/r"]));
it("never rounds a rank up to every earlier week", () => expect([99.97, 99.94, 95.2].map(wholeRank)).toEqual([100, 99, 95]));

it("gives each band the edge where the one before it ends", () => {
  expect(bandEdges([{ id: "a", label: "A", upper: 20 }, { id: "b", label: "B", upper: 60 }]).map((b) => [b.lower, b.upper])).toEqual([[0, 20], [20, 60]]);
});

it("never blames EIA for a normal that has too few earlier years", () => expect(["n/r", "27.5", "+3.27"].map(compared)).toEqual(["n/a", "27.5", "+3.27"]));

it("names every class in a panel, and says that a score is derived", () => {
  expect(classesOf(["ESTIMATED", "REPORTED", "DERIVED", "UNAVAILABLE"])).toEqual(["REPORTED", "DERIVED", "ESTIMATED"]);
  expect(classesOf(["REPORTED", "UNAVAILABLE"])).toEqual(["REPORTED", "DERIVED"]);
});

it("finds the figure that stands furthest from normal, on either side", () => {
  const at = (score: number | null) => ({ score });
  expect(furthest([at(null), at(1.2), at(-2.5), at(2)])).toEqual(at(-2.5));
  expect(furthest([at(0)])).toEqual(at(0));
  expect([furthest([]), furthest([at(null)])]).toEqual([null, null]);
});

it("has a short name for every part", () => expect(Object.keys(PART_NAMES)).toEqual(PARTS));
