import { useQueries, useQuery, useQueryClient, type QueryClient, type UseQueryResult } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef } from "react";
import { create } from "zustand";
import { ApiError, get, post, type Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { SNAPSHOT } from "@/api/snapshot";
import { inSentence } from "@/ui/format";
import { useVocab, type Offer, type Vocab } from "./meta";
import { addDays, daysBetween } from "./periods";
import { useApp } from "./store";

/**
 * The scenario that BARREL works with: a template, a saved one, or an edited copy that is not saved yet.
 *
 * `scenario` in the address names it, and the Scenario Lab edits it. While the mode is "scenario", every other screen
 * shows it too: the balance strip, the map, the workbook and the region panel read it through `useActiveScenario` or
 * `useSharedScenario`. All of them share one request, so they can never disagree.
 */
export type Scenario = Schema<"Scenario">;
export type ScenarioResult = Schema<"ScenarioResult">;
type Templates = Schema<"ScenarioTemplates">;
type Saved = Schema<"ScenarioSaved">;

// Inputs

/** Give every shock and response an id, by the same rule as the server. Changed assumptions stay attached to these ids. */
export function withIds(spec: Scenario): Scenario {
  const named = <T extends { id?: string }>(items: T[], letter: string): T[] => {
    const used = new Set(items.map((x) => x.id)), next = () => { let n = 1; while (used.has(`${letter}${n}`)) n += 1; used.add(`${letter}${n}`); return `${letter}${n}`; };
    return items.every((x) => x.id) ? items : items.map((x) => (x.id ? x : { ...x, id: next() }));
  };
  const shocks = named(spec.shocks ?? [], "s"), responses = spec.responses ? named(spec.responses, "r") : null;
  return shocks === spec.shocks && responses === (spec.responses ?? null) ? spec : { ...spec, shocks, responses };
}

/**
 * The scenario on dates that fit the latest stocks, when it was made for others. In a view of the past it starts as many
 * days after the latest stocks as before. If it would now start in the past, it starts two weeks after them. The server
 * does the same for saved scenarios.
 */
export function onDates(spec: Scenario, made: string, origin: string): Scenario {
  const starts = (spec.shocks ?? []).flatMap((s) => (s.start ? [s.start] : [])).sort(), first = starts[0], last = starts.at(-1);
  if (!first || !last) return spec;
  const back = daysBetween(origin, made), shift = back > 0 && addDays(first, -back) > origin ? -back : first > origin ? 0 : daysBetween(first, addDays(origin, 14));
  if (!shift) return spec;
  const horizon = Math.min(Math.max(spec.horizon_days, daysBetween(origin, addDays(last, shift)) + 1), 364);
  return { ...spec, horizon_days: horizon, shocks: spec.shocks?.map((s) => (s.start ? { ...s, start: addDays(s.start, shift) } : s)) };
}

/** A focus only picks the words, and the answer has the words for every region and product. Without it, one scenario is one request. */
const plain = (spec: Scenario): Scenario => withIds(spec.focus ? { ...spec, focus: null } : spec);

// Unsaved copies

/** Where a scenario came from. For a template or a saved scenario, `id` is its id. */
export interface Source { kind: "template" | "saved" | "new" | "reverse"; id: string; name: string }

export interface Draft {
  spec: Scenario;
  /** What the server was asked last. It follows `spec` after a short pause. */
  asked: Scenario;
  source: Source;
  /** Date of the latest stocks when the dates were chosen. */
  origin: string;
  /** Inputs before each change, the latest last. */
  past: Scenario[];
  /** The inputs as they were opened, if they came from nowhere that can be looked up. */
  first?: Scenario;
  /** Time of the last change, in milliseconds. */
  edited: number;
}

const KEY = "barrel.scenarios", DRAFT = "draft.", MOST = 12, STEPS = 50;
/** A change runs at once. Changes that follow each other within so many milliseconds, such as a held arrow key, wait until they stop. */
export const PAUSE = 250;

interface Store {
  /** One unsaved copy for each template or saved scenario, by `draftId`. They stay on this computer until they are saved or thrown away. */
  drafts: Record<string, Draft>;
  /** Run after every change. */
  auto: boolean;
}

export const draftId = (source: Source) => `${DRAFT}${source.id}`;
export const isDraft = (id: string | null) => !!id && id.startsWith(DRAFT);
/** Ids that the server gives to saved scenarios. */
export const isSaved = (id: string | null) => !!id && /^[0-9a-f]{12}$/.test(id);

const isScenario = (x: unknown): x is Scenario => typeof x === "object" && x !== null && typeof (x as Scenario).name === "string" && Array.isArray((x as Scenario).shocks) && typeof (x as Scenario).horizon_days === "number";
/** What the browser kept from the last visit. Anything damaged is left out. */
export function readDrafts(text: string | null): Store {
  try {
    const kept = JSON.parse(text ?? "{}") as Partial<Store> | null;
    const good = Object.entries(kept?.drafts ?? {}).filter(([id, d]) => isDraft(id) && isScenario(d?.spec) && typeof d.source?.id === "string" && typeof d.source.name === "string" && /^\d{4}-\d{2}-\d{2}$/.test(d.origin));
    return { drafts: Object.fromEntries(good.map(([id, d]) => [id, { ...d, asked: d.spec, past: [], edited: Number(d.edited) || 0 }])), auto: kept?.auto !== false };
  } catch {
    return { drafts: {}, auto: true };
  }
}
const stored = () => { try { return localStorage.getItem(KEY); } catch { return null; } };

export const useDrafts = create<Store>()(() => readDrafts(stored()));
useDrafts.subscribe(({ drafts, auto }) => {
  try {
    localStorage.setItem(KEY, JSON.stringify({ auto, drafts: Object.fromEntries(Object.entries(drafts).map(([id, { spec, source, origin, edited, first }]) => [id, { spec, source, origin, edited, first }])) }));
  } catch { /* storage is blocked or full: the copies last until the page closes */ }
});

const put = (id: string, draft: Draft) => useDrafts.setState(({ drafts }) => {
  const all = Object.entries({ ...drafts, [id]: draft }).sort(([, a], [, b]) => b.edited - a.edited);
  return { drafts: Object.fromEntries(all.slice(0, MOST)) };
});
const timers = new Map<string, ReturnType<typeof setTimeout>>();

/** Sends a question to the server before the screen has drawn the change. A screen that shows a scenario sets it. */
let sendAhead: ((spec: Scenario) => void) | null = null;

/** Ask the server about the inputs as they are now. */
export function runNow(id: string): void {
  clearTimeout(timers.get(id));
  const draft = useDrafts.getState().drafts[id];
  if (!draft || draft.asked === draft.spec) return;
  sendAhead?.(draft.spec);
  put(id, { ...draft, asked: draft.spec });
}
/** `before` is the time of the change before this one. */
const runSoon = (id: string, before: number) => {
  clearTimeout(timers.get(id));
  if (!useDrafts.getState().auto) return;
  if (Date.now() - before > PAUSE) runNow(id);
  else timers.set(id, setTimeout(() => runNow(id), PAUSE));
};

/** Change the inputs on screen. A template or a saved scenario stays as it is: its first change makes an unsaved copy. */
export function change(now: Opened, make: (spec: Scenario) => Scenario): void {
  if (!now.spec || !now.origin) return;
  const spec = plain(make(now.spec)), id = draftId(now.source);
  if (JSON.stringify(spec) === JSON.stringify(now.spec)) return;
  const old = useDrafts.getState().drafts[id], past = now.id === id ? (old?.past ?? []) : [];
  put(id, { first: old?.first, spec, asked: now.asked ?? now.spec, source: now.source, origin: now.origin, past: [...past, now.spec].slice(-STEPS), edited: Date.now() });
  if (now.id !== id) useApp.getState().set({ scenario: id });
  runSoon(id, old?.edited ?? 0);
}

/** Take back the last change of an unsaved copy. */
export function undo(id: string): void {
  const draft = useDrafts.getState().drafts[id], spec = draft?.past.at(-1);
  if (!draft || !spec) return;
  put(id, { ...draft, spec, past: draft.past.slice(0, -1), edited: Date.now() });
  runSoon(id, draft.edited);
}

/** Open inputs that come from nowhere else: an empty scenario, or the answer to a reverse stress test. */
export function startDraft(source: Source, spec: Scenario, origin: string): string {
  const id = draftId(source), ready = plain(spec);
  put(id, { spec: ready, asked: ready, first: ready, source, origin, past: [], edited: Date.now() });
  useApp.getState().set({ scenario: id });
  return id;
}

/**
 * The scenario on screen is gone. The lab opens the first ready-made one, and the other screens go back to the published
 * figures: nobody asked for another scenario there.
 */
export const leaveScenario = () => { const { mode, set } = useApp.getState(); set({ scenario: null, params: {}, ...(mode === "scenario" && { mode: "historical" }) }); };

/** Throw away an unsaved copy. If it is on screen, what it was made from comes back. */
export function discard(id: string): void {
  clearTimeout(timers.get(id));
  const { [id]: draft, ...drafts } = useDrafts.getState().drafts;
  useDrafts.setState({ drafts });
  if (useApp.getState().scenario !== id) return;
  if (draft && ["template", "saved"].includes(draft.source.kind)) useApp.getState().set({ scenario: draft.source.id });
  else leaveScenario();
}

/** Bring back a copy that the reader has just thrown away. */
export function restore(id: string, draft: Draft): void {
  put(id, draft);
  useApp.getState().set({ scenario: id });
}

// What an id stands for

/** A scenario by its id. While it is looked up there is neither `spec` nor `error`. */
export interface Opened {
  id: string;
  source: Source;
  /** The inputs on screen. */
  spec?: Scenario;
  /** The inputs that the server was asked about. The same object as `spec`, unless a change is waiting. */
  asked?: Scenario;
  /** Date of the latest stocks in this view. */
  origin?: string;
  /** Said once if BARREL moved the dates. */
  note?: string;
  error?: ApiError;
}

/** On the public site a scenario stays with the reader who made it, and its address alone does not open it for anybody else. */
const ELSEWHERE = "This browser does not hold this scenario. A scenario stays in the browser in which it was made. To pass it on, open it there and choose Copy link.";

interface Shelf { templates?: Templates; trouble: ApiError | null; drafts: Record<string, Draft>; saved: Map<string, { data?: Saved; error: ApiError | null }> }

export function lookUp(id: string | null, { templates, trouble, drafts, saved }: Shelf): Opened {
  const unknown: Source = { kind: "template", id: id ?? "", name: "" };
  if (!templates) return { id: id ?? "", source: unknown, ...(trouble ? { error: trouble } : {}) };
  const { origin } = templates, fail = (message: string, status = 404): Opened => ({ id: id ?? "", source: unknown, origin, error: new ApiError(message, status) });
  if (!id) return fail("None of the ready-made scenarios can run on this dataset.", 409);
  if (isDraft(id)) {
    const draft = drafts[id];
    if (!draft) return fail(SNAPSHOT ? ELSEWHERE : "This scenario was not saved, and this browser no longer holds it.");
    const spec = onDates(draft.spec, draft.origin, origin), days = spec === draft.spec ? 0 : daysBetween(draft.origin, origin);
    return {
      id, source: draft.source, origin, spec, asked: draft.asked === draft.spec ? spec : onDates(draft.asked, draft.origin, origin),
      ...(days ? { note: `Stocks are known to another date here, so BARREL moved the scenario. It starts as long after the latest stocks as before.` } : {}),
    };
  }
  if (isSaved(id)) {
    const { data, error } = saved.get(id) ?? { error: null };
    if (error) return { ...fail(SNAPSHOT && error.status === 404 ? ELSEWHERE : error.message, error.status), source: { ...unknown, kind: "saved" } };
    if (!data) return { id, source: { ...unknown, kind: "saved" }, origin };
    const spec = plain(data.moved ?? data.scenario);
    return { id, source: { kind: "saved", id, name: data.name }, origin, spec, asked: spec, ...(data.note ? { note: data.note } : {}) };
  }
  // Some ready-made entries hold scenarios to compare. The second one is called "unit-outages:2".
  const [name, nth = "1"] = id.split(":"), template = templates.templates.find((t) => t.id === name), inputs = template?.scenarios[Number(nth) - 1];
  if (!template) return fail(`There is no ready-made scenario called ${id}.`);
  const source: Source = { kind: "template", id, name: (template.compare && inputs?.name) || template.name };
  if (!template.available) return { ...fail(template.reason ?? "This scenario needs data that is not there yet.", 409), source };
  if (!inputs) return fail(`There is no ready-made scenario called ${id}.`);
  const spec = plain(inputs);
  return { id, source, origin, spec, asked: spec };
}

/** What a list, a comparison or a message calls a scenario. A changed copy that kept the name of its original says so, or the two would look the same. */
export const titleOf = (id: string, source: Source, name = ""): string => {
  const own = name || source.name || "Scenario";
  return isDraft(id) && ["template", "saved"].includes(source.kind) && own === source.name ? `${own.slice(0, 71)}, changed` : own;
};

const answers = (all: UseQueryResult<Saved>[]) => all.map(({ data, error }) => ({ data, error: error as ApiError | null }));

/** The ready-made scenarios, with dates for the view on screen. */
export function useTemplates(enabled = true) {
  const query = useApi("/api/scenario/templates", undefined, { enabled });
  return query.isPlaceholderData ? { ...query, data: undefined } : query;
}

/** The inputs behind some ids, in the same order. `null` stands for the first ready-made scenario that can run. */
export function useScenarios(ids: (string | null)[], enabled = true): Opened[] {
  const asOf = useApp((a) => a.asOf), drafts = useDrafts((d) => d.drafts), { data: templates, error: trouble } = useTemplates(enabled);
  const wanted = ids.map((id) => id ?? templates?.templates.find((t) => t.available)?.id ?? "").join(" "), kept = useMemo(() => [...new Set(wanted.split(" "))].filter(isSaved), [wanted]);
  const query = asOf ? { as_of: asOf } : {};
  const found = useQueries({
    queries: kept.map((id) => ({ queryKey: ["/api/scenario/saved/{id}", { id }, query], queryFn: ({ signal }: { signal: AbortSignal }) => get("/api/scenario/saved/{id}", query, { id }, signal), enabled })),
    combine: answers,
  });
  const isAny = ids.length > 0;
  return useMemo(() => {
    if (!isAny) return [];
    const saved = new Map(kept.map((id, i) => [id, found[i] ?? { error: null }]));
    return wanted.split(" ").map((id) => lookUp(id || null, { templates, trouble, drafts, saved }));
  }, [isAny, wanted, kept, found, templates, trouble, drafts]);
}

// The result

export const runKey = (asOf: string | null, spec: Scenario | null, isQuick = false) => ["/api/scenario/run", asOf, spec, isQuick ? "quick" : "full"] as const;

export interface ScenarioState extends Opened {
  /** The last answer. It stays while a new one is on its way, so look at `isCurrent` before you put it under these inputs. */
  result: ScenarioResult | null;
  /** Does the answer belong to the inputs on screen? If not, show it dimmed. */
  isCurrent: boolean;
  /** Its figures are final, but the 80% band and the ranking of assumptions are still being worked out. */
  isPartial: boolean;
  /** The last answer with a band and a ranking. While `result` is partial, this one belongs to earlier inputs. */
  full: ScenarioResult | null;
  isRunning: boolean;
  error?: ApiError;
  retry: () => void;
}

const question = (asOf: string | null, spec: Scenario | null, isQuick: boolean) => ({
  // The full answer holds everything that the quick one does, so the quick one soon leaves the memory. The full ones make Undo instant.
  queryKey: runKey(asOf, spec, isQuick), gcTime: isQuick ? 30_000 : 5 * 60_000,
  queryFn: ({ signal }: { signal: AbortSignal }) => post("/api/scenario/run", spec!, signal, { ...(asOf ? { as_of: asOf } : {}), ...(isQuick ? { quick: true } : {}) }),
});
const isKept = (client: QueryClient, asOf: string | null, spec: Scenario | null) => client.getQueryData(runKey(asOf, spec)) !== undefined;

/**
 * One run in two steps. The quick answer holds every figure of the scenario after a third of the time. The full one adds
 * the 80% band and the ranking, and takes its place. `isStored`: the full answer lies ready, so one step is enough.
 */
function useRunOf(asked: Scenario | null, enabled: boolean, isStored: boolean) {
  const asOf = useApp((a) => a.asOf), client = useQueryClient(), isAsked = enabled && asked !== null, isOneStep = isStored || isKept(client, asOf, asked);
  const quick = useQuery<ScenarioResult, ApiError>({ ...question(asOf, asked, true), enabled: isAsked && !isOneStep }), first = isOneStep ? undefined : quick.data;
  useEffect(() => {
    if (!enabled) return;
    const send = (spec: Scenario) => { if (!isKept(client, asOf, spec)) void client.prefetchQuery(question(asOf, spec, true)); };
    sendAhead = send;
    return () => { if (sendAhead === send) sendAhead = null; };
  }, [client, asOf, enabled]);
  const full = useQuery<ScenarioResult, ApiError>({
    ...question(asOf, asked, false), enabled: isAsked && (isOneStep || !!first),
    // The answer of another "as of" date knows other things, so it goes at once.
    placeholderData: (held, by) => (by?.queryKey[1] === asOf ? held : undefined),
  });
  const whole = full.isPlaceholderData ? undefined : full.data, now = whole ?? first ?? null;
  // The answer before this one stays until the next one is here, whether it was complete or not.
  const last = useRef<{ asOf: string | null; result: ScenarioResult } | null>(null);
  if (now) last.current = { asOf, result: now };
  return { result: now ?? (last.current?.asOf === asOf ? last.current.result : null), isNow: !!now, isPartial: !whole && !!now, full: full.data ?? null, error: (isOneStep ? null : quick.error) ?? full.error, isWorking: quick.isFetching || (full.isFetching && !now) };
}

/** The scenario that the address names, with its result. */
export function useScenario(enabled = true): ScenarioState {
  const chosen = useApp((a) => a.scenario), client = useQueryClient(), now = useScenarios([chosen], enabled)[0]!;
  // The public copy holds the full answers of the ready-made scenarios. It works out every other one in the reader's browser.
  const { result, isNow, isPartial, full, error, isWorking } = useRunOf(now.asked ?? null, enabled, SNAPSHOT && !isDraft(now.id));
  const retry = useCallback(() => void client.refetchQueries({ predicate: (q) => String(q.queryKey[0]).startsWith("/api/scenario/") && q.state.status === "error" }), [client]);
  return useMemo(() => {
    const failed = now.error ?? error ?? undefined;
    return { ...now, error: failed, result: failed ? null : result, isCurrent: !failed && isNow && now.asked === now.spec, isPartial, full: failed ? null : full, isRunning: !failed && (isWorking || !now.spec), retry };
  }, [now, result, isNow, isPartial, full, error, isWorking, retry]);
}

/** Show the scenario on every screen, or go back to the published figures. A scenario starts from the latest stocks, so an earlier date on screen goes. */
export const shareScenario = (on: boolean, id: string) => useApp.getState().set(on ? { mode: "scenario", scenario: id, at: null } : { mode: "historical" });

/** The scenario that the reader shows across the application, or null in the other modes. It says nothing about an earlier date on screen: see `useActiveScenario`. */
export function useSharedScenario(enabled = true): ScenarioState | null {
  const isOn = useApp((a) => a.mode === "scenario") && enabled, state = useScenario(isOn);
  return isOn ? state : null;
}

/** The result to show beside the published figures. Null in the other modes, before the first answer, and while the screen shows an earlier date. */
export function useActiveScenario(): ScenarioResult | null {
  const shared = useSharedScenario(), isLatest = useApp((a) => a.at === null);
  return isLatest ? (shared?.result ?? null) : null;
}

/** What the shared scenario says about one region and product on one date, or why it says nothing. */
export interface ScenarioHere extends Pick<ScenarioState, "id" | "error" | "retry" | "result" | "isCurrent"> {
  name: string;
  /** Why there are no figures here, in a few words and in full, and the nearest view that has them. */
  gap?: { brief: string; reason: string; fix: Offer };
}

/** For a screen that shows the scenario beside its own figures. Null in the other modes. */
export function useScenarioHere({ product, region, at }: { product: string; region: string; at: string | null }): ScenarioHere | null {
  const shared = useSharedScenario(), vocab = useVocab();
  return useMemo(() => {
    if (!shared) return null;
    const { id, error, retry, result, isCurrent, spec, source } = shared, name = titleOf(id, source, spec?.name), other = scenarioGap(vocab, product, region);
    const past = at !== null && { brief: "No scenario for an earlier date.", reason: "A scenario starts from the latest stocks, so it has no figures for an earlier date.", fix: { label: "Show the latest", patch: { at: null } } }, gap = other ?? (past || undefined);
    return { id, name, error, retry, result: gap ? null : result, isCurrent, ...(gap && { gap }) };
  }, [shared, vocab, product, region, at]);
}

// Regions and products

interface Place { region: string; product: string }
/** The entry for one region and product in a list of the result. */
export const of = <T extends Place>(list: T[] | undefined, region: string, product: string): T | undefined => list?.find((x) => x.region === region && x.product === product);

export const PRODUCTS = ["GASOLINE", "DISTILLATE", "JET", "CRUDE"], REGIONS = ["P1", "P2", "P3", "P4", "P5", "US"];

/** Why a scenario has no figures for a product or a region, and the nearest view that has them. `null` means that there are figures. */
export function scenarioGap(vocab: Vocab, product: string, region: string): { brief: string; reason: string; fix: Offer } | null {
  const p = vocab.product(product), r = vocab.region(region);
  if (!p || !r || (PRODUCTS.includes(product) && REGIONS.includes(region))) return null;
  const climb = (id: string, known: string[], parent: (id: string) => string | null | undefined, usual: string): string => { const up = known.includes(id) ? id : parent(id); return !up ? usual : known.includes(up) ? up : climb(up, known, parent, usual); };
  const other = climb(product, PRODUCTS, (id) => vocab.product(id)?.parent, "DISTILLATE"), whole = climb(region, REGIONS, (id) => vocab.region(id)?.parent, "US");
  const what = [other === product ? "" : inSentence(vocab.product(other)?.name ?? other), whole === region ? "" : (vocab.region(whole)?.name ?? whole)].filter(Boolean).join(", ");
  return {
    brief: `No scenario for ${other !== product ? inSentence(p.short) : r.short}.`,
    reason: other !== product ? `Scenarios follow gasoline, distillate, jet fuel and crude oil. They do not split out ${inSentence(p.name)}.` : `Scenarios work on whole regions, so there are no figures for ${r.name}.`,
    fix: { label: `Show ${what}`, patch: { ...(other !== product && { product: other }), ...(whole !== region && { region: whole }) } },
  };
}
