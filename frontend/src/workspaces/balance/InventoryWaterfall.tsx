import { useMemo } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { Waterfall, type WaterfallStep } from "@/charts";
import { delta, ErrorNote, num, Panel, period, Skeleton } from "@/ui";
import type { Question } from "./data";
import { stepsAhead, type NextMonth, type Steps } from "./forward";

interface Props { /** The balance on screen. */ asked: Question; /** The one that is on its way. */ next: Question; name: string; /** Which side of a comparison this is about, in few words. */ place?: string; /** The month after the last report that the top bar names, in forecast mode. */ ahead: NextMonth | null; stale: boolean; selected: string | null; onPick: (line: string) => void }

/** Opening stocks, everything that came in and went out, and closing stocks. */
export function InventoryWaterfall({ asked, next, name, place, ahead, stale, selected, onPick }: Props) {
  const query = useApi("/api/balance/waterfall", asked, { enabled: !ahead }), held = useLabel(query, { name, place, freq: asked.freq }), { error } = query;
  useApi("/api/balance/waterfall", next, { enabled: !ahead });         // ready when the balance arrives
  // A month ahead is worked out here from the balance that the table shows, so it never waits for an answer.
  const data = useMemo((): Steps | undefined => (ahead ? stepsAhead(ahead) : query.data), [ahead, query.data]), shown = ahead ? { name, place, freq: asked.freq } : held;
  const steps = useMemo(() => data?.steps.map((x): WaterfallStep => ({
    id: x.id, label: x.label, value: x.value, type: x.type,
    details: x.type === "total" ? [{ name: "Stocks", value: x.value, unit: "MMbbl" }] : [{ name: (x.value ?? 0) < 0 ? "Taken out" : "Added", text: num(x.value === null ? null : Math.abs(x.value), "MMbbl"), unit: "MMbbl" }, { name: "Daily rate", text: delta(x.rate_kbd, "kb/d"), unit: "kb/d" }],
  })), [data]);
  const when = data && period(data.at, shown.freq);
  return (
    <Panel title="From opening to closing stocks" unit="MMbbl" classes={!ahead ? "DERIVED" : ahead.isForecast ? "FORECAST" : "ESTIMATED"} note={shown.place ?? when} stale={stale || (!ahead && query.isPlaceholderData)}
      source={ahead ? "BARREL's forward balance" : "EIA"} date={when}>
      {error && !ahead ? <ErrorNote error={error} onRetry={() => void query.refetch()} /> : !steps ? <Skeleton rows={6} />
        : <Waterfall label={`How ${shown.name} stocks ${ahead ? "go" : "went"} from opening to closing`} unit="MMbbl" smallest={0.005} steps={steps} selected={selected} onPick={onPick} />}
    </Panel>
  );
}
