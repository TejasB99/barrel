import { useMemo } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { latestPeriod, useMeta, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { addDays, daysBetween } from "@/app/periods";
import { useApp } from "@/app/store";
import { LineChart, type LineSeries } from "@/charts";
import { Loaded, num, Panel, Segmented, withUnit } from "@/ui";
import type { NowcastHistory, NowcastRow } from "./data";
import { asChanges, percent, splitByRange, type Track } from "./facts";
import s from "./forecasts.module.css";

const SPANS = { "1": 52, "2": 104, "5": 260 } as const;
const track = (h: NowcastHistory): Track => ({ dates: h.actual!.dates, actual: h.actual!.values, estimate: h.estimate!.values, low: h.low80!.values, high: h.high80!.values });

/** Every estimate of the last years beside the figure that EIA then published. */
export function PastEstimates({ row, at }: { row: NowcastRow; at: string | null }) {
  const [span, setSpan] = useParam<keyof typeof SPANS>("span", "1"), [view, setView] = useParam<"change" | "level">("draw", "change");
  const latest = latestPeriod(useMeta().data, "W"), set = useApp((a) => a.set), measure = row.measure === "utilization" ? "utilization" : "stocks";
  // A past report needs enough years before today to reach it, and a few weeks after it. One week more than the chart draws gives the first change.
  const back = at && latest ? Math.max(0, Math.round(daysBetween(at, latest) / 7)) : 0, weeks = Math.min(700, SPANS[span] + back + 1);
  const query = useApi("/api/nowcast/history", { product: row.product, region: row.region, measure, weeks }), name = useLabel(query, `${row.short_name}, ${useVocab().region(row.region)?.short ?? row.region_name}`);
  return (
    <Panel title="Past estimates" unit={row.unit} classes={["ESTIMATED", "REPORTED"]} note={name} stale={query.isPlaceholderData} source="EIA, BARREL's model" date={query.data?.actual?.dates.length ? "backtest: estimates worked out later with the data of that time" : undefined}
      tools={<>
        <Segmented small label="What to draw" value={view} onChange={setView} options={[{ value: "change", label: "Change" }, { value: "level", label: "Level" }]} />
        <Segmented small label="Years to draw" value={span} onChange={setSpan} options={[{ value: "1", label: "1 year" }, { value: "2", label: "2 years" }, { value: "5", label: "5 years" }]} />
      </>}>
      <Loaded query={query} rows={7}>{(h) => <Drawn h={h} view={view} at={at} weeks={SPANS[span]} to={at && back > 13 ? addDays(at, 91) : undefined} name={name} onPick={(d) => set({ at: addDays(d, -7), freq: "W" })} />}</Loaded>
    </Panel>
  );
}

function Drawn({ h, view, at, weeks, to, name, onPick }: { h: NowcastHistory; view: "change" | "level"; at: string | null; weeks: number; to?: string; name: string; onPick: (date: string) => void }) {
  const unit = h.unit ?? "", last = at ?? h.actual?.dates.at(-1), drawn = useMemo(() => {
    const t = view === "change" ? asChanges(track(h)) : track(h), { outside, others } = splitByRange(t), line = (id: string, label: string, values: (number | null)[], more: Partial<LineSeries>): LineSeries => ({ id, name: label, unit, dates: t.dates, values, ...more });
    const published = { part: "Published", points: true, data_class: "REPORTED" as const };
    return { bands: [{ id: "range", name: "80% range", dates: t.dates, low: t.low, high: t.high, colour: "--forecast" as const, opacity: 0.2 }], lines: [
      line("estimate", "Estimate", t.estimate, { colour: "--forecast", data_class: "ESTIMATED", dash: false, width: 1.25 }), line("others", "Published", others, { colour: "--current", ...published }), line("outside", "Published, outside the range", outside, { colour: "--ink-1", ...published }),
    ] };
  }, [h, view, unit]);
  const test = h.scores.find((x) => x.period === "test");
  return (
    <>
      {test && <p className={s.line}>Since 2022: <b>{num(test.reports, "", 0)}</b> reports, typical miss <b>{withUnit(test.average_miss, unit === "%" ? "points" : unit, 2)}</b> against <b>{num(test.rule_miss, unit, 2)}</b> for the best simple rule, right direction <b>{percent(test.right_way)}</b>, 80% range held <b>{percent(test.cover80)}</b>.</p>}
      <LineChart label={`Estimates and published figures, ${name}, ${view === "change" ? "change on the week" : "level"}`} lines={drawn.lines} bands={drawn.bands} at={at} from={last && addDays(last, -7 * (weeks - 1))} to={to} zero={view === "change"} onPickDate={onPick} />
    </>
  );
}
