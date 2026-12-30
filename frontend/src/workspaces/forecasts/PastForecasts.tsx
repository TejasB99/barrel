import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { LineChart, type LineSeries } from "@/charts";
import { Loaded, Panel } from "@/ui";
import { shortName, type Fan, type Validation } from "./data";

/** What was forecast for each week, and what EIA then reported. */
export function History({ data, name }: { data: Validation; name: string }) {
  const h = data.history, drawn = useMemo(() => {
    if (!h) return null;
    const line = (id: string, label: string, from: typeof h.actual, more: Partial<LineSeries>): LineSeries => ({ id, name: label, unit: h.unit, dates: from.dates, values: from.values, ...more });
    return { bands: [{ id: "range", name: "80% range", dates: h.low80.dates, low: h.low80.values, high: h.high80.values, colour: "--forecast" as const, opacity: 0.18 }], lines: [line("actual", "Reported", h.actual, { colour: "--current", data_class: "REPORTED", width: 1.75 }), line("forecast", "Forecast", h.forecast, { colour: "--forecast", data_class: "FORECAST", dash: false, width: 1.25 })] };
  }, [h]);
  return drawn && <LineChart label={`Past forecasts and outcomes, ${name}`} lines={drawn.lines} bands={drawn.bands} from={data.test_start} />;
}

/** The same beside the outlook, for the horizon that the reader chose. Only a tall window has room for it. */
export function PastForecasts({ data: { measure, product, region, key, name, unit }, horizon }: { data: Fan; horizon: number }) {
  const query = useApi("/api/forecast/validation", { measure, product, region, horizon }), called = shortName(useVocab(), key ?? "", name);
  return (
    <Panel title={`Past forecasts, ${horizon} week${horizon === 1 ? "" : "s"} ahead`} unit={unit ?? undefined} classes={["REPORTED", "FORECAST"]} stale={query.isPlaceholderData} footer="Source: EIA, BARREL's backtests. The week is the one that was forecast.">
      <Loaded query={query} rows={8}>{(d) => <History data={d} name={called} />}</Loaded>
    </Panel>
  );
}
