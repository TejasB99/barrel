import { useMemo } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { inPlace, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { cx, DataTable, day, delta, ErrorNote, inSentence, Loaded, MethodNotes, num, Panel, PanelGrid, Segmented, Select, Skeleton, useSize, type Column, type Tone } from "@/ui";
import { FRAME, Said, spread, tableHeight } from "./bits";
import { outwards, shortName, useSubject, type Subject, type Validation, type ValidationRow } from "./data";
import { LEVEL, percent } from "./facts";
import { History } from "./PastForecasts";
import s from "./forecasts.module.css";

const AHEAD = ["1", "4", "8", "12"] as const;
type Ahead = (typeof AHEAD)[number];
const weeks = (h: string | number) => `${h} week${String(h) === "1" ? "" : "s"}`;

interface Figure { label: string; about: string; value: (r: ValidationRow) => number | null; text: (r: ValidationRow) => string; tone?: (r: ValidationRow) => Tone | undefined }
/** A small loss must not read as no difference, so a gain below one percent keeps a decimal. */
const gained = (v: number | null) => (v === null ? "n/a" : `${delta(v, "%", v !== 0 && Math.abs(v) < 1 ? 1 : 0)}%`);
/** "No change" points nowhere, so it has no direction to be right about. */
const pointed = (v: number | null) => (v === null ? "n/a" : percent(v));
/** Teal is better than the best simple rule, by more than luck would explain. Red is worse than the rule. A difference that the server calls "about the same" has no colour. */
const isWorse = (gain: number | null) => (gain ?? 0) <= -LEVEL;
const against = (r: ValidationRow): Tone | undefined => (isWorse(r.gain_pct) ? "low" : r.clear ? "high" : undefined);
const FIGURES: Record<string, Figure> = {
  gain: { label: "Gain on the best simple rule", about: "How much smaller the typical miss is than that of the best simple rule", value: (r) => r.gain_pct, text: (r) => gained(r.gain_pct), tone: against },
  miss: { label: "Typical miss (MAE)", about: "Mean absolute error: the average distance between forecast and outcome", value: (r) => r.average_miss, text: (r) => num(r.average_miss, r.unit), tone: against },
  rmse: { label: "Root mean square error (RMSE)", about: "Like the typical miss, but large misses count more", value: (r) => r.rmse, text: (r) => num(r.rmse, r.unit) },
  bias: { label: "Mean error", about: "Above zero, the forecasts were too high on average", value: (r) => r.bias, text: (r) => delta(r.bias, r.unit) },
  way: { label: "Right direction", about: "How often the forecast rise or fall was the one that came", value: (r) => r.direction, text: (r) => pointed(r.direction) },
  held80: { label: "80% range held", about: "How often the outcome was inside the 80% range. It should be about 80%.", value: (r) => r.cover80, text: (r) => percent(r.cover80) },
  held95: { label: "95% range held", about: "How often the outcome was inside the 95% range. It should be about 95%.", value: (r) => r.cover95, text: (r) => percent(r.cover95) },
};

/** How wrong the forecasts have been, beside every simple rule. Everything here is a backtest. */
export function Accuracy() {
  const subject = useSubject(), [measure, setMeasure] = useParam("measure", "stocks"), [ahead, setAhead] = useParam<Ahead>("ahead", "4"), set = useApp((a) => a.set), targets = useApi("/api/forecast/targets", undefined, { timeless: true }).data;
  const query = useApi("/api/forecast/validation", { measure }), { data, error } = query, stale = query.isPlaceholderData, series = useSeries(data, subject), vocab = useVocab(), product = vocab.product(subject.product), region = vocab.region(subject.region);
  if (error) return <ErrorNote error={error} onRetry={() => void query.refetch()} />;
  if (!data || !series) return <Panel title="Accuracy"><Skeleton rows={18} /></Panel>;
  const pick = (r: ValidationRow) => { set({ product: r.product, region: r.region }); setAhead(String(r.horizon) as Ahead); };
  return (
    <div className={s.page}>
      <Said stale={stale} label="How good the forecasts are">
        <p>{data.summary} {helps(data)}</p>
        <p className={s.quiet}>Backtests from {day(data.test_start)} to {day(data.test_end)}. Models had seen only earlier reports, and {data.choose_years[0]} to {data.choose_years.at(-1)} decided which one to use. {data.note}
          {product && region && (series.product !== product.id || series.region !== region.id) && ` BARREL does not forecast ${inSentence(data.measure_name)} of ${inSentence(product.short)} ${inPlace(region)}, so the nearest series is marked: ${inSentence(shortName(vocab, series.key, series.name))}.`}</p>
      </Said>
      <PanelGrid columns="minmax(0, 1.1fr) minmax(0, 1fr)">
        <Matrix data={data} stale={stale} series={series} ahead={ahead} onPick={pick}
          choose={<Select small label="What was forecast" value={measure} onChange={(m) => setMeasure(m === "stocks" ? null : m)} options={Object.entries(targets?.measures ?? { [data.measure]: data.measure_name }).map(([value, label]) => ({ value, label }))} />} />
        <div className={s.side}>
          <Scoreboard data={data} stale={stale} ahead={ahead} setAhead={(h) => setAhead(h)} />
          <OneSeries series={series} measure={data.measure} ahead={ahead} />
        </div>
      </PanelGrid>
    </div>
  );
}

/** The series for the market on screen, or the nearest one that was tested. */
function useSeries(data: Validation | undefined, { product, region }: Subject): ValidationRow | undefined {
  const vocab = useVocab();
  return useMemo(() => {
    for (const p of outwards(vocab, product, region)) { const row = data?.rows.find((r) => r.product === p.product && r.region === p.region); if (row) return row; }
    return data?.rows.find((r) => r.product === product) ?? data?.rows[0];
  }, [vocab, data, product, region]);
}

/** Where the models help and where they do not, from the averages on this screen. */
function helps({ by_horizon, rows }: Validation): string {
  const lost = rows.filter((r) => (r.gain_pct ?? 0) < 0), close = lost.filter((r) => !isWorse(r.gain_pct)).length, name = (r: ValidationRow) => `${inSentence(r.name)}, ${weeks(r.horizon)} ahead`;
  const gains = by_horizon.map((g, i) => `${delta(g.gain_pct, "%", 0)}% at ${i ? g.id : weeks(g.id)}`), list = gains.length > 1 ? `${gains.slice(0, -1).join(", ")} and ${gains.at(-1)}` : gains[0];
  return `Average gain: ${list}.${lost.length ? ` A simple rule was closer in ${lost.length} test${lost.length === 1 ? "" : "s"}${lost.length <= 2 ? `: ${lost.map(name).join("; ")}` : ""}${close ? `, ${close === lost.length ? "but" : `in ${close} of them`} by less than ${LEVEL}%` : ""}.` : ""}`;
}

interface Series { key: string; name: string; product: string; region: string; at: Map<string, ValidationRow> }
interface Group { id: string; section: string; name: string; of: Validation["by_horizon"][number] }

function Matrix({ data, stale, series, ahead, onPick, choose }: { data: Validation; stale: boolean; series: ValidationRow; ahead: string; onPick: (r: ValidationRow) => void; choose: React.ReactNode }) {
  const [figure, setFigure] = useParam("figure", "gain"), [wanted, setView] = useParam<"series" | "averages">("rows", "series"), [box, room] = useSize<HTMLDivElement>(), vocab = useVocab(), hover = useApp((a) => a.hover), f = FIGURES[figure] ?? FIGURES.gain!;
  const rows = useMemo(() => {
    const all = new Map<string, Series>();
    for (const r of data.rows) { const own = all.get(r.key) ?? { key: r.key, name: vocab.region(r.region)?.name ?? r.region, product: vocab.product(r.product)?.short ?? r.product, region: r.region, at: new Map() }; own.at.set(String(r.horizon), r); all.set(r.key, own); }
    return [...all.values()];
  }, [data, vocab]);
  const columns = useMemo((): Column<Series>[] => [
    { id: "name", header: "Region", width: 236, value: (r) => r.name },
    ...AHEAD.map((h): Column<Series> => ({ id: h, header: weeks(h), width: 84, grow: 1, about: `${f.label}, ${weeks(h)} ahead`, value: (r) => { const x = r.at.get(h); return x && f.value(x); }, text: (r) => { const x = r.at.get(h); return x ? f.text(x) : "n/a"; }, tone: (r) => { const x = r.at.get(h); return x && f.tone?.(x); }, flag: (r) => !!r.at.get(h)?.is_rule, tip: (r) => r.at.get(h)?.verdict, onOpen: (r) => { const x = r.at.get(h); if (x) onPick(x); }, canOpen: (r) => r.at.has(h) })),
  ], [f, onPick]);
  const groups = useMemo((): Group[] => [...data.by_horizon.map((of) => ({ id: `h${of.id}`, section: "Horizon", name: of.name, of })), ...data.by_product.map((of) => ({ id: of.id, section: "Product", name: of.name, of })), ...data.by_region.map((of) => ({ id: of.id, section: "Region", name: of.name, of }))], [data]);
  const averages = useMemo(() => spread<Group>([
    { id: "name", header: "Average over", width: 150, value: (g) => (g.section === "Product" ? vocab.product(g.of.id)?.short : g.section === "Region" ? vocab.region(g.of.id)?.short : undefined) ?? g.name, tip: (g) => g.name }, { id: "n", header: "Tests", width: 48, value: (g) => g.of.forecasts, digits: 0 },
    { id: "gain", header: "Gain", about: FIGURES.gain!.about, width: 54, value: (g) => g.of.gain_pct, text: (g) => gained(g.of.gain_pct), tone: (g) => (isWorse(g.of.gain_pct) ? "low" : undefined) },
    { id: "better", header: "Beat rule", about: "Tests in which BARREL was closer than the best simple rule", width: 68, value: (g) => g.of.better, digits: 0 }, { id: "clear", header: "Clearly", about: "By more than luck would explain", width: 58, value: (g) => g.of.clearly_better, digits: 0 }, { id: "rules", header: "Rule in use", about: "Forecasts for which BARREL uses a simple rule", width: 74, value: (g) => g.of.rules_in_use, digits: 0 },
    { id: "way", header: "Right way", about: FIGURES.way!.about, width: 70, value: (g) => g.of.direction, text: (g) => pointed(g.of.direction) }, { id: "held80", header: "80% held", about: FIGURES.held80!.about, width: 66, value: (g) => g.of.cover80, text: (g) => percent(g.of.cover80) }, { id: "held95", header: "95% held", about: FIGURES.held95!.about, width: 66, value: (g) => g.of.cover95, text: (g) => percent(g.of.cover95) },
  ]), [vocab]);
  // The heading of the first panel can take two lines, and so can its footer.
  const isRoomy = room.height >= tableHeight(rows.length) + tableHeight(groups.length) + 2 * FRAME + 44, view = isRoomy ? "series" : wanted;
  const means = <DataTable label="Averages by horizon, product and region" columns={averages} rows={groups} rowKey={(g) => `${g.section}/${g.id}`} sectionOf={(g) => g.section} />, gain = `Gain: ${inSentence(FIGURES.gain!.about)}.`;
  return (
    <div ref={box} className={s.made}>
      <Panel title={view === "series" ? f.label : "Averages by horizon, product and region"} classes="DERIVED" note={data.measure_name} stale={stale} hug={isRoomy} source="BARREL's backtests on EIA data" date={`${data.rows.length} tests`}
        tools={<>
          {choose}
          {view === "series" && <Select small label="Figure" value={figure} onChange={(v) => setFigure(v === "gain" ? null : v)} options={Object.entries(FIGURES).map(([value, x]) => ({ value, label: x.label }))} />}
          {!isRoomy && <Segmented small label="Rows" value={view} onChange={setView} options={[{ value: "series", label: "Every series" }, { value: "averages", label: "Averages" }]} />}
          <MethodNotes small parts={[{ title: "How it works", lines: [data.method, data.intervals] }, { title: "Limits", lines: data.limitations }, { title: `What the models learn from (${data.features.length} inputs)`, lines: [`${data.features.join("; ")}.`] }]} />
        </>}
        footer={<div className={s.notes}>{view === "series" ? <>{f.tone && <><span>Teal: better than the best simple rule, and unlikely to be luck.</span><span>Red: a simple rule was better.</span></>}<span>Corner mark: BARREL uses a simple rule here.</span></> : <span>{gain}</span>}</div>}>
        {view === "series" ? <DataTable label={f.label} columns={columns} rows={rows} rowKey={(r) => r.key} sectionOf={(r) => r.product} selectedCell={{ row: series.key, column: ahead }} follow selected={series.key} onHover={(r) => hover(r?.region ?? null)} /> : means}
      </Panel>
      {isRoomy && <Panel title="Averages by horizon, product and region" classes="DERIVED" note={data.measure_name} stale={stale} source="BARREL's backtests on EIA data" footer={gain}>{means}</Panel>}
    </div>
  );
}

type Score = Validation["scoreboard"][number];
/** Every model and simple rule on the same series, best first. */
function Scoreboard({ data, stale, ahead, setAhead }: { data: Validation; stale: boolean; ahead: Ahead; setAhead: (h: Ahead) => void }) {
  const rows = useMemo(() => data.scoreboard.filter((x) => String(x.horizon) === ahead).sort((a, b) => (a.relative_miss ?? 9) - (b.relative_miss ?? 9)), [data, ahead]), most = Math.max(...rows.map((r) => r.relative_miss ?? 0), 1);
  const columns = useMemo((): Column<Score>[] => [
    { id: "name", header: "Method", width: 172, grow: 1, value: (r) => r.name, cell: (r) => <><span className={cx(s.name, r.best && s.best)}>{r.name}</span>{r.best && <span className={s.tag}>lowest</span>}</> }, { id: "kind", header: "Kind", width: 76, align: "left", value: (r) => (r.is_rule ? "simple rule" : "model") },
    { id: "miss", header: "Miss, best rule = 100", about: "The typical miss of each method, against that of the simple rule that was hardest to beat since 2022", width: 168, grow: 2, value: (r) => r.relative_miss && 100 * r.relative_miss, cell: (r) => <span className={s.bar}><span><i style={{ width: `${((r.relative_miss ?? 0) / most) * 100}%`, background: `var(${r.best ? "--mag-4" : r.is_rule ? "--ink-3" : "--line-2"})` }} /><u style={{ left: `${100 / most}%` }} /></span><b>{num(r.relative_miss && 100 * r.relative_miss, "", 0)}</b></span> },
    { id: "wins", header: "Best in", about: "Series in which this method had the lowest miss", width: 66, value: (r) => r.wins, text: (r) => `${r.wins} of ${r.series}` },
  ], [most]);
  return (
    <Panel title="Every method on every series" classes="DERIVED" note={data.measure_name} stale={stale} hug tools={<Segmented small label="Weeks ahead" value={ahead} onChange={setAhead} options={AHEAD.map((h) => ({ value: h, label: h === "1" ? "1 week" : h }))} />}>
      <div className={s.table}><DataTable label={`Every method, ${weeks(ahead)} ahead`} columns={columns} rows={rows} rowKey={(r) => r.id} rowTip={(r) => (r.series < data.rows.length / 4 ? `Tested on ${r.series} series only.` : undefined)} /></div>
    </Panel>
  );
}

type ModelScore = Validation["models"][number];
/** Pixels that a chart needs to be read. */
const CHART = 165;
/** One series: every method with all of its errors, and its forecasts beside what happened. Where there is no room for both, a switch shows one of them. */
function OneSeries({ series, measure, ahead }: { series: ValidationRow; measure: string; ahead: Ahead }) {
  const vocab = useVocab(), [wanted, setView] = useParam<"methods" | "history">("one", "methods"), [box, room] = useSize<HTMLDivElement>(), query = useApi("/api/forecast/validation", { measure, product: series.product, region: series.region, horizon: Number(ahead) });
  const shown = useLabel(query, { name: shortName(vocab, series.key, series.name), unit: series.unit, ahead });
  const methods = query.data?.models.filter((m) => m.period === "test" && String(m.horizon) === shown.ahead).length ?? 11, isRoomy = room.height >= tableHeight(methods) + CHART + 2 * FRAME, view = isRoomy ? "methods" : wanted;
  const title = `${shown.name}, ${weeks(shown.ahead)} ahead`, stale = query.isPlaceholderData, past = "Source: EIA, BARREL's backtests. The week is the one that was forecast.";
  return (
    <div ref={box} className={s.made}>
      <Panel title={title} unit={shown.unit} classes={view === "history" ? ["REPORTED", "FORECAST"] : "DERIVED"} stale={stale} hug={isRoomy} footer={view === "history" ? past : "Mean error above zero: the forecasts were too high."}
        tools={!isRoomy && <Segmented small label="What to show" value={view} onChange={setView} options={[{ value: "methods", label: "Every method" }, { value: "history", label: "Past forecasts" }]} />}>
        <Loaded query={query} rows={9}>{(d) => (view === "history" ? <History data={d} name={shown.name} /> : <Methods data={d} unit={shown.unit} ahead={shown.ahead} />)}</Loaded>
      </Panel>
      {isRoomy && <Panel title={`Past forecasts, ${weeks(shown.ahead)} ahead`} unit={shown.unit} classes={["REPORTED", "FORECAST"]} note={shown.name} stale={stale} footer={past}>{query.data && <History data={query.data} name={shown.name} />}</Panel>}
    </div>
  );
}

function Methods({ data, unit, ahead }: { data: Validation; unit: string; ahead: string }) {
  const rows = useMemo(() => data.models.filter((m) => m.period === "test" && String(m.horizon) === ahead).sort((a, b) => (a.average_miss ?? Infinity) - (b.average_miss ?? Infinity)), [data, ahead]), used = data.rows.find((r) => String(r.horizon) === ahead)?.model;
  const columns = useMemo(() => spread<ModelScore>([
    { id: "name", header: "Method", width: 196, grow: 2, value: (m) => m.name, cell: (m) => <><span className={cx(s.name, m.name === used && s.best)}>{m.name}</span>{m.name === used ? <span className={s.tag}>in use</span> : m === rows[0] ? <span className={s.tag}>lowest</span> : null}</> },
    { id: "miss", header: "Typical miss", about: FIGURES.miss!.about, unit, hideUnit: true, width: 78, value: (m) => m.average_miss }, { id: "rmse", header: "RMSE", about: FIGURES.rmse!.about, unit, hideUnit: true, width: 52, value: (m) => m.rmse }, { id: "bias", header: "Mean error", about: FIGURES.bias!.about, unit, hideUnit: true, width: 72, value: (m) => m.bias, text: (m) => delta(m.bias, unit) },
    { id: "way", header: "Right way", about: FIGURES.way!.about, width: 68, value: (m) => m.direction, text: (m) => pointed(m.direction) }, { id: "held80", header: "80% held", about: FIGURES.held80!.about, width: 64, value: (m) => m.cover80, text: (m) => percent(m.cover80) }, { id: "held95", header: "95% held", about: FIGURES.held95!.about, width: 64, value: (m) => m.cover95, text: (m) => percent(m.cover95) },
  ]), [rows, used, unit]);
  return <DataTable label={`Every method, ${weeks(ahead)} ahead`} columns={columns} rows={rows} rowKey={(m) => m.id} rowTip={(m) => m.how} />;
}
