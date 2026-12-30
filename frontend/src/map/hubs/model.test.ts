import { describe, expect, it } from "vitest";
import { project } from "../engine/geo";
import file from "./hubs.fixture.json";
import { hubCard, hubSigns, ownPrice, placeName, type HubsOf } from "./model";

const distillate = file.DISTILLATE as unknown as HubsOf, crude = file.CRUDE as unknown as HubsOf;
const hub = (id: string) => [...distillate.hubs, ...crude.hubs].find((h) => h.id === id)!, plain = (text: string | undefined) => text?.replace(/\u00a0/g, " ");

describe("market hubs on the map", () => {
  it("write the price of the place and its gap to the Gulf Coast, as the price board has them", () => {
    const { prices } = hub("new_york_harbor"), { price, gap } = prices[0]!, sign = hubSigns(distillate).find((s) => s.id === "new_york_harbor")!;
    expect([price.unit, gap!.difference.unit]).toEqual(["$/gal", "c/gal"]);
    expect(sign.label!.text).toBe("New York Harbor");
    expect(plain(sign.label!.detail)).toBe(`ULSD ${price.value!.toFixed(4)} $/gal\n+${gap!.difference.value!.toFixed(2)} ¢ vs Gulf Coast`);
    expect(plain(hubSigns(crude)[0]!.label!.detail)).toMatch(/^WTI crude \d+\.\d\d \$\/bbl\n[+\u2212]\d+\.\d\d \$ vs Brent$/);
  });

  it("stand at the place itself, and those with a price of their own are larger", () => {
    const signs = new Map([...hubSigns(distillate), ...hubSigns(crude)].map((s) => [s.id, s]));
    expect(signs.get("cushing")!.at).toEqual(project(-96.7618, 35.9797));
    expect(["us_gulf_coast", "new_york_harbor", "los_angeles", "cushing"].map((id) => signs.get(id)!.size)).toEqual([11, 11, 11, 11]);
    expect(["houston", "san_francisco", "chicago", "group_3", "midland"].map((id) => [signs.get(id)!.size, signs.get(id)!.label!.detail, signs.get(id)!.extent])).toEqual(Array(5).fill([7, undefined, "no public price"]));
  });

  it("never lend a place the price of another without saying so", () => {
    const rows = (id: string) => hubCard(hub(id), distillate).rows;
    expect(ownPrice(hub("houston"))).toBeUndefined();
    expect(rows("houston")[0]).toMatchObject({ name: "ULSD, Gulf Coast", detail: expect.stringMatching(/^The price of a wider area/) });
    expect(rows("san_francisco")[0]!.detail).toMatch(/^The price of another market/);
    expect(rows("chicago")).toEqual([{ name: "Spot price", value: "no public price", detail: expect.stringContaining("Argus") }]);
  });

  it("say in the public edition that a price is left out, not that there is none", () => {
    const see = { text: "Spot prices at EIA", url: "https://www.eia.gov/dnav/pet/pet_pri_spt_s1_d.htm" }, missing = { text: "This public edition has no spot prices.", see, instead: "" };
    const cut = (id: string) => ({ ...hub(id), prices: [], left_out: hub(id).prices.length > 0 }), open: HubsOf = { ...distillate, missing, hubs: ["new_york_harbor", "chicago"].map(cut) };
    expect(hubCard(open.hubs[0]!, open)).toMatchObject({ rows: [{ name: "Spot price", value: "not in this edition", detail: missing.text }], link: { name: see.text, url: see.url } });
    expect(hubCard(open.hubs[1]!, open).rows).toMatchObject([{ value: "no public price", detail: expect.stringContaining("Argus") }]);
    expect(hubSigns(open).map(({ extent }) => extent)).toEqual(["price not in this edition", "no public price"]);
  });

  it("give the day, the source and the lineage of the price", () => {
    const card = hubCard(hub("new_york_harbor"), distillate);
    expect(card).toMatchObject({ evidence: "observed", period: "22 Dec 2026", source: distillate.source, ref: hub("new_york_harbor").prices[0]!.price.ref });
    expect(card.rows.map((r) => r.name)).toEqual(["ULSD", "NYH ULSD \u2212 USGC ULSD", "No. 2 heating oil"]);
    expect(hubCard(hub("group_3"), distillate)).toMatchObject({ ref: undefined, period: undefined, link: { url: expect.stringMatching(/^https:/) } });
  });

  it("are named as the market names them", () => expect(["Houston, TX", "Group 3 (Midcontinent)", "New York Harbor", "Port Everglades (Fort Lauderdale), FL"].map(placeName)).toEqual(["Houston", "Group 3", "New York Harbor", "Port Everglades"]));
});
