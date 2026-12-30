import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import { SeasonalChart, seasonOf, type SeasonData } from "@/charts";
import { Panel, period, Skeleton } from "@/ui";
import { parseRef } from "./lineage";
import { TEN_YEARS } from "./periods";
import type { Freq } from "./store";
import s from "./side.module.css";

/**
 * The history behind a reference. While it loads there is nothing to show, because the last answer belongs to another figure.
 * Call it as soon as the reference is known, and the chart is ready together with the words around it.
 */
export function useRefSeason(source: string): { season: SeasonData | undefined; at: string; missing: boolean } {
  const found = parseRef(source), ref = found?.kind === "series" || found?.kind === "balance" ? found : null, at = ref?.period ?? "", isSeries = ref?.kind === "series";
  const [freq = "M", product = "", region = "", line = ""] = (isSeries || !ref ? [] : ref.body.split(".")) as [Freq?, string?, string?, string?];
  const series = useApi("/api/seasonal", { key: ref?.body ?? "", at }, { enabled: isSeries }), balance = useApi("/api/balance", { product, region, freq, at, periods: TEN_YEARS[freq] }, { enabled: !!ref && !isSeries });
  const query = isSeries ? series : balance, known = query.data !== undefined && !query.isPlaceholderData;
  const own = useMemo(() => { const b = balance.data, row = b?.rows.find((r) => r.id === line); return b && row && seasonOf(b.periods, row.values, b.freq, row.unit, at); }, [balance.data, line, at]);
  const season = !known ? undefined : isSeries ? series.data : own;
  return { season, at, missing: !ref || !!query.error || (known && !season) };
}

/** This year against last year and the usual range. For the side panel. */
export function RefChart({ source }: { source: string }) {
  const { season, at, missing } = useRefSeason(source);
  if (missing) return null;
  if (!season) return <div className={s.chart}><Skeleton rows={7} /></div>;
  return <Panel hug className={s.chart} title="Through the year" unit={season.unit} source="EIA" date={period(at, season.freq)}><SeasonalChart label="This year, last year and the usual range" data={season} zero={season.unit === "days"} /></Panel>;
}
