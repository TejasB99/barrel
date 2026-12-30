import type { Calculation } from "@/app/store";
import type { Schema } from "@/api/client";
import { addDays } from "@/app/periods";
import type { Band, LineSeries } from "@/charts";
import { sharedScale } from "@/charts/axis";
import type { StormTrack } from "@/map/inputs";
import { day, inSentence } from "@/ui/format";
import type { Frames } from "./time";

/**
 * What the screen shows at one frame. Every function takes the frame and looks no further than that, except where the
 * reader has asked for hindsight.
 */

type DataClass = Schema<"DataClass">;
type Values = readonly (number | null)[];
type Stock = Frames["stocks"][number];

/** A figure at one frame, as a row of the table. */
export interface Figure {
  id: string;
  section: "Weekly" | "Prices" | "Monthly" | "Weather";
  name: string;
  unit: string;
  value: number | null;
  /** Since the week or month before. */
  change: number | null;
  /** Decimals, where the unit does not settle them. */
  digits?: number;
  /** A distance from what is usual, which carries a sign. */
  isGap?: boolean;
  /** The last half year of weeks or the last year of months, up to this frame. */
  path: Values;
  /** The week, month or trading day that the figure describes. */
  period: string | null;
  freq: "W" | "M";
  /** The day on which it came out, where a source or its pattern gives one. */
  published: string | null;
  /** It was out by that day. The exact day is not known. */
  isBy?: boolean;
  /** Why there is no such day. */
  unpublished?: string;
  data_class: DataClass;
  lineage: string | (() => Calculation) | null;
  about?: string;
}

/** Weeks and months of the small line beside a figure, at most. */
const PATH = { W: 26, M: 12 };
const pathTo = (values: Values, i: number, freq: "W" | "M"): Values => values.slice(Math.max(0, i + 1 - PATH[freq]), i + 1);

/** Names as a trader writes them in a column. The tooltip and the chart give the whole name. */
const inShort = (name: string) => name.replace(", New York Harbor", ", NYH").replace(", Gulf Coast", ", USGC").replace("Refinery and blender", "Refinery").replace(/^(Regular gasoline|Diesel) at the pump, US average$/, "$1, US retail");
/** What production plus imports minus the stock change comes to is no measured flow, and its name says so. */
const NAMES: Record<string, string> = { outflow: "Implied net outflow", other_arrivals: "Implied receipts and output" };
const nameOf = (l: Frames["lines"][number]) => NAMES[l.measure] ?? l.label;

const last = (values: Values, i: number): number | null => values[i] ?? null;
const step = (values: Values, i: number): number | null => { const now = last(values, i), before = i > 0 ? last(values, i - 1) : null; return now === null || before === null ? null : now - before; };
const known = (values: Values, i: number) => values.some((v, k) => k <= i && v !== null);
const minus = (a: Values, b: Values): Values => a.map((v, k) => { const w = b[k] ?? null; return v === null || w === null ? null : v - w; });

export const stockOf = (f: Frames, region: string): Stock | undefined => [...f.stocks, ...f.totals].find((s) => s.id === region);
/** The region that EIA reports flows for, and NOAA's weather stands for: a part of the East Coast has stocks only. */
export const wide = (region: string) => (region.length > 2 ? region.slice(0, 2) : region);
/** Stocks that a trader follows beside those of a region, and the region in which they lie. */
const HUBS: Record<string, { name: string; region: string }> = { CUSHING: { name: "Cushing stocks", region: "P2" }, SPR: { name: "Strategic reserve", region: "P3" } };

const ARRIVALS = "Crude that came from other regions and from fields in this one. EIA publishes no weekly figure for them, so BARREL works it out from imports, refinery runs and the stock change.";
const OUTFLOW = "Production plus imports minus the stock change. EIA publishes no weekly demand, exports or shipments for a region, so this is what they come to together. Oil that arrives from other regions lowers it.";
const RELEASE = "The fall of the Strategic Petroleum Reserve in the week. Below zero while it is refilled.";
const WEATHER = "NOAA's degree days for the states of the region, averaged by population.";
const SERVER = "BARREL's server calculates this from the figures below.";
const seriesRef = (key: string | null, date: string) => (key ? `series:${key}@${date}` : null);

