import { atStart, day, delta, moment, num, ordinal, withUnit } from "../../ui/format";
import type { Schema } from "../../api/client";
import { project, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import type { SymbolShape } from "../engine/symbols";
import type { Card } from "../engine/types";
import { REGIONS, isRegion, paddOf, type RegionCode } from "../flat/regions";
import { evidenceOf } from "../inputs";

/**
 * What is out of the ordinary, as signs on the map: documented events, weather alerts, and figures that are unusual for the
 * time of year. The server chooses them and gives each a date and a source. This file gives each its sign and its words.
 */
export type EventsOf = Schema<"MapEvents">;
export type MapEvent = EventsOf["events"][number];
export type WeatherOf = Schema<"MapWeather">;
export type OpenAlert = Schema<"AlertsResponse">["alerts"][number];

export interface Sign {
  id: string;
  /** A place of its own, or the region beside whose figure it stands: above it or below it. */
  at: XY | { region: RegionCode; side: "above" | "below" };
  shape: SymbolShape;
  /** Pixels across. */
  size: number;
  fill: string;
  /** True for a triangle that points down. */
  isDown?: boolean;
  /** Place in the row of signs at one spot, and the length of that row. */
  seat: readonly [index: number, count: number];
  label?: { text: string; detail?: string; priority: number };
  card: Card;
  /** For the list of things in view: its name, a few words on its time or number, and its rank there. */
  name: string;
  extent: string;
  weight: number;
}

/** Almost white: the colour of what belongs to the present, as for an active storm. Nothing else on the map comes near it. */
export const EVENT_INK = "#f7f2e6";
/** Below and above normal, as everywhere in BARREL. */
export const LOW_INK = "#d4605a", HIGH_INK = "#3fa9b8";
/** The same for an alert that is still on although its figure is back in the usual range. */
export const LOW_FADING = "#87625f", HIGH_FADING = "#4f737a";
/** Weather is information from outside the market, so its sign is cool and quiet. */
export const WEATHER_INK = "#a9c1d2";

/** Where a national event would stand on a map of regions: nowhere. It is told in words only. */
export const isPlaced = (e: MapEvent) => (e.lon !== null && e.lat !== null) || (e.region !== null && isRegion(e.region));
/** Words on the map stay this short. The card has the full title. */
const LONG = 34;
export const cut = (text: string) => (text.length <= LONG ? text : `${text.slice(0, text.lastIndexOf(" ", LONG - 1)).replace(/[,;:]$/, "")}…`);

const regionName = (code: string) => (code === "US" ? "United States" : isRegion(code) ? `${REGIONS[code].name} (${paddOf(code)})` : code);

/** Give signs at one spot their seats, so that none covers another. */
function seated(signs: Omit<Sign, "seat">[]): Sign[] {
  const spotOf = ({ at }: Omit<Sign, "seat">) => (Array.isArray(at) ? at.map((v) => Math.round(v / 12)).join() : `${at.region} ${at.side}`), rows = new Map<string, number>(), taken = new Map<string, number>();
  for (const sign of signs) rows.set(spotOf(sign), (rows.get(spotOf(sign)) ?? 0) + 1);
  return signs.map((sign) => {
    const spot = spotOf(sign), index = taken.get(spot) ?? 0;
    taken.set(spot, index + 1);
    return { ...sign, seat: [index, rows.get(spot)!] };
  });
}

// Events

/** "Citgo Corpus Christi, Texas: power loss shuts equipment" has the place before the colon and what happened after it. */
export function wordsOf({ title, kind, when }: Pick<MapEvent, "title" | "kind" | "when">): { text: string; detail: string } {
  const [place, what] = kind === "refinery" ? title.split(": ") : [title];
  return what ? { text: cut(place!), detail: cut(atStart(what)) } : { text: cut(title), detail: when };
}

export function eventCard(e: MapEvent): Card {
  const rows: Card["rows"] = [{ name: "When", value: e.when }], [first, ...others] = e.regions;
  if (first && first !== "US") rows.push({ name: "Where", value: regionName(first) });
  if (others.length) rows.push({ name: "Also felt in", value: others.map((r) => (r === "US" ? "the whole country" : isRegion(r) ? REGIONS[r].name : r)).join(", ") });
  if (e.product_names.length) rows.push({ name: "Products", value: e.product_names.join(", ") });
  if (e.fact) rows.push({ name: `Latest report, ${day(e.fact.date)}`, value: e.fact.text });
  return {
    title: e.title, subtitle: [e.category_name, e.place].filter(Boolean).join(", "), evidence: "observed", rows, note: e.note ?? e.place_note ?? undefined,
    period: e.fact ? day(e.fact.date) : undefined, source: e.fact?.source, link: e.fact ? { name: "Read the source", url: e.fact.url } : undefined,
  };
}

export function eventSigns({ events }: EventsOf): Sign[] {
  return seated(events.filter(isPlaced).map((e, i) => {
    const { text, detail } = wordsOf(e), isStorm = e.category === "hurricane", hasPlace = e.lon !== null && e.lat !== null;
    return {
      id: e.id, at: hasPlace ? project(e.lon!, e.lat!) : { region: e.region as RegionCode, side: "below" as const }, shape: isStorm ? "storm" as const : "diamond" as const, size: isStorm ? 25 : 13,
      fill: EVENT_INK, label: { text, detail: e.state === "ahead" && !/^(Expected|Warnings)/.test(detail) ? "Expected" : detail,
        // The name of an event at one place comes first. One about a whole region never takes the room of a region's figure.
        priority: (hasPlace ? PRIORITY.value + 60 : PRIORITY.region - 20) - i }, card: eventCard(e),
      name: e.title, extent: e.when, weight: 1000 - i,
    };
  }));
}

// Weather

const times = (n: number, word: string) => `${num(n, "", 0)} ${word}${n === 1 ? "" : "s"}`;
/** Times of alerts, on the reader's own clock. */
const until = (iso: string | null) => (iso ? moment(iso) : null);

export function weatherCard(w: WeatherOf["marks"][number], { source, note, retrieved_at }: WeatherOf): Card {
  const rows: Card["rows"] = w.kinds.map((k) => ({ name: k.name, value: times(k.count, "alert") }));
  if (w.starts_at) rows.push({ name: "First one starts", value: until(w.starts_at)! });
  if (w.ends_at) rows.push({ name: "Last one ends", value: until(w.ends_at)! });
  return {
    title: w.name, subtitle: w.state_name, evidence: "observed", rows, note: `${w.is_outlined ? "The sign stands in the middle of the areas." : "These alerts name zones and no outline, so the sign stands in the middle of the state."} ${note}`,
    period: retrieved_at ? moment(retrieved_at) : undefined, source: `${source}, ${w.office.replace(/^NWS /, "")}`,
  };
}

export function weatherSigns(weather: WeatherOf): Sign[] {
  return seated(weather.marks.map((w, i) => ({
    id: w.id, at: project(w.lon, w.lat), shape: "disc" as const, size: w.level === "warning" ? 11 : 8, fill: WEATHER_INK, label: { text: w.name, detail: `${w.state_name}, ${times(w.count, "alert")}`, priority: PRIORITY.city - i },
    card: weatherCard(w, weather), name: `${w.name}, ${w.state_name}`, extent: times(w.count, "alert"), weight: 100 - i,
  })));
}

// Figures that are unusual for the time of year

const weeks = (n: number) => (n === 1 ? "first week" : `${n} weeks`);
/** "Inventories unusually low", or "Production unusually high, fading" once the figure is back in its usual range. */
export const alertName = (a: Pick<OpenAlert, "measure_label" | "direction" | "fading">) => `${a.measure_label} ${a.direction === "low" ? "unusually low" : a.direction === "high" ? "unusually high" : "unusual"}${a.fading ? ", fading" : ""}`;
/** What the foot of a small map says: how many figures are unusual now, and how many were until lately. */
export function alertCount(alerts: readonly Pick<OpenAlert, "fading">[], name: string): string {
  const fading = alerts.filter((a) => a.fading).length, now = alerts.length - fading, first = now ? `${times(now, "unusual figure")} for ${name}` : `No unusual figures for ${name}`;
  return fading ? `${first}, ${times(fading, "alert")} fading` : first;
}

export function alertCard(a: OpenAlert): Card {
  const { value, unit, data_class, ref } = a.value, rows: Card["rows"] = [];
  if (a.kind === "combination") {
    if (a.score !== null) rows.push({ name: "Unusual together", value: `${ordinal(Math.round(a.score))} percentile of earlier weeks` });
  } else {
    rows.push({ name: "Figure", value: withUnit(value, unit) });
    if (a.normal !== null) rows.push({ name: "Normal", value: withUnit(a.normal, unit), detail: a.compared_with ?? undefined });
    if (a.normal !== null && value !== null) rows.push({ name: "Difference", value: `${delta(value - a.normal, unit)} ${unit}` });
  }
  rows.push({ name: "On since", value: `week to ${day(a.start)}` });
  return {
    title: alertName(a), subtitle: regionName(a.region), evidence: a.kind === "combination" ? "estimated" : evidenceOf(data_class), rows, note: a.headline, period: `Week to ${day(a.at)}`,
    source: "EIA. BARREL raises the alert by a fixed rule", ref: ref ?? undefined, action: "Open this alert",
  };
}

/** Signs for one product. National alerts have no region to stand at, so the list has them and the map does not. */
export function alertSigns(alerts: readonly OpenAlert[], product: string): Sign[] {
  return seated(alerts.filter((a) => a.product === product && isRegion(a.region)).map((a, i) => ({
    id: a.id, at: { region: a.region as RegionCode, side: "above" as const }, shape: "triangle" as const, size: 13, fill: a.direction === "low" ? (a.fading ? LOW_FADING : LOW_INK) : a.fading ? HIGH_FADING : HIGH_INK, isDown: a.direction === "low",
    card: alertCard(a), name: `${alertName(a)}, ${REGIONS[a.region as RegionCode].name}`, extent: weeks(a.weeks), weight: 500 - i,
  })));
}
