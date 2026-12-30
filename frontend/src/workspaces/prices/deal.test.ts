import { describe, expect, it } from "vitest";
import { amountText, convert, enter, formatDeal, missing, OWN, parseDeal, requestOf, reusable, shown, type Deal } from "./deal";

const DEAL: Deal = { destination: { value: 330.25, unit: "cents" }, freight: { value: 900000, unit: "usd" }, other: { value: -1.5, unit: "cents" }, transit: 10, loss: 0.2, volume: 300000, forward: true, pipe: "P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN" };

describe("the worksheet in the address bar", () => {
  it("comes back as it was", () => {
    expect(parseDeal(formatDeal(DEAL))).toEqual(DEAL);
    expect(formatDeal(DEAL)).toBe("destination-330.25c_freight-900000d_other--1.5c_transit-10_loss-0.2_volume-300000_forward-1_pipe-P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN");
    expect(formatDeal({})).toBe("");
  });
  it("ignores what it does not understand", () => {
    expect(parseDeal("freight-9.5_transit-10c_speed-4_freight-abcc_loss-.2_forward-2_pipe-<b>_pipe-")).toEqual({ loss: 0.2 });
    expect(parseDeal("")).toEqual({});
  });
  it("fits in the address when every cell is filled", () => {
    const amount = { value: 1234.5678, unit: "cents" } as const;
    const all: Deal = {
      origin: amount, destination: amount, freight: amount, tariff: amount, terminal: amount, storage: amount, other: amount, quality: amount,
      transit: 365, hold: 730, loss: 19.99, rate: 12.125, lender: 12.125, volume: 10000000, forward: true, year360: true,
      pipe: "P3-P1-PIPE-PRODUCTSSE-BATONROUGE-GREENSBORO",
    };
    expect(formatDeal(all).length).toBeLessThanOrEqual(300);
  });
});

describe("a cell", () => {
  it("keeps the number and the unit of its column", () => {
    expect(enter({}, "freight.bbl", "2.10")).toEqual({ freight: { value: 2.1, unit: "bbl" } });
    expect(enter({ freight: { value: 2.1, unit: "bbl" } }, "freight.cents", "9.5")).toEqual({ freight: { value: 9.5, unit: "cents" } });
    expect(enter({}, "volume", "330,000")).toEqual({ volume: 330000 });
    expect(enter({}, "quality.cents", "\u22121.5")).toEqual({ quality: { value: -1.5, unit: "cents" } });
  });
  it("is not entered when it is empty, which is not the same as zero", () => {
    expect(enter({ freight: { value: 0, unit: "bbl" }, transit: 4 }, "freight.gal", " ")).toEqual({ transit: 4 });
    expect(enter({}, "freight.bbl", "0")).toEqual({ freight: { value: 0, unit: "bbl" } });
    expect(shown({}, "freight.bbl")).toBe("");
    expect(shown({ freight: { value: 0, unit: "bbl" } }, "freight.bbl")).toBe("0.00");
  });
  it("refuses text that is not a number", () => {
    for (const text of ["abc", "9.5.1", "1e5", "--2", "5 c"]) expect(enter({}, "freight.bbl", text)).toBeNull();
    // A decimal comma would be read as thousands: 95 in place of 9.5.
    for (const cell of ["freight.cents", "origin.gal", "loss", "rate"] as const) expect(enter({}, cell, "9,5")).toBeNull();
    expect(enter({}, "freight.usd", "900,000")).toEqual({ freight: { value: 900000, unit: "usd" } });
  });
  it("shows what was typed and the same amount in the other units", () => {
    const deal: Deal = { freight: { value: 9.5, unit: "cents" }, volume: 330000 };
    expect((["bbl", "gal", "cents", "usd"] as const).map((u) => shown(deal, `freight.${u}`))).toEqual(["3.99", "0.0950", "9.50", "1,316,700"]);
    // A price quoted to an eighth keeps its third decimal.
    expect(shown({ tariff: { value: 2.125, unit: "bbl" } }, "tariff.bbl")).toBe("2.125");
    expect(shown({ freight: { value: 900000, unit: "usd" } }, "freight.bbl")).toBe("");
  });
  it("converts through the barrel", () => {
    expect(convert({ value: 1, unit: "bbl" }, "cents")).toBeCloseTo(2.380952, 6);
    expect(convert({ value: 1, unit: "gal" }, "bbl")).toBe(42);
    expect(convert({ value: 900000, unit: "usd" }, "bbl", 300000)).toBe(3);
    expect(convert({ value: 3, unit: "bbl" }, "usd")).toBeNull();
    expect(amountText({ value: 900000, unit: "usd" })).toBe("$900,000");
    expect(amountText({ value: 9.5, unit: "cents" })).toBe("9.50 c/gal");
  });
});

describe("the question for the server", () => {
  it("waits for a price that only the reader can supply", () => {
    expect(missing({}, "ULSD_USGC", OWN)).toBe("destination");
    expect(missing({ forward: true }, "ULSD_USGC", "ULSD_NYH")).toBe("destination");
    expect(missing({ destination: { value: 0, unit: "cents" } }, OWN, OWN)).toBe("origin");
    expect(requestOf({ forward: true }, "ULSD_USGC", "ULSD_NYH", "c/gal", null)).toBeNull();
  });
  it("sends absent costs as null and never as zero", () => {
    const r = requestOf({ freight: { value: 9.5, unit: "cents" }, transit: 0 }, "ULSD_USGC", "ULSD_NYH", "$/bbl", "2022-06-30")!;
    expect(r).toMatchObject({ origin: { series: "ULSD_USGC", value: null }, basis: "spot", freight: { value: 9.5, unit: "c/gal" }, tariff: null, transit_days: 0, storage_days: null, volume_bbl: null, date: "2022-06-30", unit: "$/bbl" });
  });
  it("sends a typed price with its series, so the history stays", () => {
    const r = requestOf(DEAL, "ULSD_USGC", "ULSD_NYH", "c/gal", null)!;
    expect(r).toMatchObject({ basis: "forward", destination: { series: "ULSD_NYH", value: 330.25, unit: "c/gal" }, freight: { value: 900000, unit: "$" }, volume_bbl: 300000 });
  });
  it("carries the costs to another move, without the prices and the pipeline of this one", () => {
    expect(requestOf(DEAL, "ULSD_USGC", "ULSD_NYH", "c/gal", null)!.route).toBe(DEAL.pipe);
    expect(requestOf(reusable(DEAL), "ULSD_USGC", "DIESEL_LA", "c/gal", null)).toMatchObject({ basis: "spot", destination: { value: null }, freight: { value: 900000, unit: "$" }, transit_days: 10, route: null });
  });
});