/** The published figures inside another one, in its unit and with their sign, so that they add up on screen. */
const partsOf = (parts: readonly Schema<"ReplayPart">[], i: number, unit: string, date: string | null): Calculation["inputs"] => parts.map(({ label, key, weight, values }) => {
  const share = Math.abs(weight), of = share === 1 ? label : `${share > 0.5 ? "2/3" : "1/3"} of ${label}`;
  return { label: weight < 0 ? `Minus ${of}` : `Plus ${of}`, value: last(values, i), unit, ref: date && seriesRef(key, date) };
});

/** Everything that was known about a region at a frame. A line without any figure so far is not there. */
export function figuresAt(f: Frames, region: string, i: number): Figure[] {
  const date = f.dates[i]!, released = f.released[i]!, before = f.dates[i - 1], inWeek = `week to ${day(date)}`, out: Figure[] = [];
  const week = { section: "Weekly" as const, period: date, freq: "W" as const, published: released };

  const stocks = (id: string, name: string, s: Stock): Figure => ({ ...week, id, name, unit: f.unit, value: last(s.values, i), change: last(s.change, i), path: pathTo(s.values, i, "W"), data_class: "REPORTED", lineage: seriesRef(s.key, date) });
  const stock = stockOf(f, region), stockChange = (s: Stock, sign: 1 | -1): Calculation["inputs"] => {
    const now = { label: "Stocks this week", value: last(s.values, i), unit: f.unit, ref: seriesRef(s.key, date) }, then = { label: "Stocks last week", value: i > 0 ? last(s.values, i - 1) : null, unit: f.unit, ref: before ? seriesRef(s.key, before) : null };
    return sign > 0 ? [now, then] : [then, now];
  };
  if (stock && known(stock.values, i)) {
    const ref = seriesRef(stock.key, date), value = last(stock.deviation_pct, i);
    out.push(stocks("stocks", "Stocks", stock), {
      ...week, id: "deviation", name: "vs five-year average", unit: "%", value, change: step(stock.deviation_pct, i), isGap: true, path: pathTo(stock.deviation_pct, i, "W"), data_class: "DERIVED",
      lineage: () => ({
        title: `Stocks against the five-year average, ${inWeek}`, value, unit: "%", change: true, formula: "Stocks \u00f7 five-year average \u2212 1", basis: SERVER,
        inputs: [{ label: "Stocks", value: last(stock.values, i), unit: f.unit, ref }, { label: "Five-year average for the same week", value: last(stock.average, i), unit: f.unit, ref: ref && `${ref}~avg` }],
      }),
    });
  }
  for (const s of f.stocks) {
    const hub = HUBS[s.id];
    if (hub && (region === "US" || region === hub.region) && known(s.values, i)) out.push(stocks(`hub:${s.id}`, hub.name, s));
  }

  const lines = f.lines.filter((l) => l.region === region && known(l.values, i)), line = (id: string) => lines.find((x) => x.measure === id), reserve = stockOf(f, "SPR");
  const others = (...ids: [sign: "Plus" | "Minus", id: string][]): Calculation["inputs"] => ids.flatMap(([sign, id]) => { const x = line(id); return x ? [{ label: `${sign} ${inSentence(x.label)}`, value: last(x.values, i), unit: x.unit, ref: seriesRef(x.key, date) }] : []; });
  for (const l of lines) {
    const value = last(l.values, i), sum = (formula: string, inputs: Calculation["inputs"], more: Partial<Calculation> = {}) => (): Calculation => ({ title: `${nameOf(l)}, ${inWeek}`, value, unit: l.unit, formula, inputs, basis: SERVER, ...more });
    const made = l.parts.length ? sum(l.parts.map((x, n) => `${n ? (x.weight < 0 ? " \u2212 " : " + ") : ""}${n ? inSentence(x.label) : x.label}`).join(""), partsOf(l.parts, i, l.unit, date))
      : l.measure === "stock_change" && stock ? sum("(Stocks this week \u2212 stocks last week) \u00d7 1,000 \u00f7 7 days", stockChange(stock, 1), { change: true })
        : l.measure === "spr_release" && reserve ? sum("(Reserve last week \u2212 reserve this week) \u00d7 1,000 \u00f7 7 days", stockChange(reserve, -1), { note: RELEASE })
          : l.measure === "outflow" ? sum("Production + imports \u2212 stock change", others(["Plus", "production"], ["Plus", "imports"], ["Minus", "stock_change"]), { note: OUTFLOW })
            : l.measure === "other_arrivals" ? sum("Refinery runs + stock change \u2212 imports", others(["Plus", "runs"], ["Plus", "stock_change"], ["Minus", "imports"]), { note: ARRIVALS }) : null;
    out.push({ ...week, id: `line:${l.measure}`, name: nameOf(l), unit: l.unit, value, change: step(l.values, i), path: pathTo(l.values, i, "W"), data_class: l.data_class, lineage: seriesRef(l.key, date) ?? made, about: { outflow: OUTFLOW, other_arrivals: ARRIVALS, spr_release: RELEASE }[l.measure] });
  }
  const runs = f.utilization.find((u) => u.id === region);
  if (runs && known(runs.values, i)) out.push({ ...week, id: "utilization", name: "Refinery utilization", unit: "%", value: last(runs.values, i), change: step(runs.values, i), path: pathTo(runs.values, i, "W"), data_class: "REPORTED", lineage: seriesRef(runs.key, date) });
  const score = f.tightness.find((t) => t.region === region);
  if (score && known(score.values, i)) {
    out.push({ ...week, id: "tightness", name: "Tightness, 0 to 100", unit: "", digits: 0, value: last(score.values, i), change: step(score.values, i), path: pathTo(score.values, i, "W"), data_class: score.data_class, lineage: last(score.values, i) === null ? null : `score:tightness.${f.product}.${region}@${date}`, about: "BARREL's own score. 50 is usual, and high means tight. A click shows its parts." });
  }

  const month = f.month_of_week[i] ?? null;
  if (month !== null) {
    const at = f.months[month]!;
    for (const b of f.balances) {
      if (b.region !== region || !known(b.values, month)) continue;
      out.push({ id: `month:${b.line}`, section: "Monthly", name: inShort(b.label), about: inShort(b.label) === b.label ? undefined : `${b.label}.`, unit: b.unit, value: last(b.values, month), change: step(b.values, month), path: pathTo(b.values, month, "M"), period: at, freq: "M", published: f.month_released[month] ?? null, data_class: b.data_class, lineage: `balance:${b.key}@${at}` });
    }
  }
  for (const p of f.prices) {
    if (!known(p.values, i)) continue;
    // A blind frame names the trading day. With hindsight a price is the average of the week, and a pump price is that of its Monday.
    const tradingDay = p.days[i] ?? null, isRetail = p.kind === "retail", at = tradingDay ?? (isRetail ? addDays(date, -4) : date), value = last(p.values, i), isMean = !p.days.length && !isRetail;
    const title = `${p.name}, ${isMean ? inWeek : day(at)}`, basis = isMean ? "BARREL's server averages the trading days of the week." : SERVER;
    const made = p.formula !== null ? (): Calculation => ({ title, value, unit: p.unit, formula: p.formula!, basis, inputs: partsOf(p.parts, i, p.unit, tradingDay) })
      : isMean ? (): Calculation => ({ title, value, unit: p.unit, formula: `Average of EIA's daily prices from ${day(addDays(date, -4))} to ${day(date)}`, basis, inputs: [] }) : null;
    out.push({
      id: `price:${p.id}`, section: "Prices", name: inShort(p.name), unit: p.unit, value, change: step(p.values, i), path: pathTo(p.values, i, "W"), period: at, freq: "W", published: tradingDay ? released : null, isBy: true, unpublished: !isMean ? undefined : "EIA posts prices day by day, so the average of a week has no day of its own.", data_class: p.data_class,
      lineage: value === null ? null : made ?? seriesRef(p.key, at), about: `${p.name}. ${isMean ? "Average of the trading days in the week." : isRetail && !tradingDay ? "The price on the Monday of the week." : "The last price that EIA had published."}`,
    });
  }
  const sky = f.weather.find((w) => w.region === wide(region)), whole = wide(region) === region ? "" : ", East Coast";
  if (sky) {
    for (const [id, name, values, usual] of [["hdd", "Heating degree days", sky.hdd, sky.hdd_usual], ["cdd", "Cooling degree days", sky.cdd, sky.cdd_usual]] as const) {
      const now = last(values, i), normal = last(usual, i), row = { section: "Weather" as const, unit: "", digits: 0, period: date, freq: "W" as const, published: null, unpublished: "NOAA updates it every day.", data_class: sky.data_class, lineage: null };
      // In a week without any heating or cooling, now and in other years, there is nothing to say.
      if (now === null || (now < 1 && (normal ?? 0) < 1)) continue;
      out.push({ ...row, id: `weather:${id}`, name: name + whole, value: now, change: step(values, i), path: pathTo(values, i, "W"), about: WEATHER });
      if (normal !== null) { const gap = minus(values, usual); out.push({ ...row, id: `weather:${id}_gap`, name: "vs the usual week", isGap: true, value: now - normal, change: step(gap, i), path: pathTo(gap, i, "W"), about: `${name}, less those of a usual week at this time of year. ${WEATHER}` }); }
    }
  }
  const order = ["Weekly", "Prices", "Monthly", "Weather"];
  return out.sort((a, b) => order.indexOf(a.section) - order.indexOf(b.section));
}

