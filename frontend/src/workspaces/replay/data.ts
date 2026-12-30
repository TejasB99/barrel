import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useApi, useLabel } from "@/api/hooks";
import type { Vocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp, type Shared as AppState } from "@/app/store";
import { runClock, stopClock, useClock } from "@/map/hud/clock";
import { caseAt, frameAt, isInside, movePeriod, moveWeek, openingDate, ownPeriod, periodOf, sharedDate, within, yearFrom, type EventCard, type EventMove, type Frames, type Period, type Shared } from "./time";

/** Every documented event. To choose a period is not a part of the replay, so the list does not follow the date on screen. */
export const useLibrary = () => useApi("/api/events", { limit: 500 }, { timeless: true });

/** Blind mode is nothing but the shared "as of" date: with one, no screen of BARREL shows a later figure. */
export const useBlind = () => useApp((a) => a.asOf !== null);

/** The event or the weeks that both tabs are about. The address names them. */
export function useSubject() {
  const library = useLibrary(), [id] = useParam("event", ""), [from] = useParam("from", ""), [to] = useParam("to", ""), { data } = library;
  const isMove = id.startsWith("move:"), wanted = id || (from ? "" : data?.cases[0] ?? "");
  const event = useMemo(() => (isMove ? null : data?.events.find((e) => e.id === wanted || e.code === wanted) ?? null), [data, isMove, wanted]);
  // The library also says which week is the newest, so no weeks are asked for before it is here.
  const period = useMemo(() => (data ? within(isMove ? movePeriod(id) : from && to ? ownPeriod(from, to) : event && periodOf(event), data.last_week) : null), [isMove, id, from, to, event, data]);
  return {
    library, event, period,
    /** What an autopsy can take apart: an event of the library or a large move. */
    id: isMove ? id : event?.id ?? null, move: isMove ? id : null,
    isLost: !!data && !!id && !event && !(isMove && moveWeek(id)),
  };
}
export type Subject = ReturnType<typeof useSubject>;

// Choices. Each one sets the event, the market and the date together, so no figure of the old choice stands under the new name.

const without = (params: Record<string, string>, ...names: string[]) => Object.fromEntries(Object.entries(params).filter(([k]) => !names.includes(k)));
/**
 * An autopsy is hindsight: it knows all that is known today, whatever date the replay had. The rest of the screen stands
 * at the last week before the event, so the balance above tells of the market that the event met, and not of today's.
 */
export const eveOf = (period: Period | null): Shared => ({ at: period?.open ?? null, asOf: null });
/** A replay is blind unless the reader has just looked at one with hindsight. */
const staysBlind = ({ at, asOf }: Pick<AppState, "at" | "asOf">) => asOf !== null || at === null;

/** The market that an event is about: its first product and region that BARREL knows. */
export function ownMarket(event: Pick<EventCard, "products" | "regions">, vocab: Vocab): { product: string; region: string } | null {
  const product = event.products.find((p) => vocab.product(p)?.weekly_regions.length), region = event.regions.find((r) => vocab.region(r));
  return product && region ? { product, region } : null;
}

export function chooseEvent(event: EventCard, vocab: Vocab, isAutopsy: boolean): void {
  const now = useApp.getState(), period = periodOf(event), isBlind = staysBlind(now), own = ownMarket(event, vocab), product = event.products.includes(now.product) ? undefined : own?.product, region = own?.region;
  now.set({
    // A blind replay must not say in the address either how the event ended.
    params: { ...without(now.params, "event", "from", "to", "step", "line", "chart"), event: isBlind && !isAutopsy ? event.code : event.id },
    ...(product ? { product } : {}), ...(region ? { region } : {}), ...(isAutopsy ? eveOf(period) : period ? openingDate(period.open, isBlind) : {}),
  });
}

export function chooseMove(move: EventMove, isAutopsy: boolean): void {
  const now = useApp.getState(), isBlind = staysBlind(now);
  now.set({
    params: { ...without(now.params, "event", "from", "to", "step", "line", "chart"), event: move.id },
    product: move.product, region: move.region, ...(isAutopsy ? eveOf(movePeriod(move.id)) : openingDate(move.base, isBlind)),
  });
}

export function chooseWeeks(from: string, to: string): void {
  const now = useApp.getState();
  now.set({ params: { ...without(now.params, "event", "from", "to"), from, to }, ...openingDate(from, staysBlind(now)) });
}

/**
 * Bring the shared date and the weeks of the replay together. A replay opens blind in the last week before its event. A
 * date that the reader set on another screen or in the top bar goes before that: the replay then goes to its weeks.
 */
export function useArrival({ period, library: { data } }: Pick<Subject, "period" | "library">): void {
  const at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), hasArrived = useRef(false);
  useEffect(() => {
    const { set, params, product } = useApp.getState(), isFirst = !hasArrived.current, date = at ?? asOf;
    if (!period) return;
    if (isInside(period, { at, asOf })) { hasArrived.current = true; return; }
    if (isFirst && (date === null || params.event || params.from)) return set(openingDate(period.open, staysBlind({ at, asOf })));
    // "Latest" or "Back to today": the last week of these, with hindsight.
    if (date === null) return set({ at: period.end, asOf: null });
    const known = isFirst ? caseAt(data?.events ?? [], product, { at, asOf }) : null;
    set({ params: { ...without(params, "event", "from", "to"), ...(known ? { event: asOf ? known.code : known.id } : yearFrom(date, data?.last_week)) } });
  }, [period, at, asOf, data]);
}

