import type { UseQueryResult } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";
import type { ApiError } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useApp } from "@/app/store";
import type { Trouble } from "../data";
import { useClock } from "../hud/clock";
import type { Inputs, MapInputs } from "../inputs";

export interface Conditions {
  /** Null while an answer loads, where none was asked for, and where there can be none. */
  events: MapInputs["events"];
  weather: MapInputs["weather"];
  alerts: MapInputs["alerts"];
  /** Weather alerts are live, so a past date has none. */
  isLive: boolean;
  troubles: Trouble[];
}

/**
 * What is out of the ordinary on the date on screen. Each part loads by itself and never holds up the map. An answer for
 * another date is not shown: an event must not stand on the map before anybody knew of it.
 */
export function useConditions(inputs: Inputs | null, wants: { events: boolean; weather: boolean; alerts: boolean }): Conditions {
  const at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), freq = useApp((a) => a.freq), isMoving = useClock((c) => c.week !== null), isLive = at === null && asOf === null, on = inputs !== null;
  const events = useApi("/api/map/events", { at, freq: at ? freq : undefined }, { enabled: on && wants.events });
  const alerts = useApi("/api/signals/anomalies", { status: "active", at: at ?? undefined }, { enabled: on && wants.alerts });
  const weather = useApi("/api/map/weather", undefined, { enabled: on && wants.weather && isLive, timeless: true });
  const fresh = <T,>(q: UseQueryResult<T, ApiError>, wanted: boolean) => (wanted && q.data && !q.isPlaceholderData && !q.error ? q.data : null);
  const now = useMemo(() => ({ events: fresh(events, wants.events), weather: fresh(weather, wants.weather && isLive), alerts: fresh(alerts, wants.alerts)?.alerts ?? null }), [events, weather, alerts, wants.events, wants.weather, wants.alerts, isLive]);

  // While time runs the weeks go by faster than anybody could read a card, so these signs wait until it stops.
  useEffect(() => { inputs?.set(isMoving ? { events: null, weather: null, alerts: null } : now); }, [inputs, isMoving, now.events, now.weather, now.alerts]);
  useEffect(() => () => inputs?.set({ events: null, weather: null, alerts: null }), [inputs]);

  const asked: [string, UseQueryResult<unknown, ApiError>][] = [["Events", events], ["Unusual figures", alerts], ["Weather alerts", weather]];
  // A date without alerts at all, such as 1995, is no fault.
  const troubles = asked.flatMap(([what, q]) => (q.error && !(q.error.status >= 400 && q.error.status < 500) ? [{ what, error: q.error, retry: () => void q.refetch() }] : []));
  return { ...now, isLive, troubles };
}
