import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { addDays } from "@/app/periods";
import { LineChart, type Band, type ChartEvent, type LineSeries } from "@/charts";
import { day, delta, inSentence, num, Panel, Segmented, Select } from "@/ui";
import type { Alert } from "./Anomalies";
import { Notes, Waiting } from "./bits";
import { useStale, type useSubject } from "./data";
import { firstWeek, spansOf, type Length } from "./facts";
import s from "./signals.module.css";

const LENGTHS: Length[] = [["2y", "2 years", 735], ["5y", "5 years", 1830]], GUTTER = 44;
type Answer = Schema<"AlertChart">;

type Subject = ReturnType<typeof useSubject>;

/** The figure on the chart: the one behind the alert, or any other that is watched in the same market. */
export function useFigure(alert: Alert | null, subject: Subject, ready: boolean) {
  const [picked, setPicked] = useParam("figure", "");
  // A combination has no figure of its own, so its largest driver stands for it.
  const lead = alert?.drivers[0], own = alert ? (lead ? { product: lead.product, region: lead.region, measure: lead.measure } : { product: alert.product, region: alert.region, measure: alert.measure }) : { product: subject.product, region: subject.region, measure: "stocks" };
  // The choice of another figure names its market, so it ends when the market changes.
  const market = `${own.product}.${own.region}.`, figure = picked.startsWith(market) ? picked.slice(market.length) : "", ask = { ...own, measure: figure || own.measure }, query = useApi("/api/signals/anomalies/chart", { ...ask, at: subject.at }, { enabled: !!alert || ready }), { data: d } = query;
  const stale = useStale(query, [subject.at, subject.asOf, ask.product, ask.region, ask.measure].join("|"));
  return { query, stale, data: query.error ? undefined : d, choose: (measure: string) => setPicked(measure === own.measure ? null : market + measure) };
}
export type Figure = ReturnType<typeof useFigure>;

/** The figure against its normal band, and below it the distance from normal with the levels that start and end an alert. */
export function AlertChart({ figure: { query, stale, data: d, choose }, subject }: { figure: Figure; subject: Subject }) {
  const [span, setSpan] = useParam("years", "2y"), vocab = useVocab(), { value, from, options } = spansOf(d?.dates, LENGTHS, span);
  const view = useMemo(() => d && drawn(d), [d]);
  const place = d && `${vocab.product(d.product)?.short ?? d.product}, ${vocab.region(d.region)?.short ?? d.region}`, title = d ? `${d.label}: ${inSentence(place!)}` : "Figure against normal";
  return (
    <Panel className={s.high} title={title} unit={d?.unit} classes={d?.data_class} stale={stale} source="EIA" date={d && `Week ending ${day(d.dates.at(-1)!)}`} footer={d?.note ? <Notes><span>{d.note}</span></Notes> : undefined}
      tools={<>
        {d && <Select small label="Figure" prefix="Figure" value={d.measure} onChange={choose} options={d.measures.map((m) => ({ value: m.id, label: m.label, hint: m.alert ? "alert" : m.score === null ? "" : delta(m.score, "", 1) }))} />}
        {options.length > 1 && <Segmented small label="Time span" value={value} onChange={setSpan} options={options} />}
      </>}>
      {!d || !view ? <Waiting rows={8} request={query} /> : (
        <>
          <LineChart label={title} lines={view.lines} bands={view.bands} events={view.events} from={from} at={d.dates.at(-1) === subject.latest ? null : d.dates.at(-1)} onPickDate={subject.pickWeek} link="signals-alert" gutter={GUTTER} />
          <p className={s.chartNote}>Distance from normal, in units of the usual spread. An alert starts outside the wide band ({num(d.enter, "", 0)}) and ends inside the narrow one ({num(d.exit, "", 0)}).</p>
          <LineChart label={`${title}, distance from normal`} height={86} legend={false} dates={false} gutter={GUTTER} scale={sizeScale(d, from)} lines={view.size} bands={view.limits} from={from} onPickDate={subject.pickWeek} link="signals-alert" />
        </>
      )}
    </Panel>
  );
}

/** The same distance above and below normal, so the bands sit in the middle. */
function sizeScale(d: Answer, from: string | undefined): [number, number] {
  const most = Math.max(0, ...d.z.filter((v, i): v is number => v !== null && (!from || d.dates[i]! >= from)).map(Math.abs)), limit = [5, 6, 10, 20, 30, 50, 60, 100].find((x) => x >= most) ?? 500;
  return [-limit, limit];
}

/** What to draw. An alert covers the weeks from the one before it, so an alert of one week has some width. */
function drawn(d: Answer) {
  const flat = (v: number) => d.dates.map(() => v);
  return {
    lines: [{ id: "value", name: d.label, unit: d.unit, dates: d.dates, values: d.value, colour: "--current", width: 2 }, { id: "normal", name: "Normal, the middle of comparable weeks", unit: d.unit, dates: d.dates, values: d.median, colour: "--ink-3", dash: true, width: 1.25 }] as LineSeries[],
    bands: [{ id: "range", name: "Lowest to highest comparable week", dates: d.dates, low: d.low, high: d.high }] as Band[],
    events: d.alerts.map((a): ChartEvent => ({ date: addDays(firstWeek(a), -7), end: a.last, label: a.weeks >= 4 ? `${a.weeks} weeks` : "" })),
    size: [{ id: "size", name: "Distance from normal", unit: "", dates: d.dates, values: d.z, colour: "--ink-2", width: 1.25, digits: 1 }] as LineSeries[],
    limits: [{ id: "enter", name: "An alert starts outside", dates: d.dates, low: flat(-d.enter), high: flat(d.enter), opacity: 0.1 }, { id: "exit", name: "An alert ends inside", dates: d.dates, low: flat(-d.exit), high: flat(d.exit), opacity: 0.12 }] as Band[],
  };
}
