import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef } from "react";
import { post, type ApiError, type Schema } from "@/api/client";
import { knowsMore, useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { bodyOf, readBlend, withBlend, type Blend, type Body, type Kind } from "./blend";
import { LEVELS, type Level } from "./limits";
import { anchorOf, askFor, findArea, isInRegion } from "./place";
import { inYear, openingDay, stepTurn, today, yearOf } from "./when";

export type RuleMap = Schema<"SpecMapResponse">;
export type Area = RuleMap["areas"][number];
export type LimitClass = RuleMap["classes"][number];
export type Year = Schema<"SpecCalendarResponse">;
export type YearRow = Year["areas"][number];
export type Bar = YearRow["bars"][number];
export type Grades = Schema<"SpecFragmentationResponse">;
export type RegionGrades = Grades["regions"][number];
export type AreaRules = Schema<"SpecAreaResponse">;
export type Delivery = Schema<"SpecBlendResponse">;
export type Changes = Schema<"SpecChangesResponse">;
export type Source = Schema<"SpecSource">;

export const useRuleMap = (day: string, level: Level, enabled = true) => useApi("/api/specs/map", { date: day, level }, { enabled });
export const useYear = (year: number, enabled = true) => useApi("/api/specs/calendar", { year }, { enabled });
export const useGrades = (year: number, level: Level, enabled = true) => useApi("/api/specs/fragmentation", { year, level }, { enabled });
export const useAreaRules = (id: string | undefined, day: string, level: Level) => useApi("/api/specs/area/{id}", { date: day, level }, { params: { id: id ?? "" }, enabled: !!id });
/** Types, grades and the days that the rules cover. */
export const useChoices = () => useApi("/api/specs/options", undefined, { names: true, timeless: true });
/** The same day a year earlier against the day on screen. */
export const useChanges = (day: string, level: Level, enabled: boolean) => useApi("/api/specs/changes", { first: inYear(day, yearOf(day) - 1), last: day, level }, { enabled });

/** May this blend go there on this day? The question is a body, so it cannot be a plain read. */
export function useDelivery(body: Body | null) {
  const asOf = useApp((a) => a.asOf);
  return useQuery<Delivery, ApiError>({
    queryKey: ["/api/specs/compatibility", asOf, body], queryFn: ({ signal }) => post("/api/specs/compatibility", body!, signal, { as_of: asOf ?? undefined }), enabled: body !== null, gcTime: 120_000,
    placeholderData: (held, by) => (knowsMore(by?.queryKey[1] as string | null | undefined, asOf) ? undefined : held),
  });
}

/**
 * The day on screen. It is the date that every screen shares, so a past month in the top bar shows the rules of that month.
 * Rules reach further than figures: a day ahead stays on this screen, because no other one has anything to show for it.
 */
export function useDay() {
  const at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), set = useApp((a) => a.set), now = asOf ?? today();
  useEffect(() => () => {
    const { workspace, at, mode, set } = useApp.getState();
    if (workspace !== "specs" && mode !== "forecast" && at && at > today()) set({ at: null });
  }, []);
  return { day: at ?? openingDay(now), now, setDay: useCallback((day: string) => set({ at: day }), [set]) };
}

export function useLevel(): [Level, (level: Level) => void] {
  const [text, set] = useParam("level", "terminal");
  return [LEVELS.find((l) => l.value === text)?.value ?? "terminal", set];
}

/**
 * The area on screen, and one way to change it. The region that every screen shares follows it, and a new region in the
 * top bar brings its own market. Both always name the same place.
 */
export function useArea(areas: readonly Area[] | undefined) {
  const wanted = useApp((a) => a.params.area ?? ""), region = useApp((a) => a.region), vocab = useVocab();
  const known = useRef<Record<string, string | undefined>>({}), area = areas && findArea(areas, wanted, region, known.current[wanted]);
  if (area && area.id === wanted) known.current[wanted] = anchorOf(area);

  const choose = useCallback((next: Pick<Area, "id" | "padd" | "state">) => {
    const { region, params, set } = useApp.getState(), states = vocab.region(region)?.states;
    set({ params: { ...params, area: next.id }, ...(!isInRegion(next, region, states) && { region: next.padd }) });
  }, [vocab]);

  const before = useRef({ wanted, region });
  useEffect(() => {
    const old = before.current;
    before.current = { wanted, region };
    if (!wanted || !area || !vocab.regions.length || isInRegion(area, region, vocab.region(region)?.states)) return;
    const { set, params: { area: _, ...rest } } = useApp.getState();
    // The two disagree. If the region is the news, the reader chose it in the top bar, and it brings its own market.
    // Otherwise a link named an area of another region, and the area is what the reader asked for.
    set(old.region !== region && old.wanted === wanted ? { params: rest } : { region: area.padd });
  }, [wanted, region, area, vocab]);

  return { area, ask: area && askFor(area, wanted), choose };
}

const NO_KINDS: Kind[] = [];
/** The reader's own blend, in the address bar. */
export function useBlend() {
  const kinds = useChoices().data?.types ?? NO_KINDS, params = useApp((a) => a.params);
  const blend = useMemo(() => readBlend(params, kinds), [params, kinds]);
  const change = useCallback((next: Blend) => { const { params, set } = useApp.getState(); set({ params: withBlend(params, next, kinds) }); }, [kinds]);
  return { blend, change, kinds, isReady: kinds.length > 0 };
}

export function useBlendBody(blend: Blend, isReady: boolean, area: string | undefined, date: string, level: Level): Body | null {
  return useMemo(() => (isReady && area ? bodyOf(blend, { area, date, level }) : null), [blend, isReady, area, date, level]);
}

/** Steps to the day on which a limit changes next, or changed last. */
export const useTurns = (map: RuleMap | undefined, day: string, setDay: (day: string) => void, range: { first: string; last: string }) =>
  useCallback((step: 1 | -1) => {
    // The changes on file are those of one year. Until the ones of another year arrive, a step would go wrong.
    if (!map || yearOf(map.date) !== yearOf(day)) return;
    const next = stepTurn(map.turns, day, step);
    setDay(next < range.first ? range.first : next > range.last ? range.last : next);
  }, [map, day, setDay, range.first, range.last]);
