import { useMemo, type ReactNode } from "react";
import type { Schema } from "@/api/client";
import { useVocab } from "@/app/meta";
import { BarChart } from "@/charts";
import { atStart, cx, DataTable, day, delta, dimmed, inSentence, moment, num, Num, Panel, shortDay, withUnit, type Column } from "@/ui";
import type { Figure } from "./AlertChart";
import type { Alert } from "./Anomalies";
import { Notes, SmallTable, Waiting, type Request, type SmallColumn } from "./bits";
import { sizeInWords } from "./Distance";
import { compared, firstWeek } from "./facts";
import s from "./signals.module.css";

/** The alerts that are on now. They also carry what is known about the method. */
type Now = Request & { data: Schema<"AlertsResponse"> | undefined };

const LINES: SmallColumn<Alert["contributors"][number]>[] = [
  { label: "Line", value: (c) => c.label },
  { label: "Now", unit: "kb/d", value: (c) => c.value, show: (c) => <Num value={c.value} unit="kb/d" lineage={null} /> },
  { label: "Normal", unit: "kb/d", value: (c) => c.normal },
  { label: "Effect on stocks", unit: "kb/d", tip: "How much more (or less) stock builds each day than normal because of this line", value: (c) => c.effect, show: (c) => delta(c.effect, "kb/d") },
];
const DRIVERS: SmallColumn<Alert["drivers"][number]>[] = [
  { label: "Figure", value: (x) => x.label },
  { label: "Size, up to 6", tip: "Distance from normal in units of the usual spread. The model counts it up to 6", value: (x) => x.z, show: (x) => delta(x.z, "", 1) },
  { label: "Share", unit: "%", tip: "How much less unusual the week would be with this figure at normal, as a share of all such effects", value: (x) => x.share, show: (x) => withUnit(x.share, "%", 0) },
];

/** Why one alert was raised, how sure BARREL is, what else moved, and when the same figure stood out before. Arithmetic only: no cause is claimed. */
export function Reason({ alert: a, now, figure, tools, onPickDate }: { alert: Alert; now: Now; figure: Figure; tools?: ReactNode; onPickDate: (date: string) => void }) {
  const answer = now.data, vocab = useVocab();
  if (now.error || !answer) return <Panel title="Why it was raised" tools={tools}><Waiting rows={8} request={now} /></Panel>;
  return (
    <Panel className={s.long} title="Why it was raised" file={`Alert on ${inSentence(a.measure_label)}, ${inSentence(vocab.product(a.product)?.short ?? "several products")}, ${vocab.region(a.region)?.short ?? atStart(a.region.toLowerCase())}, from ${day(firstWeek(a))}`} classes={a.kind === "combination" ? "ESTIMATED" : "DERIVED"} tools={tools} source="EIA" date={`Week ending ${day(answer.at)}`} footer={<Notes><span>{answer.limitations[0]}</span></Notes>}>
      <div className={cx(s.whole, "fades")}>
        <div className={cx(s.reason, s.spaced)}>
          <p className={s.headline}>{a.headline}</p>
          <dl>
            <dt>Raised</dt><dd>{moment(a.detected_at, undefined, true)}, for the week ending {day(a.start)}</dd>
            <dt>Compared with</dt><dd>{a.compared_with}</dd>
            <dt>Size</dt><dd>{sizeInWords(a)}</dd>
            <dt>Confidence</dt><dd><b>{atStart(a.confidence)}.</b> {a.confidence_reason}</dd>
            {a.rarity !== null && <><dt>How rare</dt><dd>{a.rarity === 0 ? "No earlier week was" : `${a.rarity < 0.05 ? "Fewer than 0.1%" : withUnit(a.rarity, "%")} of earlier weeks were at least`} this far from normal</dd></>}
          </dl>
          {a.contributors.length > 0 && <SmallTable name="Balance lines behind it, four-week averages" caption="Balance lines behind it, four-week averages in kb/d" columns={LINES} rows={a.contributors} />}
          {a.drivers.length > 0 && <SmallTable name="Figures that set the week apart" columns={DRIVERS} rows={a.drivers} />}
          {a.contributors.length > 0 && <p className={s.small}>{answer.lines_note}</p>}
        </div>
        <div className={dimmed(figure.stale)}><Spans which="Other" figure={figure} except={a.id} onPickDate={onPickDate} /></div>
      </div>
    </Panel>
  );
}

type Measure = Schema<"AlertMeasure">;
type Past = Schema<"AlertSpan">;
/** The stock change is a change in itself, so it carries a sign. */
const written = (m: Measure, v: number | null) => (m.id === "change_4w" ? delta : num)(v, m.unit);
const tooYoung = (m: Measure) => (m.normal === null ? "There are fewer than three earlier years to say what is normal" : undefined);
const SPANS: Column<Past>[] = [
  { id: "start", header: "Week ending", width: 100, grow: 1, value: (a) => a.start, text: (a) => day(a.start) }, { id: "way", header: "Against normal", width: 96, align: "left", value: (a) => (a.direction === "high" ? "High" : "Low") },
  { id: "weeks", header: "Weeks", width: 56, digits: 0, value: (a) => a.weeks, tip: (a) => (firstWeek(a) === a.start ? undefined : `Counted from the week ending ${day(firstWeek(a))}, when the new level began`) }, { id: "peak", header: "Peak size", width: 76, digits: 1, change: true, value: (a) => a.peak_score, rank: (a) => (a.peak_score === null ? null : Math.abs(a.peak_score)) },
];
/** When the figure on the chart raised an alert, how long each one lasted, and how large it became. */
function Spans({ which, figure: { data: d }, except, onPickDate }: { which: "Earlier" | "Other"; figure: Figure; except?: string; onPickDate: (date: string) => void }) {
  const vocab = useVocab(), rows = useMemo(() => d?.alerts.filter((a) => a.id !== except) ?? [], [d, except]);
  if (!d) return null;
  const title = `${which} alerts on ${inSentence(vocab.product(d.product)?.short ?? "")} ${inSentence(d.label.split(",")[0]!)}, since ${d.dates[0]!.slice(0, 4)}`;
  return (
    <>
      <h3 className={s.between}>{title}</h3>
      <DataTable label={title} columns={SPANS} rows={rows} rowKey={(a) => a.id} sortable onSelect={(a) => onPickDate(a.start)} rowTip={() => "Go to this week on every screen"} empty="There have been none." />
    </>
  );
}

