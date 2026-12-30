import { useCallback, useEffect, useRef } from "react";
import { useApi, useRun } from "@/api/hooks";
import { SNAPSHOT } from "@/api/snapshot";
import { helpFor } from "@/app/freshness";
import { useMeta, useVocab } from "@/app/meta";
import { usePrefs } from "@/app/prefs";
import { useApp } from "@/app/store";
import { useNow } from "@/app/useNow";
import { day, moment, month } from "@/ui";
import { seriesName } from "./facts";

/** The time zone that the reader chose for clock times. */
export const useZone = () => (usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined);

/** The date of a moment, in the reader's time zone. Late in the evening in Houston it is tomorrow already for a server. */
export const dayOf = (iso: string, zone?: string) => (iso.length === 10 ? day(iso) : moment(iso, zone, true).replace(/^\w+ ([^,]+),.*$/, "$1"));

/** How far the figures reach, and when the next weekly report comes. The top bar counts the hours. `isLate` is true once a report is out that this copy does not have. */
export function useNews() {
  const { data } = useMeta(), now = useNow(), zone = useZone(), isPast = useApp((a) => a.asOf !== null);
  const weekly = data?.releases.find((r) => r.freq === "W"), monthly = data?.releases.find((r) => r.freq === "M");
  const late = isPast ? undefined : [weekly, monthly].find((r) => r && Date.parse(r.next_release_at) <= now);
  const reach = data?.reference_set ? `Only a small reference set is on screen: EIA figures for ${data.reference_set}. It is not current.` : weekly && monthly ? `Weekly figures to ${day(weekly.period)} and monthly to ${month(monthly.period)}.` : "";
  const next = !weekly || isPast ? "" : late ? `The ${late.name} of ${moment(late.next_release_at, zone)} is out.` : `Next weekly report: ${moment(weekly.next_release_at, zone)}.`;
  return { reach, next, isLate: !!late, isOffline: !!data?.offline, help: data ? helpFor(data) : "" };
}

/** The refresh of the data: what it does now, or how the last one ended. A saved copy of BARREL has no server and cannot refresh. */
export function useRefresh() {
  const query = useApi("/api/data/refresh", undefined, { timeless: true, enabled: !SNAPSHOT }), start = useRun("/api/data/refresh");
  const running = !!query.data?.running, again = useRef(query.refetch);
  useEffect(() => { again.current = query.refetch; });
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => void again.current(), 2000);
    return () => clearInterval(timer);
  }, [running]);
  return { status: query.data, error: start.error, isStarting: start.isPending, start: () => start.mutate(undefined as never, { onSettled: () => void query.refetch() }), forget: start.reset };
}

/** Names of measures, products and regions, for the id of a series. */
export function useSeriesName(): (key: string) => string {
  const vocab = useVocab(), components = useMeta().data?.components;
  return useCallback((key) => seriesName(key, { component: (id) => components?.[id], product: (id) => vocab.product(id)?.name, region: (id) => vocab.region(id)?.short }), [vocab, components]);
}
