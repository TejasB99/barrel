import { describe, expect, it } from "vitest";
import { atStart, countdown, day, delta, inSentence, moment, num, ordinal, period, publisher, shortPeriod, shortSpan, some, span, tick, withUnit } from "./format";

describe("numbers", () => {
  it("never shows a missing value as zero", () => {
    expect(num(null, "kb/d")).toBe("n/r");
    expect(delta(undefined, "MMbbl")).toBe("n/r");
    expect(num(Number.NaN)).toBe("n/r");
    expect(num(0, "kb/d")).toBe("0.0");
  });
  it("uses the precision traders expect", () => {
    expect(num(1025.9, "kb/d")).toBe("1,026");
    expect(num(82.04, "kb/d")).toBe("82.0");
    expect(num(27.488, "MMbbl")).toBe("27.5");
    expect(num(3.42, "MMbbl")).toBe("3.42");
    expect(num(2.31456, "$/gal")).toBe("2.3146");
  });
  it("chooses the decimals after rounding, so 10.00 never stands beside 10.0", () => {
    expect([9.994, 9.998, 10].map((x) => num(x, "MMbbl"))).toEqual(["9.99", "10.0", "10.0"]);
    expect([99.94, 99.97, 100].map((x) => num(x, "kb/d"))).toEqual(["99.9", "100", "100"]);
    expect([-9.998, 99.96].map((x) => num(x))).toEqual(["\u221210.0", "100"]);
  });
  it("prints a difference like the same figure from a table, whatever noise its last digits carry", () => {
    expect(44.943 - 44.258, "the noise is real").not.toBe(0.685);
    expect([delta(44.943 - 44.258, "MMbbl"), delta(0.685, "MMbbl"), delta(-0.285, "MMbbl"), num(24.65, "kb/d")]).toEqual(["+0.69", "+0.69", "\u22120.29", "24.7"]);
  });
  it("counts events whole and their average with one decimal", () => expect([0, 2, 0.8].map((x) => num(x, "events"))).toEqual(["0", "2", "0.8"]));
  it("never says there was none when there was a little", () => expect([some(0.03), some(0), some(0.05), some(728.4), some(null), some(0.02, "%")]).toEqual(["<0.1", "0.0", "0.1", "728", "n/r", "<0.1"]));
  it("uses a true minus sign and always signs a change", () => {
    expect(num(-767.5, "kb/d")).toBe("\u2212768");
    expect(num(-0.033, "kb/d")).toBe("0.0");
    expect(delta(1.18, "MMbbl")).toBe("+1.18");
    expect(delta(-0.0001, "%")).toBe("0.0");
  });
  it("keeps axis ticks short", () => expect([0, 25, 0.5, -1250, 0.125].map(tick)).toEqual(["0", "25", "0.5", "\u22121,250", "0.125"]));
  it("fits names into sentences without losing abbreviations", () => {
    expect(["Crude oil", "Reformulated blendstock (RBOB)", "ULSD, Gulf Coast"].map(inSentence)).toEqual(["crude oil", "reformulated blendstock (RBOB)", "ULSD, Gulf Coast"]);
    expect(atStart("the five-year average")).toBe("The five-year average");
    expect(["November 2026", "Sep 2026", "May 2026", "Edition of November 2026", "Market hub", "Marine 2"].map(inSentence)).toEqual(["November 2026", "Sep 2026", "May 2026", "edition of November 2026", "market hub", "marine 2"]);
  });
  it("names a publisher as the trade does, and leaves other names alone", () => expect(["U.S. Energy Information Administration", "Oil & Gas Journal"].map(publisher)).toEqual(["EIA", "Oil & Gas Journal"]));
  it("writes units, dates and ranks", () => {
    expect(withUnit(4, "%")).toBe("4.0%");
    expect(period("2026-09-30", "M")).toBe("Sep 2026");
    expect([day("2026-12-18"), shortPeriod("2026-12-18", "W"), shortPeriod("2026-12-31", "M")]).toEqual(["18 Dec 2026", "18 Dec", "Dec"]);
    expect([1, 2, 3, 4, 11, 22, 53].map(ordinal)).toEqual(["1st", "2nd", "3rd", "4th", "11th", "22nd", "53rd"]);
  });
  it("writes release times and the time left", () => {
    expect(moment("2026-12-30T10:30:00-05:00", "America/New_York")).toBe("Wed 30 Dec, 10:30 AM EST");
    expect([50 * 3600e3, 23.2 * 3600e3, 90e3, -5].map(countdown)).toEqual(["2 d 2 h", "23 h 12 min", "2 min", "0 min"]);
  });
});

it("writes a span of days without repeating itself", () => {
  expect([span("2027-01-01", "2027-01-14"), span("2027-01-28", "2027-02-03"), span("2026-12-28", "2027-01-10"), span("2027-01-01", "2027-01-01")]).toEqual(["1 to 14 Jan 2027", "28 Jan to 3 Feb 2027", "28 Dec 2026 to 10 Jan 2027", "1 Jan 2027"]);
  expect([shortSpan("2026-12-28", "2027-01-10"), shortSpan("2027-01-01", "2027-01-14")]).toEqual(["28 Dec to 10 Jan", "1 to 14 Jan"]);
});