/** What a list holds, from reported figures to estimates, for the tags of its panel. */
export const classesOf = (rows: readonly { data_class?: DataClass | null }[]): DataClass[] => (["REPORTED", "DERIVED", "ESTIMATED"] as const).filter((c) => rows.some((r) => r.data_class === c));

/** One line over the whole period, with the frame on screen. */
export interface Drawing {
  id: string;
  title: string;
  /** The region that it is about, where that is not the one on screen. Null for a figure that belongs to no region, or whose title names its places. */
  place?: string | null;
  unit: string;
  data_class: DataClass;
  lines: LineSeries[];
  bands: Band[];
  /** The week or month on screen, and the last one that the reader may know. */
  at: string;
  scale: [number, number];
}

/** A usual range of the same week in earlier years is known up to a year ahead. */
const YEAR_AHEAD = 51;
const upTo = (values: Values, k: number) => values.map((v, j) => (j <= k ? v : null));
const from = (values: Values, k: number) => values.map((v, j) => (j >= k ? v : null));

/**
 * The line behind a row of the table. In blind mode it ends at the frame. With hindsight the later part follows in grey,
 * so nobody takes it for something that was known.
 *
 * With hindsight one scale holds the whole period. In blind mode a scale for the whole period would give away how far the
 * line will go, so it holds what is known and grows only when a figure leaves it.
 */
