import { describe, expect, it } from "vitest";
import { isModelled, parseRef, productInLine } from "./lineage";

describe("references", () => {
  it("reads the parts of every kind that the server sends", () => {
    expect(parseRef("balance:M.GASOLINE.P1.imports@2026-09-30~avg")).toEqual({ kind: "balance", body: "M.GASOLINE.P1.imports", period: "2026-09-30", column: "avg" });
    expect(parseRef("forecast:W.stocks_end.DISTILLATE.US@2027-01-15~4w")).toEqual({ kind: "forecast", body: "W.stocks_end.DISTILLATE.US", period: "2027-01-15", column: "4w" });
    expect(parseRef("forecast:M.DISTILLATE.US.stocks_end@2027-06-30~20261218")?.column).toBe("20261218");
    expect(parseRef("nowcast:W.utilization.CRUDE.P3@2026-12-25")?.kind).toBe("nowcast");
    expect(parseRef("score:tightness.DISTILLATE.US.20-20-20-20-20@2026-12-18")?.body).toBe("tightness.DISTILLATE.US.20-20-20-20-20");
    expect(parseRef("price:HO@2026-12-18")).toBeNull();
  });
  it("keeps the capitals of a grade of crude", () => expect(["Crude oil", "Ultra-low sulfur diesel", "Mars Blend", "West Texas Intermediate (WTI)"].map(productInLine)).toEqual(["crude oil", "ultra-low sulfur diesel", "Mars Blend", "West Texas Intermediate (WTI)"]));
  it("knows which ones lead to a model", () => expect(["series:x@2026-12-18", "forecast:x@2026-12-18", "score:x@2026-12-18"].map(isModelled)).toEqual([false, true, true]));
});