// Frames

/** The weeks of the replay. A new product or period starts empty, and so does the change to blind mode: what is on screen then knows too much. */
export function useFrames(period: Period | null, isBlind: boolean, enabled: boolean) {
  const product = useApp((a) => a.product), mode = isBlind ? ("blind" as const) : ("research" as const);
  const query = useApi("/api/replay/frames", { product, mode, start: period?.start, end: period?.end }, { enabled: enabled && !!period, timeless: true });
  const wanted = `${product} ${period?.start} ${period?.end}`, shown = useLabel(query, wanted), { data, error } = query;
  const frames = data && !error && shown === wanted && (data.mode === mode || !isBlind) ? data : null;
  return { query, frames, stale: query.isPlaceholderData };
}

// Time

/** Weeks of history in one second. A week needs time to be read. */
export const SPEEDS = [1, 2, 4, 8] as const;
/** Steps in quick succession count as one move: the rest of the application follows when the reader stops. */
const REST_MS = 450;
/** While time runs, the rest of the application follows this often, and only when it has nothing left to load. */
const FOLLOW_MS = 1500;

/**
 * One clock for the map, the chart, the figures and the news: `useClock` of the map, counted in weeks of the frames. The
 * shared date follows it. In blind mode the way back is immediate, so nothing on screen ever knows more than the week shown.
 */
export function useTime(frames: Frames | null, isBlind: boolean, open: number) {
  const client = useQueryClient(), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), playing = useClock((c) => c.playing);
  const last = frames ? frames.dates.length - 1 : 0, week = useClock((c) => (c.week === null ? null : Math.floor(c.week + 1e-6))), i = frames && week !== null ? Math.min(week, last) : null;
  const [speed, setSpeed] = useState<number>(2), pace = useRef(speed), timer = useRef(0), mine = useRef<string | null>(null), seen = useRef<Frames | null>(null);
  pace.current = speed;

  const share = useCallback((n: number) => {
    if (!frames) return;
    const next = sharedDate(frames, n, isBlind), { set, context, closeContext, ...now } = useApp.getState();
    mine.current = `${next.at} ${next.asOf}`;
    if (now.at === next.at && now.asOf === next.asOf) return;
    // The origin of a figure stays open while the reader moves on, but not when the replay goes back to before it existed.
    if (isBlind && (now.asOf === null || next.asOf! < now.asOf) && (context?.kind === "lineage" || context?.kind === "calculation")) closeContext();
    set(next);
  }, [frames, isBlind]);

  /** Stand still at a week. */
  const go = useCallback((to: number, wait = 0) => {
    if (!frames) return;
    const n = Math.max(0, Math.min(frames.dates.length - 1, Math.round(to))), now = useApp.getState().asOf;
    clearTimeout(timer.current);
    useClock.setState({ week: n, playing: false, held: true });
    if (!wait || (isBlind && (now === null || frames.released[n]! < now))) share(n);
    else timer.current = window.setTimeout(() => share(n), wait);
  }, [frames, isBlind, share]);
  const step = useCallback((by: number) => { const now = useClock.getState().week; if (now !== null) go(Math.floor(now + 1e-6) + by, REST_MS); }, [go]);
  const toggle = useCallback(() => {
    const { week: now, playing: runs } = useClock.getState();
    if (!frames || now === null) return;
    if (runs) return go(Math.floor(now));
    if (now >= frames.dates.length - 1) go(open);
    clearTimeout(timer.current);
    useClock.setState((c) => ({ week: c.week, playing: true, held: false }));
  }, [frames, go, open]);

  useEffect(() => {
    if (!frames) { stopClock(); seen.current = null; return; }
    // The shared date changed here a moment ago. Any other change comes from outside, for example from the top bar.
    if (seen.current === frames && mine.current === `${at} ${asOf}`) return;
    // The date on which a replay opens is a guess until its weeks are here. After a holiday the report comes out a day later, and the week before would show.
    const isNew = seen.current !== frames, first = openingDate(frames.dates[open]!, isBlind), opens = isNew && at === first.at && asOf === first.asOf;
    seen.current = frames;
    go(opens ? open : frameAt(frames, { at, asOf }));
  }, [frames, at, asOf, go, open, isBlind]);

  const latest = useRef(go);
  useEffect(() => { latest.current = go; });
  useEffect(() => (playing && last ? runClock(last, () => latest.current(last), () => pace.current) : undefined), [playing, last]);
  useEffect(() => {
    if (!playing) return;
    const follow = window.setInterval(() => { const now = useClock.getState().week; if (now !== null && !client.isFetching()) share(Math.floor(now)); }, FOLLOW_MS);
    return () => clearInterval(follow);
  }, [playing, client, share]);
  useEffect(() => () => { clearTimeout(timer.current); stopClock(); }, []);

  return { i, last, playing, speed, setSpeed, go, step, toggle, drag: useCallback((to: number) => go(to, REST_MS), [go]) };
}
export type Time = ReturnType<typeof useTime>;
