import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import { laterDate, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { FanChart } from "@/charts";
import { usePrefs } from "@/app/prefs";
import { Button, day, DataTable, delta, Empty, ErrorNote, inSentence, MethodNotes, num, Num, Panel, PanelGrid, Segmented, Select, shortDay, Skeleton, TextButton, useSize, withUnit, type Column } from "@/ui";
import { calendarTip, forFile, FRAME, Methods, Said, spread, Steps, tableHeight, type Method } from "./bits";
import { outwards, shortName, useNowcast, useSubject, type Fan, type FanPoint, type Subject, type Targets } from "./data";
import { focusOn, stepsBetween, versionOf } from "./facts";
import { PastForecasts } from "./PastForecasts";
import s from "./forecasts.module.css";

const SPANS = { "1": 52, "3": 156, "5": 260 } as const;
const weeksAhead = (h: number) => `${h} week${h === 1 ? "" : "s"}`;

/** The next 12 weeks of one series: the forecast, its ranges, what it rests on, and for a past date what happened. */
export function Outlook() {
  const subject = useSubject(), { product, region, at, asOf } = subject, set = useApp((a) => a.set), [measure, setMeasure] = useParam("measure", "stocks"), [span, setSpan] = useParam<keyof typeof SPANS>("back", "1"), [ahead, setAhead] = useParam("ahead", "4");
  const targets = useApi("/api/forecast/targets", undefined, { timeless: true }).data, query = useApi("/api/forecast/fan", { product, region, measure, weeks: SPANS[span], at }), { data, error } = query, stale = query.isPlaceholderData, nearest = useOffer(targets, subject, measure);
  if (error) return <ErrorNote error={error} onRetry={() => void query.refetch()} />;
  if (!data) return <Panel title="Outlook"><Skeleton rows={16} /></Panel>;
  const point = data.points.find((p) => String(p.horizon) === ahead) ?? data.points[1] ?? data.points[0];
  const choose = <Select small label="What to forecast" value={measure} onChange={(m) => setMeasure(m === "stocks" ? null : m)} options={measureOptions(targets, subject)} />;
  if (!data.available || !data.last || !point) {
    const later = data.name && laterDate(at, asOf, "W"), offer = !later && nearest;
    return (
      <Panel title="Outlook" tools={choose}>
        <Empty title={later ? "There is no forecast for this date" : "There is no forecast for this choice"} action={later ? <Button small onClick={() => set(later.patch)}>{later.label}</Button> : offer ? <Button small onClick={() => { set({ product: offer.product, region: offer.region }); setMeasure(offer.measure === "stocks" ? null : offer.measure); }}>Show {inSentence(offer.name)}</Button> : undefined}>{data.reason}</Empty>
      </Panel>
    );
  }
  // The figure and the sentence beside it speak of the same week, whichever row is chosen below.
  const main = data.points[1] ?? point;
  const tools = <>{choose}<Segmented small label="Years to draw" value={span} onChange={setSpan} options={[{ value: "1", label: "1 year" }, { value: "3", label: "3 years" }, { value: "5", label: "5 years" }]} /></>;
  return (
    <div className={s.page}>
      <Said stale={stale} label="The outlook" lead={<Num of={main.value} lead showUnit />} under={<>for the week ending {day(main.date)}</>} action={at && <Button small onClick={() => set({ at: null })}>Show the latest forecast</Button>}>
        <p>{data.summary}{came(main, data.unit ?? "")}</p>
        <p className={s.quiet}>{data.basis}</p>
      </Said>
      <PanelGrid columns="minmax(0, 1.75fr) minmax(466px, 1fr)">
        <Chart data={data} point={point} stale={stale} tools={tools} />
        <div className={s.side}>
          <Horizons data={data} point={point} stale={stale} onPick={(p) => setAhead(String(p.horizon) === "4" ? null : String(p.horizon))} />
          <Made data={data} point={point} stale={stale} />
        </div>
      </PanelGrid>
    </div>
  );
}

/** For a past date: what EIA reported for that week in the end. */
const came = ({ actual, low80, high80 }: FanPoint, unit: string) => (typeof actual !== "number" ? "" : ` EIA then reported ${withUnit(actual, unit)}, ${actual >= (low80 ?? -Infinity) && actual <= (high80 ?? Infinity) ? "inside" : "outside"} that range.`);

const SHORT: Record<string, string> = { product_supplied: "Implied demand" };
/** Every measure. One without a forecast for this market says so and cannot be chosen. */
function measureOptions(targets: Targets | undefined, { product, region }: Subject) {
  return Object.entries(targets?.measures ?? { stocks: "Closing stocks" }).map(([value, name]) => {
    const all = targets?.targets.filter((t) => t.measure === value && t.available) ?? [], here = all.some((t) => t.product === product && t.region === region);
    const where = here || !targets ? undefined : all.every((t) => t.product === "CRUDE") ? "crude oil only" : all.every((t) => t.region === "US") ? "US only" : "not here";
    return { value, label: SHORT[value] ?? name, hint: where, disabled: !here && !!targets };
  });
}

/** The nearest forecast that exists: the same measure if possible, for this market or for one that contains it. */
function useOffer(targets: Targets | undefined, { product, region }: Subject, measure: string) {
  const vocab = useVocab();
  return useMemo(() => {
    const places = outwards(vocab, product, region), known = targets?.targets.filter((t) => t.available) ?? [];
    for (const m of [measure, "stocks"]) for (const p of places) { const t = known.find((x) => x.measure === m && x.product === p.product && x.region === p.region); if (t) return t; }
    // Nothing is near, so the most traded product in the same place is the best offer.
    for (const p of places) { const t = known.find((x) => x.measure === "stocks" && x.product === "DISTILLATE" && x.region === p.region); if (t) return t; }
    return null;
  }, [vocab, targets, product, region, measure]);
}

/** What the middle line is. If a simple rule won the test, the chart says so. */
export function lineName(points: FanPoint[]): string {
  const models = new Set(points.map((p) => p.model)), rules = points.filter((p) => p.is_rule).length, only = [...models][0];
  if (models.size === 1 && only) return `${rules ? "Baseline" : "Model"}: ${inSentence(only)}`;
  return rules === points.length ? "Baselines: simple rules" : rules ? "Forecast: models and simple rules" : "Forecast: average of models";
}

function Chart({ data, point, stale, tools }: { data: Fan; point: FanPoint; stale: boolean; tools: React.ReactNode }) {
  const vocab = useVocab(), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined, unit = data.unit ?? "", { beyond, ...drawn } = useMemo(() => {
    const p = data.points, of = (f: (x: FanPoint) => number | null) => p.map(f);
    return {
      // The question is where the line goes and how sure that is, so the lines set the scale and not the usual range.
      ...focusOn([data.history?.values ?? [], data.normal?.values ?? [], data.outcome?.values ?? [], of((x) => x.low95), of((x) => x.high95)], data.normal_low?.values ?? [], data.normal_high?.values ?? []),
      name: lineName(p), history: data.history ?? { dates: [], values: [] }, forecast: { dates: p.map((x) => x.date), median: of((x) => x.value.value), low80: of((x) => x.low80), high80: of((x) => x.high80), low95: of((x) => x.low95), high95: of((x) => x.high95) },
      season: data.normal_low && data.normal_high ? { dates: data.normal_low.dates, low: data.normal_low.values, high: data.normal_high.values, name: "Five-year range" } : undefined,
      compare: data.normal ? [{ id: "normal", name: "Five-year average", dates: data.normal.dates, values: data.normal.values, colour: "--ink-2" as const, dash: true }] : [],
      outcome: data.outcome ? { dates: data.outcome.dates, values: data.outcome.values } : undefined,
    };
  }, [data]);
  const far = beyond.low !== null && beyond.high !== null ? `runs from ${num(beyond.low, unit)} to ${withUnit(beyond.high, unit)}, beyond this scale` : beyond.high !== null ? `reaches ${withUnit(beyond.high, unit)}, above this scale` : beyond.low !== null ? `falls to ${withUnit(beyond.low, unit)}, below this scale` : null;
  return (
    <Panel title={data.key ? shortName(vocab, data.key, data.name) : data.name} unit={unit} classes={["REPORTED", "FORECAST"]} stale={stale} tools={<>{tools}<MethodNotes small parts={[{ title: "How it works", lines: [data.method, data.intervals] }, { title: "Limits", lines: data.limitations }, { title: "Model", lines: [data.model_version] }]} /></>}
      source="EIA, BARREL's model" date={data.last?.period ? `reported to ${day(data.last.period)}` : undefined}
      footer={<div className={s.notes}><span>Source: EIA, BARREL's model</span>{data.live && data.model_version && data.trained_through && <span>Models trained {versionOf(data.model_version, zone)}, on reports to {day(data.trained_through)}</span>}<span>Dots mark the weeks with a forecast.</span>{far && <span>The five-year range {far}.</span>}</div>}>
      <FanChart label={`${data.name}, reported and forecast`} unit={unit} {...drawn} at={point.date} />
    </Panel>
  );
}

/** One row for each horizon. The chosen one fills the panels around it. */
function Horizons({ data, point, stale, onPick }: { data: Fan; point: FanPoint; stale: boolean; onPick: (p: FanPoint) => void }) {
  const unit = data.unit ?? "", set = useApp((a) => a.set), [, setTab] = useParam("tab", "next"), known = data.points.some((p) => typeof p.actual === "number");
  const columns = useMemo(() => spread<FanPoint>([
    { id: "ahead", header: "Ahead", width: 66, value: (p) => weeksAhead(p.horizon) }, { id: "date", header: "Week to", width: 58, align: "left", value: (p) => p.date, text: (p) => shortDay(p.date) },
    { id: "value", header: "Forecast", width: 60, unit, hideUnit: true, strong: true, value: (p) => p.value.value, lineage: (p) => p.value.ref }, { id: "change", header: "Change", about: "Against the last report", width: 54, unit, hideUnit: true, change: true, value: (p) => p.change },
    { id: "range", header: "80% range", width: 94, value: (p) => p.low80, text: (p) => `${num(p.low80, unit)} to ${num(p.high80, unit)}` },
    ...(known ? [{ id: "actual", header: "Reported", width: 62, unit, hideUnit: true, value: (p) => p.actual, text: (p) => (p.actual === null || p.actual === undefined ? "not yet" : num(p.actual, unit)) } satisfies Column<FanPoint>,
      { id: "error", header: "Miss", about: "The forecast minus the reported figure. A corner mark means that the figure was outside the 80% range.", width: 62, unit, hideUnit: true, value: (p) => (typeof p.actual === "number" && typeof p.value.value === "number" ? p.value.value - p.actual : null), text: (p) => (typeof p.actual === "number" ? delta((p.value.value ?? 0) - p.actual, unit) : ""), flag: (p) => typeof p.actual === "number" && (p.actual < (p.low80 ?? -Infinity) || p.actual > (p.high80 ?? Infinity)) } satisfies Column<FanPoint>]
      : [{ id: "normal", header: "5-yr avg", about: "The five-year average for the week", width: 57, unit, hideUnit: true, value: (p) => p.normal } satisfies Column<FanPoint>,
        { id: "miss", header: "Typical miss", about: "Average distance between forecast and outcome since 2022", width: 77, unit, hideUnit: true, value: (p) => p.average_miss } satisfies Column<FanPoint>]),
  ]), [unit, known]);
  return (
    <Panel title="Forecast by horizon" unit={unit} classes="FORECAST" stale={stale} hug note={`from the report to ${data.last?.period ? shortDay(data.last.period) : ""}`}
      footer={data.live && (data.measure === "stocks" || data.measure === "utilization") ? <FirstWeek data={data} onOpen={() => { set({ product: data.product, region: data.region }); setTab(null); }} /> : undefined}>
      <DataTable label="Forecast by horizon" columns={columns} fileColumns={forFile(columns, (p) => p.low80, (p) => p.high80, unit)} rows={data.points} rowKey={(p) => String(p.horizon)} selected={String(point.horizon)} onSelect={onPick} rowTip={(p) => p.verdict} />
    </Panel>
  );
}

/** The estimate for the next report knows more than this forecast, so the two differ. The screen says which is newer. */
function FirstWeek({ data, onOpen }: { data: Fan; onOpen: () => void }) {
  const row = useNowcast(null).data?.rows.find((r) => r.key === data.key), first = data.points[0];
  if (!row?.estimate || !first) return null;
  return <>The estimate for {shortDay(first.date)} is now {withUnit(row.estimate.value, data.unit ?? "")}. It also uses prices and weather from after the last report. <TextButton onClick={onOpen}>Open next EIA report</TextButton></>;
}

/** Pixels that a chart with its frame needs to be worth looking at. */
const CHART = 260;
/** Why the chosen forecast is what it is, how well its method did, and what the simple rules say. Where there is room, both stand below each other. */
function Made({ data, point, stale }: { data: Fan; point: FanPoint; stale: boolean }) {
  // BARREL works out drivers for the newest forecast only, and a simple rule has nothing behind it but the rule. The other methods explain both.
  const [wanted, setView] = useParam<"drivers" | "methods">("why", "drivers"), [box, room] = useSize<HTMLDivElement>(), caused = point.drivers.length > 0 && !point.is_rule, unit = data.unit ?? "", last = data.last?.value ?? 0;
  const steps = useMemo(() => stepsBetween({ name: `Reported for ${data.last?.period ? shortDay(data.last.period) : "the last week"}`, value: last }, point.drivers, { name: `Forecast for ${shortDay(point.date)}`, value: point.value.value ?? last }), [data, point, last]);
  const methods = useMemo((): Method[] => [{ id: "used", name: `In use: ${inSentence(point.model)}`, value: point.value.value, miss: point.average_miss, how: point.model_how, used: true }, ...point.rules.filter((r) => r.name !== point.model).map((r): Method => ({ id: r.id, name: r.name, value: r.value, miss: r.average_miss ?? null, how: r.how }))], [point]);
  // The verdict above the drivers takes three lines at most.
  const both = tableHeight(steps.length) + tableHeight(methods.length) + 2 * FRAME + 64, isRoomy = caused && room.height >= both, view = !caused ? "methods" : isRoomy ? "drivers" : wanted, title = `The forecast ${weeksAhead(point.horizon)} ahead`;
  const rules = <Methods label="What simple rules say" methods={methods} unit={unit} last={last} actual={point.actual} />, misses = "Misses are averages since 2022.", usual = point.rules.find((r) => r.id === "average_change")?.value;
  return (
    <div ref={box} className={s.made}>
      <Panel title={title} unit={unit} classes="FORECAST" stale={stale} hug={isRoomy}
        tools={caused && !isRoomy && <Segmented small label="What to show" value={view} onChange={setView} options={[{ value: "drivers", label: "Drivers" }, { value: "methods", label: "Simple rules" }]} />} footer={view === "drivers" ? "Links in past data, not causes." : `${misses}${data.live || point.is_rule ? "" : " BARREL works out drivers for the newest forecast only."}`}>
        <p className={s.verdict}>{point.verdict}</p>
        <div className={s.fill}>{view === "drivers" ? <Steps label={`What moves the forecast ${weeksAhead(point.horizon)} ahead`} steps={steps} unit={unit} tips={{ season: calendarTip(typeof usual === "number" ? usual - last : null, unit) }} /> : rules}</div>
      </Panel>
      {isRoomy && <Panel title="What simple rules say" unit={unit} classes="FORECAST" note={`${weeksAhead(point.horizon)} ahead`} stale={stale} hug={room.height >= both + CHART} footer={misses}>{rules}</Panel>}
      {isRoomy && room.height >= both + CHART && <PastForecasts data={data} horizon={point.horizon} />}
    </div>
  );
}