export function drawingOf(f: Frames, region: string, id: string, i: number, isBlind: boolean): Drawing | null {
  const month = f.month_of_week[i] ?? null, isMonthly = /^(month|route):/.test(id), k = isMonthly ? month ?? -1 : i, dates = isMonthly ? f.months : f.dates, end = dates.length - 1;
  const ahead = isBlind ? Math.min(end, k + YEAR_AHEAD) : end;
  const make = (title: string, unit: string, data_class: DataClass, values: Values, extra: { lines?: LineSeries[]; bands?: Band[]; more?: Values[]; digits?: number; place?: string | null } = {}): Drawing => ({
    id, title, place: extra.place, unit, data_class, at: dates[Math.max(0, k)]!, bands: extra.bands ?? [],
    lines: [
      { id: "value", name: isBlind ? title : `${title}, up to the date on screen`, unit, dates, values: upTo(values, k), colour: "--current", width: 2, data_class, digits: extra.digits },
      ...(isBlind || k >= end ? [] : [{ id: "later", name: "What followed", unit, dates, values: from(values, k), colour: "--ink-3" as const, width: 1.5, digits: extra.digits }]),
      ...(extra.lines ?? []),
    ],
    scale: sharedScale([...(isBlind ? upTo(values, k) : values), ...(extra.more ?? []).flat()], false, 5),
  });
  const usual = (name: string, values: Values): LineSeries => ({ id: "usual", name, unit: "", dates, values: upTo(values, ahead), colour: "--ink-2", dash: true, width: 1.25 });

  const [kind, name] = id.split(/:(.*)/s) as [string, string | undefined], hub = kind === "hub" ? HUBS[name ?? ""] : undefined;
  if (id === "deviation" || id === "stocks" || hub) {
    const s = stockOf(f, hub ? name! : region);
    if (!s) return null;
    if (id === "deviation") return make("Stocks against the five-year average", "%", "DERIVED", s.deviation_pct, { more: [[0]] });
    const low = upTo(s.usual_low, ahead), high = upTo(s.usual_high, ahead);
    return make(hub?.name ?? "Stocks", f.unit, "REPORTED", s.values, { place: hub && null, lines: [{ ...usual("Five-year average", s.average), unit: f.unit }], bands: [{ id: "range", name: "Five-year range", dates: [...dates], low, high }], more: [low, high] });
  }
  // The rate of the whole country stands among the lines.
  if (id === "utilization") { const u = f.utilization.find((x) => x.id === region) ?? f.lines.find((x) => x.region === region && x.measure === id); return u ? make("Refinery utilization", "%", "REPORTED", u.values) : null; }
  if (id === "tightness") { const t = f.tightness.find((x) => x.region === region); return t ? { ...make("Tightness score", "", t.data_class, t.values, { digits: 0 }), scale: [0, 100] } : null; }
  if (kind === "line") { const l = f.lines.find((x) => x.region === region && x.measure === name); return l ? make(nameOf(l), l.unit, l.data_class, l.values) : null; }
  if (kind === "price") { const p = f.prices.find((x) => x.id === name); return p ? make(p.name, p.unit, p.data_class, p.values, { place: null }) : null; }
  if (kind === "month") { const b = f.balances.find((x) => x.region === region && x.line === name); return b && k >= 0 ? make(b.label, b.unit, b.data_class, b.values) : null; }
  if (kind === "route") { const m = f.movements.find((x) => x.id === name && touches(x, wide(region))); return m && k >= 0 && known(m.values, k) ? make(wholeOf(m), f.flow_unit, m.data_class, m.values, { more: [[0]], place: null }) : null; }
  if (kind === "weather") {
    const w = f.weather.find((x) => x.region === wide(region)), isHeat = !!name?.startsWith("hdd"), isGap = !!name?.endsWith("_gap");
    if (!w || !/^[hc]dd(_gap)?$/.test(name ?? "")) return null;
    const own = isHeat ? w.hdd : w.cdd, usualWeek = isHeat ? w.hdd_usual : w.cdd_usual, title = isHeat ? "Heating degree days" : "Cooling degree days", place = wide(region);
    if (isGap) return make(`${title} against the usual week`, "", w.data_class, minus(own, usualWeek), { more: [[0]], digits: 0, place });
    const normal = upTo(usualWeek, ahead);
    return make(title, "", w.data_class, own, { lines: [{ ...usual("Usual week", normal), digits: 0 }], more: [normal, [0]], digits: 0, place });
  }
  return null;
}

