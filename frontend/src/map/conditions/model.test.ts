import { describe, expect, it } from "vitest";
import { PRIORITY } from "../engine/labels";
import { alertCard, alertCount, alertName, alertSigns, cut, eventCard, eventSigns, isPlaced, weatherSigns, wordsOf, type EventsOf, type MapEvent, type OpenAlert, type WeatherOf } from "./model";

const event = (more: Partial<MapEvent>): MapEvent => ({
  id: "harvey-2017", title: "Hurricane Harvey", kind: "market", category: "hurricane", category_name: "Hurricane", start: "2017-08-25", end: "2017-09-10", state: "on", when: "From 25 August 2017", region: "P3", regions: ["P3", "P1"],
  products: ["GASOLINE"], product_names: ["Gasoline"], place: "Rockport, Texas", lon: -97.05, lat: 28.02, basis: "storm", place_note: null, refinery_id: null, fact: { text: "Refineries near Corpus Christi shut.", date: "2017-08-25", source: "U.S. Department of Energy", url: "https://www.energy.gov/" }, note: null, ...more,
});
const answer = (...events: MapEvent[]): EventsOf => ({ start: "2017-08-19", end: "2017-08-25", events, note: "" });

describe("events on the map", () => {
  it("name their date and their source on the card", () => {
    const card = eventCard(event({}));
    expect(card.rows).toContainEqual({ name: "When", value: "From 25 August 2017" });
    expect(card.rows).toContainEqual({ name: "Also felt in", value: "East Coast" });
    expect(card.source).toBe("U.S. Department of Energy");
    expect(card.period).toBe("25 Aug 2017");
    expect(card.link?.url).toBe("https://www.energy.gov/");
  });

  it("stand at their own place, or below the figure of their region, and nowhere if they concern the whole country", () => {
    const [placed, regional, ...none] = eventSigns(answer(event({}), event({ id: "waiver", category: "policy", lon: null, lat: null, region: "P1" }), event({ id: "reserve", category: "policy", lon: null, lat: null, region: "US" })));
    expect(placed).toMatchObject({ shape: "storm", at: [expect.any(Number), expect.any(Number)] });
    expect(regional).toMatchObject({ shape: "diamond", at: { region: "P1", side: "below" } });
    expect(none).toEqual([]);
    expect(placed!.label!.priority).toBeGreaterThan(PRIORITY.value);
    expect(regional!.label!.priority, "the figure of a region stays").toBeLessThan(PRIORITY.region);
    expect(regional!.label!.priority, "names of plants step aside").toBeGreaterThan(PRIORITY.asset + 99);
    expect(isPlaced(event({ lon: null, lat: null, region: "US" }))).toBe(false);
  });

  it("do not cover each other when two happen in one place", () => {
    const signs = eventSigns(answer(event({}), event({ id: "other", category: "outage" })));
    expect(signs.map((x) => x.seat)).toEqual([[0, 2], [1, 2]]);
  });

  it("split the name of a plant from what happened there, and keep words on the map short", () => {
    expect(wordsOf({ kind: "refinery", title: "Citgo Corpus Christi, Texas: power loss shuts equipment", when: "From 28 December 2026" })).toEqual({ text: "Citgo Corpus Christi, Texas", detail: "Power loss shuts equipment" });
    expect(wordsOf({ kind: "market", title: "Hurricane Harvey", when: "From 25 August 2017" })).toEqual({ text: "Hurricane Harvey", detail: "From 25 August 2017" });
    expect(cut("Strategic Petroleum Reserve release of 172 million barrels").length).toBeLessThanOrEqual(35);
  });
});

const alert = (more: Partial<OpenAlert>): OpenAlert => ({
  id: "seasonal:DISTILLATE.P2.production:2026-10-23", kind: "seasonal", product: "DISTILLATE", region: "P2", measure: "production", measure_label: "Production", direction: "high", headline: "Midwest distillate production averaged 1,362 kb/d over four weeks.",
  start: "2026-10-23", at: "2026-12-18", weeks: 9, active: true, value: { value: 1362, unit: "kb/d", data_class: "DERIVED", ref: null }, normal: 1200, compared_with: "same weeks of 2021 to 2025", score: 97, ...more,
}) as OpenAlert;

describe("alerts on the map", () => {
  it("mark only the product on screen, above the figure of the region", () => {
    const signs = alertSigns([alert({}), alert({ id: "b", product: "CRUDE", region: "P5" }), alert({ id: "c", region: "US" })], "DISTILLATE");
    expect(signs.map((x) => x.id)).toEqual(["seasonal:DISTILLATE.P2.production:2026-10-23"]);
    expect(signs[0]).toMatchObject({ at: { region: "P2", side: "above" }, isDown: false });
  });

  it("point down for a figure that is too low, and say so in words", () => {
    expect(alertSigns([alert({ direction: "low" })], "DISTILLATE")[0]!.isDown).toBe(true);
    expect(alertName(alert({ direction: "low" }))).toBe("Production unusually low");
  });

  it("say when a figure is back in its usual range, and do not count it as unusual", () => {
    const fading = alert({ id: "f", fading: true });
    expect(alertName(fading)).toBe("Production unusually high, fading");
    expect(alertSigns([fading], "DISTILLATE")[0]!.fill).not.toBe(alertSigns([alert({})], "DISTILLATE")[0]!.fill);
    expect([[], [alert({})], [fading], [alert({}), alert({}), fading]].map((x) => alertCount(x, "distillate"))).toEqual([
      "No unusual figures for distillate", "1 unusual figure for distillate", "No unusual figures for distillate, 1 alert fading", "2 unusual figures for distillate, 1 alert fading"]);
  });

  it("give the figure, what is normal, and the week", () => {
    const card = alertCard(alert({}));
    expect(card.rows.map((r) => r.name)).toEqual(["Figure", "Normal", "Difference", "On since"]);
    expect(card.rows[2]!.value).toBe("+162 kb/d");
    expect(card.period).toBe("Week to 18 Dec 2026");
  });

  it("explain a combination without a figure of its own", () => {
    expect(alertCard(alert({ kind: "combination", score: null })).rows.map((r) => r.name)).toEqual(["On since"]);
  });
});

describe("weather on the map", () => {
  it("draws a warning larger than a watch, and counts the alerts", () => {
    const mark = { id: "CA.winter", state: "CA", state_name: "California", region: "P5", hazard: "winter", level: "warning", severity: "Severe", name: "Winter storm warning", count: 12, kinds: [{ name: "Winter Storm Warning", count: 12 }], area: "Sierra Nevada", starts_at: null, ends_at: null, issued_at: null, office: "NWS Sacramento CA", url: null, lon: -120, lat: 39, is_outlined: false };
    const weather = { source: "National Weather Service", source_url: "https://alerts.weather.gov/", available: true, stale: false, retrieved_at: null, reason: null, note: "", total: 13, marks: [mark, { ...mark, id: "NV.winter", level: "watch", count: 1 }], at_sea: [] } as unknown as WeatherOf;
    const [warning, watch] = weatherSigns(weather);
    expect(warning!.size).toBeGreaterThan(watch!.size);
    expect(warning!.extent).toBe("12 alerts");
    expect(watch!.extent).toBe("1 alert");
  });
});
