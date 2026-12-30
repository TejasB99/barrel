import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { post, type ApiError, type PostBody, type Schema } from "@/api/client";
import { knowsMore, useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useApp, type Shared } from "@/app/store";
import { formatMoney, formatRun, parseMoney, parseRun, parseSubject, readLong, subjectText, writeLong, type Money, type Run, type Subject } from "./settings";

export type Refinery = Schema<"RefineryDetail">;
export type Row = Schema<"RefineryRow">;
export type List = Schema<"RefineryList">;
export type Result = Schema<"RefiningResult">;
export type Economics = Schema<"RefiningEconomics">;
export type Parameters = Schema<"RefiningParameters">;
export type Calibration = Schema<"RefiningCalibration">;
export type Status = Row["status"];

/**
 * The day whose knowledge counts. A past date on screen counts as well: the runs and prices of that time were not
 * public later than that, and today's figures must never stand under an older date.
 */
export const useKnown = () => useApp((a) => a.asOf ?? a.at);
/** What `useApi` needs so that an answer belongs to that day. */
export const useThen = () => { const known = useKnown(); return { asOf: known ?? undefined, timeless: known === null }; };

export const useRefinery = (id: string | null) => useApi("/api/refineries/{id}", undefined, { params: { id: id ?? "" }, enabled: id !== null, ...useThen() });

// Which plant, and what was changed

/** Regions that the model knows. The parts of the East Coast have no averages of their own, so the whole coast stands in. */
export const modelRegion = (region: string) => (/^P\d[A-Z]$/.test(region) ? region.slice(0, 2) : region);

/** The plant that the model and its margin are about: the reader's choice, or else the region on screen. */
export function useSubject() {
  const region = useApp((a) => a.region), chosen = useApp((a) => a.params.plant ?? ""), size = useApp((a) => Number(a.params.size) || 0);
  return useMemo(() => {
    const own = parseSubject(chosen), subject: Subject = own ?? { kind: "region", id: modelRegion(region) };
    return { subject, isOwn: !!own, size: size > 0 && size <= 2000 ? size : 100, /** The region on screen is a part of the one in the model. */ part: !own && modelRegion(region) !== region };
  }, [region, chosen, size]);
}

/** Choose another plant. What was set in barrels belongs to the old one and goes. */
export function chooseSubject(next: Subject | null, keep: (run: Run) => Run): void {
  const { params, set } = useApp.getState(), { plant: _, node: __, size: ___, ...rest } = params, run = formatRun(keep(parseRun(readLong(params, "run"))));
  set({ params: { ...writeLong(rest, "run", run), ...(next && { plant: subjectText(next) }) } });
}

/** Milliseconds without a change before the address bar follows. A browser refuses hundreds of new addresses a second. */
const SETTLED = 220;

/** A setting that a slider may change many times a second. The screen follows at once and the address a moment later. */
function useSwift<T>(name: string, parse: (text: string) => T, format: (value: T) => string): [T, (value: T) => void] {
  const saved = useApp((a) => readLong(a.params, name)), [draft, setDraft] = useState<string | null>(null), now = draft ?? saved;
  useEffect(() => {
    if (draft === null) return;
    const timer = setTimeout(() => {
      const { params, set } = useApp.getState();
      if (readLong(params, name) !== draft) set({ params: writeLong(params, name, draft) });
      setDraft(null);
    }, SETTLED);
    return () => clearTimeout(timer);
  }, [draft, name]);
  return [useMemo(() => parse(now), [now]), (value: T) => setDraft(format(value))];
}
export const useRunSettings = () => useSwift<Run>("run", parseRun, formatRun);
export const useMoney = () => useSwift<Money>("money", parseMoney, formatMoney);

// Questions that follow a slider

export interface Live<T> {
  /** The present answer, or the last good one while the server refuses an entry. */
  shown: T | undefined;
  /** What is shown belongs to another plant or another day, or the answer to the last change is late. An earlier position of a slider alone does not count. */
  stale: boolean;
  /** The server's words about an entry that it refuses. */
  refused: ApiError | null;
  /** The request failed for another reason, or the plant has no answer at all. */
  error: ApiError | null;
  busy: boolean;
  retry: () => void;
}

/** Milliseconds without an answer after which the reader must see that the figures are not those of the last change. */
const LATE = 1000;

/**
 * Ask the server as fast as it answers, and not faster. While a slider moves, the next question waits for the last answer
 * and then takes the newest position. So the picture keeps moving, and no answer is thrown away. `about` names the plant
 * and the day: when it changes, the old answer is no longer good enough and is shown dimmed.
 */