// Events, storms and news

type Event = Frames["events"][number];
export interface News { frame: number; date: string; public: string | null; text: string; source: string | null; url: string | null; event: string; id: string }

/** Plain titles that name no storm and no place. */
const NAMELESS = /^(Policy|Market|Geopolitical|Pipeline|Shipping) event$/;

/**
 * What had become public by a frame, the newest first. That an event became known is news too, even without a fact. With
 * hindsight a fact stands in the week that it is about, so its own date sets the order.
 */
export function newsUntil(events: readonly Event[], i: number, isBlind: boolean): News[] {
  const all = events.flatMap((e): News[] => {
    const own = { event: e.title, id: e.id }, told = e.updates.filter((u) => u.frame <= i).map((u): News => ({ frame: u.frame, date: u.date, public: u.public, text: u.text, source: u.source, url: u.url, ...own }));
    const date = isBlind ? e.first_public ?? e.start : e.start ?? e.first_public, isSilent = e.from_frame <= i && !e.updates.some((u) => u.frame === e.from_frame);
    return isSilent && date ? [...told, { frame: e.from_frame, date, public: isBlind ? date : null, text: !isBlind ? "It begins." : NAMELESS.test(e.title) ? "First public report. Its name would give the end away, so it stays hidden." : "First public report.", source: null, url: null, ...own }] : told;
  });
  return all.sort((a, b) => b.frame - a.frame || whenOf(b, isBlind).localeCompare(whenOf(a, isBlind)));
}
/** The date under which a piece of news stands: the day it came out, or with hindsight the day it is about. */
export const whenOf = (n: News, isBlind: boolean) => (isBlind ? n.public ?? n.date : n.date);

export interface Mark { event: Event; from: number; /** With hindsight only. */ to: number | null; /** Row of the name. Null when there is no room for it: the mark then stands on the axis. */ lane: number | null; /** Pixels for the name. */ room: number }

/**
 * Places for the events on the time line: names for the main market events first, then for the others where there is
 * room. An event without a name still has its mark on the axis. Events from before the first frame are news of an
 * earlier time, so they are in the list and not on the line.
 */