/** A market without an alert: every figure that is watched, how far each one is from raising one, and the alerts that the chosen one had before. */
export function Ordinary({ figure, market, tools, onPickDate }: { figure: Figure; market: string; tools?: ReactNode; onPickDate: (date: string) => void }) {
  const { query, data, stale, choose } = figure;
  const columns = useMemo((): Column<Measure>[] => [
    { id: "figure", header: "Figure", width: 130, grow: 1, value: (m) => m.label },
    { id: "value", header: "Now", width: 60, value: (m) => m.value, text: (m) => written(m, m.value) }, { id: "normal", header: "Normal", about: "The middle of the comparable weeks in the last five years", width: 60, value: (m) => m.normal, text: (m) => compared(written(m, m.normal)), tip: tooYoung },
    { id: "unit", header: "Unit", width: 50, align: "left", value: (m) => m.unit }, { id: "size", header: "Size", about: "Distance from normal in units of the usual spread", width: 50, digits: 1, change: true, value: (m) => m.score, text: (m) => compared(delta(m.score, "", 1)), tip: tooYoung },
  ], []);
  return (
    <Panel className={s.long} title="Figures watched here" classes={data && ["REPORTED", "DERIVED"]} note={market} stale={stale} tools={tools} source="EIA" date={data && `Week ending ${day(data.dates.at(-1)!)}`} footer={data && <Notes><span>An alert starts at a size of {num(data.enter, "", 0)}, if the figure is also outside its five-year range.</span></Notes>}>
      {!data ? <Waiting rows={6} request={query} /> : (
        <div className={cx(s.whole, "fades")}>
          <DataTable label={`Figures watched, ${market}`} columns={columns} rows={data.measures} rowKey={(m) => m.id} selected={data.measure} onSelect={(m) => choose(m.id)} />
          <Spans which="Earlier" figure={figure} onPickDate={onPickDate} />
        </div>
      )}
    </Panel>
  );
}

type Threshold = Schema<"AlertsResponse">["quality"]["thresholds"][number];
const THRESHOLDS: SmallColumn<Threshold>[] = [
  { label: "Starts at", value: (t) => t.enter, show: (t) => `${num(t.enter, "", 1)}${t.used ? " (used)" : ""}` }, { label: "Ends below", value: (t) => t.exit, show: (t) => num(t.exit, "", 1) },
  { label: "Alerts a year", value: (t) => t.alerts_per_year, show: (t) => num(t.alerts_per_year, "", 0) }, { label: "Middle length", unit: "weeks", value: (t) => t.median_weeks, show: (t) => `${num(t.median_weeks, "", 0)} weeks` },
  { label: "Last one week", unit: "%", value: (t) => t.one_week_share, show: (t) => withUnit(t.one_week_share, "%", 0) },
];
/** What the rule costs in alerts, and how much the answer would change with another threshold or another refit. */
export function Quality({ now, tools }: { now: Now; tools?: ReactNode }) {
  const answer = now.data;
  if (now.error || !answer) return <Panel title="How reliable alerts are" tools={tools}><Waiting rows={8} request={now} /></Panel>;
  const { quality: q, models } = answer, years = Object.keys(q.by_year), agree = models.map((m) => m.refit_agreement).filter((x): x is number => x !== null);
  return (
    <Panel className={s.high} title="How reliable alerts are" classes="DERIVED" note={`since ${q.start.slice(0, 4)}`} tools={tools} source="EIA" date={`Week ending ${day(answer.at)}`} footer={<Notes><span>{answer.limitations[4]}</span></Notes>}>
      <div className={cx(s.whole, s.stack, "fades")}><div className={cx(s.reason, s.spaced)}>
        <p>{q.sentence}</p>
        <SmallTable name="What another threshold would give" columns={THRESHOLDS} rows={q.thresholds} strong={(t) => t.used} />
        {agree.length > 0 && <p>Unusual combinations come from a model that is refitted every year. From one refit to the next its ranking of weeks agrees {withUnit(Math.min(...agree) * 100, "%", 0)} to {withUnit(Math.max(...agree) * 100, "%", 0)}, by region.</p>}
        <h3 className={s.caption}>Alerts raised in each year, {years.at(-1)} up to {shortDay(answer.at)}</h3>
      </div>
      <BarChart label="Alerts raised in each year" unit="alerts" categories={years} series={[{ id: "alerts", name: "Alerts", colour: "--mag-3", values: years.map((y) => q.by_year[y] ?? null) }]} /></div>
    </Panel>
  );
}