function useLive<B, T>(path: string, about: string, body: B | null, ask: (body: B, signal: AbortSignal, asOf: string | undefined) => Promise<T>): Live<T> {
  const known = useKnown(), key = JSON.stringify([about, known, body]), [asked, setAsked] = useState({ key, about, known, body });
  const query: UseQueryResult<T, ApiError> = useQuery<T, ApiError>({
    queryKey: [path, asked.about, asked.known, asked.body], queryFn: ({ signal }) => ask(asked.body!, signal, asked.known ?? undefined), enabled: asked.body !== null, gcTime: 60_000,
    placeholderData: (held, by) => (knowsMore(by?.queryKey[2] as string | null | undefined, asked.known) ? undefined : held),
  });
  const isWaiting = query.isFetching && asked.about === about && asked.known === known;
  useEffect(() => { if (!isWaiting && asked.key !== key) setAsked({ key, about, known, body }); }, [isWaiting, asked.key, key]);

  const last = useRef<{ data: T; about: string; known: string | null } | null>(null), { data, error, isPlaceholderData } = query, isBehind = !error && (isPlaceholderData || asked.key !== key), [isLate, setLate] = useState(false);
  // Every answer starts the clock again, so a slider that moves for long does not dim the picture.
  useEffect(() => { setLate(false); if (!isBehind) return; const timer = setTimeout(() => setLate(true), LATE); return () => clearTimeout(timer); }, [isBehind, data]);
  if (data && !isPlaceholderData) last.current = { data, about: asked.about, known: asked.known };
  const refused = error && error.status === 422 ? error : null, held = last.current, isOurs = held?.about === about && held.known === known;
  return {
    shown: error && !refused ? undefined : (data ?? (refused && isOurs ? held?.data : undefined)), stale: (!!held && !isOurs) || (isLate && isBehind), refused: refused && isOurs ? refused : null,
    error: error && (!refused || !isOurs) ? error : null, busy: query.isFetching || asked.key !== key, retry: () => void query.refetch(),
  };
}

export const useRun = (about: string, body: PostBody<"/api/refining/run"> | null) => useLive("/api/refining/run", about, body, (b, signal, as_of) => post("/api/refining/run", b, signal, { as_of }));
export const useEconomics = (about: string, body: PostBody<"/api/refining/economics"> | null) => useLive("/api/refining/economics", about, body, (b, signal, as_of) => post("/api/refining/economics", b, signal, { as_of }));
export const useCompare = (about: string, body: PostBody<"/api/refining/compare"> | null) => useLive("/api/refining/compare", about, body, (b, signal, as_of) => post("/api/refining/compare", b, signal, { as_of }));

/** Every assumption of the model for one plant, and every choice for a run. */
export function useParameters(s: Subject | null, crude?: string) {
  const query = s && { ...(s.kind === "refinery" ? { refinery: s.id } : s.kind === "region" ? { region: s.id } : { type: s.id as "simple" }), ...(crude && { crude }) };
  return useApi("/api/refining/parameters", query ?? undefined, { enabled: s !== null, ...useThen() });
}
/** Names of crudes, regions and types. They do not change with the plant or the day. */
export const useChoices = () => useApi("/api/refining/parameters", { region: "US" }, { timeless: true, names: true }).data;

/** The whole refinery list, for names and for the search. */
export const useEvery = () => useApi("/api/refineries", undefined, { ...useThen(), names: true });

/** The name of the plant in the model, before its first answer too. */
export function useSubjectName(s: Subject): string {
  const every = useEvery().data, choices = useChoices(), vocab = useVocab();
  if (s.kind === "refinery") return every?.refineries.find((r) => r.id === s.id)?.name ?? "Refinery";
  return (s.kind === "region" ? choices?.regions : choices?.types)?.find((x) => x.id === s.id)?.name ?? vocab.region(s.id)?.name ?? "";
}

// Ways to other screens

/** Show one plant in another tab of this screen. The panel at the right would take the room that the diagram needs. */
export function openPlant(tab: "process" | "economics", id: string): void {
  const { open, closeContext, params, workspace } = useApp.getState(), kept = workspace === "refineries" ? params : {}, { node: _, size: __, ...rest } = kept;
  closeContext();
  open("refineries", { params: { ...rest, tab, plant: id } } satisfies Partial<Shared>);
}

/** Open the Scenario Lab with an outage of this plant filled in, ready to edit. */
export async function simulateOutage(plant: { id: string; name: string; padd: string; district_name?: string }, unit?: string): Promise<void> {
  const [{ startDraft }, { EMPTY, newShock }, { get }] = await Promise.all([import("@/app/scenario"), import("@/workspaces/scenarios/data"), import("@/api/client")]);
  const { asOf, closeContext, open } = useApp.getState(), query = asOf ? { as_of: asOf } : undefined;
  const [options, templates] = await Promise.all([get("/api/scenario/options", query), get("/api/scenario/templates", query)]);
  const shock = newShock(unit ? "unit_outage" : "refinery_outage", options, { region: plant.padd, product: "DISTILLATE" }), name = `${plant.name}: ${unit ? "unit outage" : "outage"}`;
  const filled = { ...shock, id: "s1", region: plant.padd, refinery_id: plant.id, capacity_kbd: null, ...(unit && { unit }) } as typeof shock;
  const id = startDraft({ kind: "new", id: `outage-${plant.id}${unit ? `-${unit.toLowerCase()}` : ""}`, name }, { ...EMPTY, name, shocks: [filled] }, templates.origin);
  closeContext();
  open("scenarios", { scenario: id, region: plant.padd });
}