export function marksOf(events: readonly Event[], i: number, isBlind: boolean, x: (frame: number) => number, right: number, lanes: number, widthOf: (text: string) => number): Mark[] {
  const shown = events.filter((e) => e.from_frame > 0 && (!isBlind || e.from_frame <= i)), taken: [number, number][][] = Array.from({ length: lanes }, () => []);
  const order = [...shown].sort((a, b) => Number(b.kind === "market") - Number(a.kind === "market") || a.from_frame - b.from_frame);
  return order.map((event): Mark => {
    const from = event.from_frame, to = isBlind ? null : event.to_frame, left = x(from), name = Math.min(widthOf(event.title) + 14, 260), end = Math.max(left + name, to === null ? 0 : x(to));
    const free = (lane: number, width: number) => taken[lane]!.every(([a, b]) => left + width < a - 6 || left > b + 6);
    const lane = taken.findIndex((_, n) => left + name <= right && free(n, end - left));
    if (lane < 0) return { event, from, to: null, lane: null, room: 0 };
    taken[lane]!.push([left, end]);
    return { event, from, to, lane, room: name };
  });
}

/** A storm still counts as active when its last report is this fresh. */
const FRESH_MS = 13 * 3_600_000;

/** Storm tracks up to each frame, and never a point more. The list stays the same object while nothing changes, so the map does not draw it again. */
export function stormsOf(f: Pick<Frames, "storms" | "clocks" | "storm_source">): (i: number) => StormTrack[] {
  const NONE: StormTrack[] = [], made = new Map<string, StormTrack[]>();
  return (i) => {
    const moment = Date.parse(f.clocks[i] ?? ""), shown = f.storms.flatMap((s) => { const n = s.points_shown[i - s.from_frame] ?? 0; return i >= s.from_frame && n > 0 ? [{ s, n }] : []; });
    if (!shown.length) return NONE;
    const key = shown.map(({ s, n }) => `${s.id}:${n}`).join();
    const old = made.get(key);
    if (old) return old;
    const tracks = shown.flatMap(({ s, n }): StormTrack[] => {
      const points = s.points.slice(0, n).flatMap(([lon, lat, wind, time]): StormTrack["points"] => (wind === null ? [] : [[lon, lat, wind, time]])), end = points.at(-1);
      return end ? [{ id: s.id, name: s.name, active: moment - Date.parse(end[3]) <= FRESH_MS, points, source: f.storm_source ?? "National Hurricane Center" }] : [];
    });
    made.set(key, tracks);
    return tracks;
  };
}

// Movements and alerts

/** One route, seen from the region on screen: what came in first, then what went out. */
export interface Route { id: string; way: Way; name: string; value: number | null; change: number | null; path: Values; data_class: DataClass }
const WAYS = ["Between regions", "Received from", "Imported from", "Shipped to", "Exported to"] as const;
type Way = (typeof WAYS)[number];
type Movement = Frames["movements"][number];

const touches = (m: Movement, area: string) => area === "US" || m.origin === area || m.destination === area;
const endOf = (name: string) => (name === "Other" ? "Other countries" : name);
const wholeOf = (m: Movement) => `${endOf(m.origin_name)} to ${m.destination_name === "Other" ? "other countries" : m.destination_name}`;
function wayOf(m: Movement, area: string): Pick<Route, "way" | "name"> {
  if (m.kind === "import") return { way: "Imported from", name: area === "US" ? wholeOf(m) : endOf(m.origin_name) };
  if (m.kind === "export") return { way: "Exported to", name: area === "US" ? wholeOf(m) : endOf(m.destination_name) };
  return area === "US" ? { way: "Between regions", name: wholeOf(m) } : m.destination === area ? { way: "Received from", name: m.origin_name } : { way: "Shipped to", name: m.destination_name };
}

/** Movements of the newest public month that touch a region. Within each direction the largest stands first. */
export function routesAt(f: Frames, region: string, i: number): { month: string; published: string | null; routes: Route[] } | null {
  const m = f.month_of_week[i] ?? null, area = wide(region);
  if (m === null) return null;
  const routes = f.movements.filter((x) => touches(x, area) && last(x.values, m)).map((x): Route => ({ id: `route:${x.id}`, ...wayOf(x, area), value: last(x.values, m), change: step(x.values, m), path: pathTo(x.values, m, "M"), data_class: x.data_class }));
  return { month: f.months[m]!, published: f.month_released[m] ?? null, routes: routes.sort((a, b) => WAYS.indexOf(a.way) - WAYS.indexOf(b.way) || (b.value ?? -1) - (a.value ?? -1)) };
}

