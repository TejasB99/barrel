import { describe, expect, it } from "vitest";
import { bodyOf, changeType, readBlend, usualBlend, withBlend, writeBlend, type Kind } from "./blend";
import { isOrdinary, limitColour, pressureColour, psi, shortLimit } from "./limits";
import { anchorOf, askFor, findArea, isInRegion, type Place } from "./place";

const area = (id: string, counties: string[], share: number, split: string[] = []): Place => ({ id, state: id.slice(0, 2), padd: { NY: "P1", MD: "P1", IL: "P2", TX: "P3", FL: "P1" }[id.slice(0, 2)]!, counties, split, share: { value: share } });

describe("the area on screen", () => {
  const now = [area("NY-new-york", ["36061", "36047"], 2.6), area("NY-rest", ["36001"], 1.2), area("MD-baltimore", ["24510", "24005"], 0.8), area("MD-rest", ["24023"], 0.2), area("IL-chicago", ["17063", "17031"], 2.1, ["17063"]), area("FL", ["12086"], 6.9)];
  const id = (wanted: string, region = "P1", known?: string) => findArea(now, wanted, region, known)?.id;

  it("is the one that the address names, by area, county or state", () => {
    expect([id("NY-rest"), id("24005"), id("NY"), id("FL"), id("36001", "P2")]).toEqual(["NY-rest", "MD-baltimore", "NY-new-york", "FL", "NY-rest"]);
  });

  it("is the price hub of the region without a choice, or with one that nobody knows", () => {
    expect([id("", "P1"), id("", "P2"), id("ZZ-nowhere", "P2"), id("99999", "US"), id("", "P5")]).toEqual(["NY-new-york", "IL-chicago", "IL-chicago", "NY-new-york", "NY-new-york"]);
    expect(findArea([], "FL", "P1")).toBeUndefined();
  });

  it("stays the same place in a year that draws its areas in another way", () => {
    const waived = [area("MD-rest", ["24023", "24510", "24005"], 0.9), area("MD-cecil", ["24015"], 1.4)];
    expect(findArea(waived, "MD-baltimore", "P1", "24005")?.id).toBe("MD-rest");
    expect(findArea(waived, "MD-baltimore", "P1")?.id).toBe("MD-cecil");      // a link from another year: the largest area of its state
  });

  it("asks for a county as a whole only where the reader named one", () => {
    const chicago = now[4]!;
    expect([askFor(chicago, "17063"), askFor(chicago, "IL-chicago"), askFor(chicago, "36061"), anchorOf(chicago)]).toEqual(["17063", "IL-chicago", "IL-chicago", "17031"]);
    expect([isInRegion(chicago, "US", []), isInRegion(chicago, "P1", ["NY"]), isInRegion(now[0]!, "P1B", ["NY", "NJ"]), isInRegion(now[5]!, "P1B", ["NY", "NJ"])]).toEqual([true, false, true, false]);
  });
});

describe("a limit", () => {
  it("is written as the trade writes it", () => {
    expect([psi(9), psi(7.4), psi(5.99), psi(13.5), psi(null)]).toEqual(["9.0", "7.4", "5.99", "13.5", "n/r"]);
    expect([shortLimit({ base: 7.4, e10: 7.4 }), shortLimit({ base: 7, e10: 8 }), shortLimit({ base: null, e10: null })]).toEqual(["7.4", "7.0 / 8.0", ""]);
    expect([isOrdinary({ base: 9, e10: 10 }), isOrdinary({ base: 9, e10: 9 })]).toEqual([true, false]);
  });

  it("is brighter the tighter it is, and neither unknown nor absent ever looks like a limit", () => {
    const steps = [7, 7.2, 7.4, 7.8, 8, 8.8, 9, 10].map(pressureColour);
    expect(steps).toEqual(["--mag-6", "--mag-6", "--mag-5", "--mag-4", "--mag-4", "--mag-3", "--mag-3", "--mag-2"]);
    expect([limitColour({ id: "unknown", e10: null }), limitColour({ id: "none", e10: null }), limitColour({ id: "13.5/14.5", e10: 14.5 })]).toEqual([null, "--bg-2", "--line-2"]);
  });
});

describe("a blend", () => {
  const kinds: Kind[] = [{ id: "CBOB", after_ethanol: false, usual_rvp: 9 }, { id: "RBOB", after_ethanol: true, usual_rvp: 7.4 }];

  it("starts as an ordinary barrel of its type, and the address leaves that out", () => {
    expect(readBlend({}, kinds)).toEqual({ type: "CBOB", octane: "REGULAR", rvp: 9, after: false, ethanol: 10, sulfur: null });
    expect(writeBlend(usualBlend(kinds, "CBOB"), kinds)).toEqual({});
    expect(writeBlend(usualBlend(kinds, "RBOB"), kinds)).toEqual({ type: "RBOB" });
  });

  it("comes back from the address as it went in", () => {
    const own = { type: "RBOB", octane: "PREMIUM", rvp: null, after: false, ethanol: 15, sulfur: 8 } as const;
    expect(readBlend(writeBlend(own, kinds), kinds)).toEqual(own);
    expect(withBlend({ level: "retail", rvp: "8", grade: "midgrade" }, usualBlend(kinds), kinds)).toEqual({ level: "retail" });
  });

  it("ignores what makes no sense in a link", () => {
    expect(readBlend({ type: "DIESEL", rvp: "50", ethanol: "x", sulfur: "-3", grade: "SUPER" }, kinds)).toEqual(usualBlend(kinds));
  });

  it("gets the pressure of its new type and keeps the rest", () => {
    const next = changeType({ ...usualBlend(kinds), octane: "PREMIUM", ethanol: 0, rvp: 8.1 }, "RBOB", kinds);
    expect(next).toEqual({ type: "RBOB", octane: "PREMIUM", rvp: 7.4, after: true, ethanol: 0, sulfur: null });
    expect(bodyOf(next, { area: "FL", date: "2027-07-15", level: "terminal" })).toEqual({ area: "FL", date: "2027-07-15", level: "terminal", type: "RBOB", octane: "PREMIUM", rvp: 7.4, rvp_after_ethanol: true, ethanol: 0, sulfur: null });
  });
});
