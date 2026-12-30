import { useQueries, useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";
import { mapFile } from "@/api/files";
import { get, type ApiError, type Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { FIRST, addDays, periodAt } from "@/app/periods";
import { useSharedScenario } from "@/app/scenario";
import { useApp } from "@/app/store";
import { inSentence } from "@/ui/format";
import type { LayerId } from "./engine/layers";
import { useClock } from "./hud/clock";
import type { Inputs, RegionMeasure, ScenarioImpact, StormTrack } from "./inputs";
import { PLAYS_ALONE, isMeasure, missingWhy, nameOf, playMeasure, readMeasure, seriesOf, type History, type MeasureId, type More, type ShownMeasure } from "./measures";

type Playback = Schema<"Playback">;
type Regions = Schema<"RegionsResponse">;

// Scenario

/** The parts of a scenario result that the map draws. */
export type ScenarioResult = Pick<Schema<"ScenarioResult">, "scenario" | "production" | "overlay">;

/**
 * What a scenario changes on the map, for one product. All of it is model output, and the map says so.
 *
 * The result names regions, not single pipelines or ports, so `limits` stays empty: the map must not point at a site
 * that the scenario never mentioned. `alone` leaves out the movements that stay as they are, unless none of this product changes.
 */
export function impactOf({ scenario, production, overlay }: ScenarioResult, product: string, plants?: Schema<"Plants"> | null, alone = false): ScenarioImpact {
  const outages: Record<string, number> = {}, lose = (id: string, share: number) => { outages[id] = Math.min(1, Math.max(outages[id] ?? 0, share)); };
  for (const shock of scenario.shocks ?? []) {
    if (shock.enabled === false) continue;
    if (shock.type === "refinery_outage" && shock.refinery_id) lose(shock.refinery_id, (shock.share_pct ?? 100) / 100);
    if (shock.type === "hurricane") shock.refinery_ids?.forEach((id) => lose(id, 1));
    if (shock.type === "unit_outage" && shock.refinery_id) {
      // One unit stops and the plant keeps running. What counts is the crude that is not run, against reported capacity.
      const plant = plants?.refineries.find((r) => r.id === shock.refinery_id), lost = production.find((p) => p.shock === shock.id)?.crude_rate;
      if (plant && lost !== undefined) lose(plant.id, Math.max(0, lost * 1000) / plant.capacity_bcd);
    }
  }
  const cells = overlay.cells.filter((c) => c.product === product);
  return {
    name: overlay.name, day: overlay.end, alone: alone && cells.length > 0, outages, limits: [],
    // The movements are averages over the whole shock, also where a screen shows the stocks of another day.
    during: [overlay.start, addDays(overlay.start, overlay.days - 1)],
    stocks: Object.fromEntries(cells.map((c) => [c.region, { base: c.end_level - c.end_change, scenario: c.end_level }])),
    movements: Object.fromEntries(overlay.corridors.filter((c) => c.product === product).map((c) => [`${c.origin}>${c.destination}`, { base: c.baseline, scenario: c.scenario }])),
  };
}

/** An answer that is ready to draw. It belongs to the date on screen, so the map shows it for past dates as well. */
const isReady = (given: ScenarioResult | ScenarioImpact | null | undefined): given is ScenarioImpact => !!given && "movements" in given;

// Storms

interface StormFile {
  metadata: { source: string; first_season: number; last_season: number };
  features: { properties: { id: string; name: string; times: string[]; wind_kt: (number | null)[] }; geometry: { coordinates: [number, number][] } }[];
}

/** Past storms of the season on screen, up to the date on screen. */
export function tracksUntil({ metadata, features }: StormFile, date: string): StormTrack[] {
  const year = date.slice(0, 4), end = `${date}T24:00Z`;
  return features.flatMap(({ properties: { id, name, times, wind_kt }, geometry }) => {
    if (!times[0]?.startsWith(year) || times[0] > end) return [];
    const points = times.flatMap((time, i): StormTrack["points"] => {
      const at = geometry.coordinates[i], wind = wind_kt[i];
      return at && typeof wind === "number" && time <= end ? [[at[0], at[1], wind, time]] : [];
    });
    return points.length ? [{ id, name, active: false, points, source: metadata.source }] : [];
  });
}

/** Storms that the National Hurricane Center follows now. It gives one position for each. */
export function stormsNow({ storms: { records, source } }: Schema<"Hazards">): StormTrack[] {
  return records.flatMap((s): StormTrack[] => (s.lon === null || s.lat === null || s.wind_kt === null ? [] : [{
    id: s.id, name: s.name, active: true, points: [[s.lon, s.lat, s.wind_kt, s.observed_at ?? s.retrieved_at]], source,
  }]));
}

const stormFile = async (): Promise<StormFile> => {
  const reply = await mapFile("storms.json");
  if (!reply.ok) throw new Error(`The storm tracks did not load (${reply.status}).`);
  return (await reply.json()) as StormFile;
};

// Everything else

/** Refinery utilization in percent, by region. */
export const runsOf = (answer: Regions): Record<string, number> =>
  Object.fromEntries(answer.regions.flatMap((r) => (typeof r.utilization?.value === "number" ? [[r.id, r.utilization.value]] : [])));

const runsAt = (data: Playback, week: number): Record<string, number> =>
  Object.fromEntries(data.utilization.flatMap((r) => { const v = r.values[week]; return typeof v === "number" ? [[r.id, v]] : []; }));

const PADDS = ["P1", "P2", "P3", "P4", "P5"], TEN_YEARS_OF_MONTHS = 133;
const ROW: Partial<Record<MeasureId, string>> = { days: "days_supply", cover: "days_cover", exports: "exports", demand: "product_supplied", receipts: "net_receipts" };

/** Ten years of a measure that the playback answer does not hold. It loads when the reader starts time with that measure on screen. */
function useHistory(id: MeasureId | null, product: string, regions: Regions | null, enabled: boolean): History | null {
  const asOf = useApp((a) => a.asOf), as_of = asOf ?? undefined, start = "2016-01-01";
  const wanted = enabled && id !== null && !PLAYS_ALONE.includes(id);
  const row = id ? ROW[id] : undefined;
  const scores = useApi("/api/signals/tightness/history", { start, products: product }, { enabled: wanted && id === "tightness" });
  const keys = regions && (id === "production" || id === "imports") ? seriesOf(id, regions).join(",") : "";
  const weekly = useApi("/api/series", { keys, start }, { enabled: wanted && !!keys });
  const balances = useQueries({
    queries: PADDS.map((region) => {
      const query = { product, region, freq: "M" as const, periods: TEN_YEARS_OF_MONTHS, as_of };
      return { queryKey: ["/api/balance", null, query], queryFn: ({ signal }: { signal: AbortSignal }) => get("/api/balance", query, undefined, signal), enabled: wanted && !!row };
    }),
  });
  const covers = useQueries({
    queries: PADDS.map((region) => {
      const query = { product, region, start, as_of };
      return { queryKey: ["/api/flows/dependency", null, query], queryFn: ({ signal }: { signal: AbortSignal }) => get("/api/flows/dependency", query, undefined, signal), enabled: wanted && id === "surplus" };
    }),
  });
  // A region without a balance answers with an error. The others still have their history.
  const loaded = balances.map((q) => q.data), covered = covers.map((q) => q.data?.history.find((l) => l.id === "production_cover")), isCovered = covers.every((q) => !q.isPending);
  return useMemo((): History | null => {
    if (!wanted) return null;
    if (id === "tightness") return scores.data && !scores.isPlaceholderData ? { freq: "W", dates: scores.data.dates, regions: Object.fromEntries(scores.data.tracks.filter((t) => t.product === product).map((t) => [t.region, t.scores])) } : null;
    if (id === "surplus") {
      const dates = [...new Set(covered.flatMap((l) => l?.dates ?? []))].sort();
      return isCovered ? { freq: "M", dates, regions: Object.fromEntries(covered.flatMap((l, i) => { const at = new Map(l?.dates.map((d, k) => [d, l.values[k] ?? null])); return l ? [[PADDS[i]!, dates.map((d) => at.get(d) ?? null)]] : []; })) } : null;
    }
    if (keys) {
      const lines = weekly.isPlaceholderData ? undefined : weekly.data?.lines, dates = [...new Set(lines?.flatMap((l) => l.dates))].sort();
      return lines ? { freq: "W", dates, regions: Object.fromEntries(lines.map((l) => { const at = new Map(l.dates.map((d, i) => [d, l.values[i] ?? null])); return [l.key!.slice(l.key!.lastIndexOf(".") + 1), dates.map((d) => at.get(d) ?? null)]; })) } : null;
    }
    const first = loaded.find((b) => b);
    if (!first || loaded.some((b) => !b)) return null;
    const dates = [...first.periods].sort();
    return { freq: "M", dates, regions: Object.fromEntries(loaded.map((b) => { const values = new Map(b!.periods.map((p, i) => [p, b!.rows.find((r) => r.id === row)?.values[i] ?? null])); return [b!.region, dates.map((d) => values.get(d) ?? null)]; })) };
  }, [wanted, id, product, row, keys, scores.data, scores.isPlaceholderData, weekly.data, weekly.isPlaceholderData, isCovered, ...loaded, ...covered]);
}

/**
 * Weeks that a screen plays itself, such as the replay. Every dated figure on the map then comes from them and none from
 * the shared date, so nothing later than the week on the clock can show.
 */
export interface OwnHistory {
  /** Null while the weeks load. The map then has its land and its plants, and no figures. */
  data: Playback | null;
  /** Storm tracks as they stood in a week. Return the same list while nothing changes. */
  storms: (week: number) => StormTrack[];
  /** Plants, oil fields and the usual way of transport on each route are read as published by this day. */
  asOf: string;
}

export interface Wants {
  /** Measure of the regions: one of the list, a ready one from another screen, or none. */
  measure: MeasureId | RegionMeasure | null;
  storms: boolean;
  /** Market hubs with their prices. */
  hubs: boolean;
  /** Result of a scenario that this screen runs, or a ready answer of another model. Without it the map shows the scenario that the reader shows everywhere. */
  scenario?: ScenarioResult | ScenarioImpact | null;
  /** Of the movements, draw only those that the scenario changes. For a product that it leaves alone, the reported ones stay. */
  alone?: boolean;
  /** Only these refineries, by id. Null or nothing shows all of them. */
  plants?: ReadonlySet<string> | null;
  /** Weeks for a time control: true for the last ten years, or those of the screen. Null while the screen does not know its weeks yet. */
  history: boolean | OwnHistory | null;
}

/** Something that the map needs and did not get. */
export interface Trouble { what: string; error: Pick<ApiError, "message" | "status">; retry: () => void }

export interface MapData {
  regions: Regions | null;
  gauges: Schema<"Gauges"> | null;
  network: Schema<"FlowNetwork"> | null;
  measure: ShownMeasure | null;
  /** The measure that the reader chose, where no region has a figure for it, and the reason. */
  missing: { title: string; why: string } | null;
  /** What the list of measures has to know beside the regional figures. */
  more: More;
  playback: Playback | null;
  impact: ScenarioImpact | null;
  /** Name of a scenario that the map leaves out, because it starts from the latest data and the map shows the past. */
  resting: string | null;
  /** Day that the scenario's stocks stand for. */
  scenarioDate: string | null;
  storms: StormTrack[] | null;
  hubs: Schema<"MapHubs"> | null;
  troubles: Trouble[];
  /** What EIA does not publish for this product, in the server's words. */
  gaps: string[];
  /** What a reader must know about the figures of a layer on this date, in the server's words, such as the edition of the refinery list. */
  remarks: Partial<Record<LayerId, string>>;
  busy: boolean;
}

/** Fill the map from the API for the shared product, region, date and scenario. Every answer is kept, so going back is instant. */
export function useMapData(inputs: Inputs | null, wants: Wants): MapData {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), sharedAt = useApp((a) => a.at), asOf = useApp((a) => a.asOf);
  // A screen with weeks of its own has its own dates as well. The shared date then asks for nothing here.
  const played = typeof wants.history === "object" ? wants.history : undefined, isOwn = played !== undefined, at = isOwn ? null : sharedAt;
  const on = { enabled: inputs !== null && played !== null, asOf: played?.asOf }, dated = { ...on, enabled: on.enabled && !isOwn };
  const plants = useApi("/api/map/refineries", undefined, on), basins = useApi("/api/map/basins", { at }, on);
  // Some products have no weekly stocks by region. The server would only refuse, so the map says it without asking.
  const made = useVocab().product(product), hasTanks = !made || made.stock_regions.some((r) => r !== "US");
  const regions = useApi("/api/regions", { product, at }, dated), gauges = useApi("/api/map/gauges", { product, at }, { ...on, enabled: on.enabled && hasTanks });
  const network = useApi("/api/flows/network", { product, at, scope: "all", by_mode: true }, on);
  const board = useApi("/api/signals/tightness/board", { at: at ?? undefined }, { enabled: dated.enabled && wants.measure === "tightness" });
  const nowcast = useApi("/api/nowcast", { at: at ?? undefined }, { enabled: dated.enabled && wants.measure === "next" });
  const fans = useQueries({
    queries: PADDS.map((region) => {
      const query = { product, region, weeks: 13, at: at ?? undefined, as_of: asOf ?? undefined };
      return { queryKey: ["/api/forecast/fan", null, query], queryFn: ({ signal }: { signal: AbortSignal }) => get("/api/forecast/fan", query, undefined, signal), enabled: dated.enabled && wants.measure === "ahead" };
    }),
  });
  // One region without an answer does not hold up the others.
  const isForecast = fans.every((q) => !q.isPending), forecasts = fans.map((q) => q.data), ahead = useMemo(() => (isForecast ? forecasts.flatMap((f) => f ?? []) : null), [isForecast, ...forecasts]);
  const playback = useApi("/api/map/playback", { product }, { enabled: dated.enabled && wants.history === true });
  const hubs = useApi("/api/map/hubs", { product, at }, { enabled: dated.enabled && wants.hubs });
  const hazards = useApi("/api/hazards", undefined, { enabled: dated.enabled && wants.storms, timeless: true });
  const past = useQuery({ queryKey: ["geo", "storms.json"], queryFn: stormFile, enabled: dated.enabled && wants.storms, staleTime: Infinity });

  // While a new product loads, the old answer stays in the cache's hands. It must not appear under the new name.
  const own = <T extends { product: string }>(q: UseQueryResult<T, ApiError>) => (q.data && !q.error && q.data.product === product ? q.data : null);
  const now = { regions: isOwn ? null : own(regions), gauges: own(gauges), network: own(network), playback: isOwn ? (played?.data?.product === product ? played.data : null) : own(playback) };

  // The scenario that the reader shows on every screen, unless this one runs its own or plays the past.
  const everywhere = useSharedScenario(), shared = wants.scenario === undefined && !isOwn ? everywhere : null, ready = isReady(wants.scenario) ? wants.scenario : null, result = shared ? shared.result : isReady(wants.scenario) ? null : wants.scenario ?? null;
  const isMoving = useClock((c) => c.week !== null), isLatest = at === null && !isMoving && !isOwn, resting = result && !isLatest ? result.overlay.name : null;
  const isAlone = !!wants.alone, impact = useMemo(() => ready ?? (result && isLatest ? impactOf(result, product, plants.data, isAlone) : null), [ready, result, isLatest, product, plants.data, isAlone]);

  const id = typeof wants.measure === "string" && isMeasure(wants.measure) ? wants.measure : null, given = typeof wants.measure === "object" ? wants.measure : null;
  const week = useClock((c) => (isOwn && c.week !== null ? Math.floor(c.week) : null));
  const more = useMemo((): More => ({ board: board.data, nowcast: nowcast.data, fans: ahead, result: isLatest ? result : null, resting }), [board.data, nowcast.data, ahead, result, isLatest, resting]);
  const measure = useMemo(() => {
    if (!id) return null;
    if (isOwn) return now.playback && week !== null ? playMeasure(id, now.playback, Math.min(week, now.playback.dates.length - 1)) : null;
    return now.regions ? readMeasure(id, now.regions, more) : null;
  }, [id, isOwn, week, now.playback, now.regions, more]);
  const history = useHistory(id, product, now.regions, isMoving && !isOwn), isAwaited = (id === "tightness" && !board.data) || (id === "next" && !nowcast.data) || (id === "ahead" && !ahead) || (id === "scenario" && !!shared?.isRunning);
  const missing = id && now.regions && !measure && !isAwaited ? { title: nameOf(id, product), why: missingWhy(id, now.regions, more) ?? "No region has a figure for this date." } : null;

  const latest = now.playback?.dates.at(-1) ?? now.gauges?.period ?? null, date = at ?? latest;
  const storms = useMemo(() => {
    if (!wants.storms) return null;
    if (isOwn) return played && now.playback && week !== null ? played.storms(week) : null;
    if (!date) return null;
    const isNow = !at && !asOf, tracks = past.data ? tracksUntil(past.data, date) : [];
    return isNow && hazards.data ? [...tracks, ...stormsNow(hazards.data)] : tracks;
  }, [wants.storms, isOwn, played, now.playback, week, date, at, asOf, past.data, hazards.data]);

  useEffect(() => { inputs?.set({ product, region }); }, [inputs, product, region]);
  const only = wants.plants, listed = useMemo(() => (plants.data && only ? { ...plants.data, refineries: plants.data.refineries.filter((r) => only.has(r.id)) } : plants.data ?? null), [plants.data, only]);
  useEffect(() => { inputs?.set({ refineries: listed, basins: basins.data ?? null }); }, [inputs, listed, basins.data]);
  useEffect(() => { inputs?.set({ scenario: impact }); }, [inputs, impact]);
  useEffect(() => { inputs?.set({ storms }); }, [inputs, storms]);
  // A price belongs to one day. While the weeks run by there is none to show.
  const prices = wants.hubs && !isMoving && !hubs.isPlaceholderData ? own(hubs) : null;
  useEffect(() => { inputs?.set({ hubs: prices }); }, [inputs, prices]);

  // At rest the map shows the shared date. The clock's last picture stays until every new answer is here.
  const isSettled = ![regions, gauges, network].some((q) => q.isFetching && q.isPlaceholderData);
  const isStopped = useClock((c) => c.week !== null && !c.playing && !c.held);
  useEffect(() => { if (isStopped && isSettled) useClock.setState({ week: null }); }, [isStopped, isSettled]);

  const atRest = isOwn ? null : measure?.map ?? null, scale = isOwn ? undefined : measure?.scale, plays = !!id && !given && (isOwn || !!measure);
  useEffect(() => {
    if (!inputs) return;
    const rest = isOwn ? { gauges: null, network: null, runs: null, measure: given, playback: null }
      : { gauges: now.gauges, network: now.network, runs: now.regions && runsOf(now.regions), measure: given ?? atRest, playback: null };
    if (!isMoving) { inputs.set(rest); return; }
    const data = now.playback;
    if (!data) { inputs.set({ ...rest, playback: null }); return; }
    let shown = -1;
    const show = () => {
      const { week } = useClock.getState();
      if (week === null) return;
      const at = Math.min(week, data.dates.length - 1), whole = Math.floor(at);
      inputs.set({ playback: { data, week: at } });
      if (whole === shown) return;
      shown = whole;
      inputs.set({ runs: runsAt(data, whole), measure: plays ? playMeasure(id!, data, whole, scale, history).map : given });
    };
    inputs.set({ gauges: now.gauges, network: now.network });
    show();
    return useClock.subscribe(show);
  }, [inputs, isOwn, isMoving, now.gauges, now.network, now.regions, now.playback, atRest, scale, plays, given, id, history]);

  const asked: [string, UseQueryResult<unknown, ApiError>][] = [
    ["Refineries", plants], ["Oil fields", basins], ["Regional figures", regions], ["Stocks", gauges], ["Movements", network], ["Tightness scores", board], ["Expected stock changes", nowcast], ["History", playback], ["Market hubs", hubs], ["Active storms", hazards],
  ];
  const isLasting = (e: ApiError) => e.status >= 400 && e.status < 500;
  const troubles: Trouble[] = asked.flatMap(([what, q]) => (q.error && !isLasting(q.error) ? [{ what, error: q.error, retry: () => void q.refetch() }] : []));
  if (past.error) troubles.push({ what: "Past storms", error: { message: past.error.message, status: 0 }, retry: () => void past.refetch() });
  if (shared?.error) troubles.push({ what: "Scenario", error: shared.error, retry: shared.retry });
  const gaps = [...new Set([...(hasTanks ? [] : [`EIA does not publish weekly regional stocks of ${inSentence(made!.name)}.`]), ...asked.flatMap(([, q]) => (q.error && isLasting(q.error) ? [q.error.message] : []))])];

  return {
    ...now, measure, missing, more, impact, resting, scenarioDate: impact && result ? result.overlay.end : null, storms, hubs: prices, troubles, gaps,
    remarks: { refineries: plants.data?.note ?? undefined, basins: basins.data?.note ?? undefined, hubs: hubs.data?.missing?.text },
    busy: !!shared?.isRunning || asked.some(([, q]) => q.isFetching),
  };
}

/** The shared date for a week of the playback answer. The last week is "the latest", so the map follows new releases. */
export const dateOf = (data: Playback, week: number): string | null => {
  const i = Math.round(week);
  return i >= data.dates.length - 1 ? null : (data.dates[Math.max(0, i)] ?? null);
};

/** The week of the playback answer that the shared date falls in. */
export function weekOf(data: Playback, at: string | null): number {
  const last = data.dates.length - 1;
  if (!at || at < FIRST.W) return last;
  const week = data.dates.indexOf(periodAt(at, "W"));
  return week >= 0 ? week : at < data.dates[0]! ? 0 : last;
}
