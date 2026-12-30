import { useMemo } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { useApp } from "@/app/store";
import { keyOf, withHubs, yearBefore } from "./facts";

/** Every region for the product on screen, with its tightness score and a year of stocks. Each part shows as soon as it is there. */
export function useRegions() {
  const product = useApp((a) => a.product), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf);
  const query = useApi("/api/regions", { product, at }), key = [product, at, asOf].join("|"), { data } = query, isFresh = !!data && !query.isPlaceholderData;
  // Crude has a hub and a reserve that belong beside the regions. The map asks for the same answer, so this costs nothing.
  const tanks = useApi("/api/map/gauges", { product, at }, { enabled: product === "CRUDE" }), gauges = product === "CRUDE" && !tanks.isPlaceholderData && tanks.data?.period === data?.weekly_period ? tanks.data : undefined;
  const rows = useMemo(() => withHubs(data?.regions.filter((r) => r.stocks && r.stocks.value !== null) ?? [], isFresh ? gauges : undefined), [data, isFresh, gauges]);
  const board = useApi("/api/signals/tightness/board", { at: at ?? undefined }), scores = board.isPlaceholderData ? undefined : board.data;
  const keys = useMemo(() => (isFresh ? rows.flatMap((r) => keyOf(r.stocks?.ref) ?? []) : []), [isFresh, rows]), week = data?.weekly_period;
  const year = useApi("/api/series", { keys: keys.join(","), start: week && yearBefore(week), end: week }, { enabled: isFresh && keys.length > 0 }), lines = year.isPlaceholderData ? undefined : year.data?.lines;
  // A column that is missing says why. A date without scores, such as 2005, is no fault.
  const failed = ([["The tightness scores", board], ["The lines of a year", year]] as const).find(([, q]) => q.error && (q.error.status < 400 || q.error.status >= 500));
  const lost = failed ? { what: failed[0], message: failed[1].error!.message, retry: () => void failed[1].refetch() } : null;
  return { query, rows, shown: useLabel(query, product), isStale: useLabel(query, key) !== key, scores, lines, lost };
}

/** What the latest report changed, most unusual first, and everything else in the morning brief. */
export const useBrief = () => useApi("/api/brief", { at: useApp((a) => a.at) });
