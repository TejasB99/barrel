import { beforeAll, describe, expect, it } from "vitest";
import { editionsOf, serveData } from "../sites/disk";
import { busiest, loadStretches, waterCard, widthOf, type Stretch } from "./index";

let all: Stretch[];
beforeAll(async () => { serveData(); all = await loadStretches(); });

describe("waterways that carry petroleum", () => {
  it("are led by the ship channels of the Gulf", () => {
    const [first, ...rest] = busiest(all);
    expect([first!.name, first!.oil]).toEqual(["Houston Ship Channel", 204]);
    expect(rest.map((s) => s.name)).toEqual(expect.arrayContaining(["Corpus Christi Ship Channel", "Mississippi River", "Gulf Intracoastal Waterway", "Ohio River", "Delaware River"]));
  });

  it("have a width that follows the tonnage", () => {
    expect(widthOf(200) / widthOf(100)).toBeCloseTo(2, 9);
    expect(widthOf(1)).toBe(widthOf(10)); // The least that still shows.
  });

  it("give the figures of the Corps, both ways and each way", () => {
    for (const s of all) expect(Math.abs(s.up + s.down - s.oil)).toBeLessThan(0.02);
    const card = waterCard(busiest(all)[0]!);
    expect(card).toMatchObject({ title: "Houston Ship Channel", evidence: "observed", period: "Calendar year 2023" });
    expect(editionsOf("waterways"), "the legend names the year too").toContain("2023");
    expect(card.rows.map((r) => r.value)).toEqual(["204 million short tons", "50.3 million short tons", "154 million short tons", "291 million short tons"]);
  });

  it("never pass a line across open water off as a real channel", () => {
    const drawn = all.filter((s) => !s.isReal);
    expect(drawn.length).toBeGreaterThan(20);
    for (const s of drawn) expect(waterCard(s)).toMatchObject({ evidence: "illustrative", note: expect.stringContaining("Ships need not follow it") });
    expect(busiest(all).every((s) => s.isReal)).toBe(true);
  });
});