/** The figure of the week that a reader can have an expectation about, by the name that the log gives it. */
export function readingOf(f: Frames, region: string, measure: string, i: number): number | null {
  const [, price] = /^price:(.+)$/.exec(measure) ?? [], line = price ? f.prices.find((p) => p.id === price) : watched(f, region, measure);
  return line ? last(line.values, i) : null;
}

export interface Alert {
  /** Where it stands: a region, or a hub inside one. */
  region: string;
  /** The region to show for it. A hub has no screen of its own. */
  home: string;
  /** Its line on the chart. */
  line: string;
  name: string;
  unit: string;
  value: number | null;
  /** The middle of the same weeks, and of those beside them, in the five years before. */
  usual: number | null;
  direction: "high" | "low";
  text: string;
  /** The weekly line that it rests on, up to this frame. */
  path: Values;
  lineage: Figure["lineage"];
  /** Reports in a row with this alert, the one on screen included. */
  weeks: number;
  /** It stood already when the replay starts, so it may be older. */
  isOlder: boolean;
  /** The figure is back near normal. One more such report ends the alert. */
  isFading: boolean;
}

/** The weekly line behind a watched figure: stocks for a change in stocks, and a rate of refineries from either of its two places. */
const watched = (f: Frames, region: string, measure: string) => (measure === "stocks" || measure === "change_4w" ? stockOf(f, region) : f.lines.find((x) => x.region === region && x.measure === measure) ?? (measure === "utilization" ? f.utilization.find((x) => x.id === region) : undefined));

/** Where the reading of an alert comes from. Null before the replay has the weeks that it rests on. */
function originOf(f: Frames, { region, measure, label, unit }: Frames["alerts"][number], name: string, value: number | null, i: number): Figure["lineage"] {
  const l = watched(f, region, measure);
  const weeks = (values: Values, key: string | null, from: string, back: number[]): Calculation["inputs"] => back.map((n) => ({ label: `Week to ${day(f.dates[i - n]!)}`, value: last(values, i - n), unit: from, ref: seriesRef(key, f.dates[i - n]!) }));
  const title = `${name}, week to ${day(f.dates[i]!)}`;
  if (measure === "change_4w") return l && i >= 4 ? () => ({ title, value, unit, change: true, formula: "Stocks now \u2212 stocks four weeks before", basis: SERVER, inputs: weeks(l.values, l.key, f.unit, [0, 4]) }) : null;
  if (label.endsWith("four-week average")) return l && i >= 3 ? () => ({ title, value, unit, formula: "Average of the four weeks", basis: SERVER, inputs: weeks(l.values, l.key, unit, [0, 1, 2, 3]) }) : null;
  return seriesRef(l?.key ?? null, f.dates[i]!);
}

/** Alerts that stood at a frame, from the whole country to the West Coast. The order stays when the reader chooses another region. */
export function alertsAt(f: Frames, i: number): Alert[] {
  const { values, usual, fading } = f.alert_figures;
  return (f.alerts_at[i] ?? []).map((n, k): Alert & { measure: string } => {
    const a = f.alerts[n]!, { region, measure, text, direction, unit } = a, hub = HUBS[region], isStocks = measure === "stocks" || measure === "change_4w", value = values[i]?.[k] ?? null;
    const name = a.label.replace("Inventories", "Stocks").replace("Outflow", NAMES.outflow!);
    let from = i;
    while (from > 0 && f.alerts_at[from - 1]!.includes(n)) from--;
    return {
      region, measure, text, direction, unit, name, value, path: pathTo(watched(f, region, measure)?.values ?? [], i, "W"), usual: usual[i]?.[k] ?? null, lineage: value === null ? null : originOf(f, a, name, value, i), home: hub?.region ?? region,
      line: isStocks ? (hub ? `hub:${region}` : "stocks") : measure === "utilization" ? measure : `line:${measure}`, weeks: i - from + 1, isOlder: from === 0, isFading: fading[i]?.[k] ?? false,
    };
  }).sort((a, b) => Number(b.region === "US") - Number(a.region === "US") || a.home.localeCompare(b.home) || a.region.localeCompare(b.region) || a.measure.localeCompare(b.measure));
}
