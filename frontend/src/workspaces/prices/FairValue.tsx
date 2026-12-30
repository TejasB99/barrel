import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { BarChart, LineChart, type LineSeries } from "@/charts";
import { Button, cx, DataTable, day, delta, Delta, Empty, ErrorNote, Num, num, Panel, PanelGrid, Segmented, shortDay, Skeleton, useSize, type Choice, type Column } from "@/ui";
import { spreadSum, usePriceDay } from "./data";
import s from "./fair.module.css";

type Answer = Schema<"FairValueResponse">;
type Now = Schema<"FairValueNow">;
type Model = Schema<"FairValueModel">;
type Effect = Schema<"FairValueEffect">;
type Gap = Schema<"FairValueGapTest">;
/** The spread on the board that this model estimates. */
const SPREAD = "ULSD_NYH_USGC";
/** With an estimate there is always a verdict, and a history behind it. */
type Full = Answer & { verdict: NonNullable<Answer["verdict"]>; history: NonNullable<Answer["history"]> };

/** What the ULSD spread between New York and the Gulf Coast has usually been in conditions like these, and how far to trust that. */
export function FairValue() {
  const at = usePriceDay(), set = useApp((a) => a.set), query = useApi("/api/prices/fair-value", { at }), { data, error } = query, stale = query.isPlaceholderData;
  if (error) return <Panel title="Fair value"><ErrorNote error={error} onRetry={() => void query.refetch()} /></Panel>;
  if (!data) return <Panel title="Fair value"><Skeleton rows={16} /></Panel>;
  if (!data.available || !data.verdict || !data.history) return <Panel title="Fair value"><Empty title="There is no estimate for this date" action={at && <Button small onClick={() => set({ at: null })}>Show the latest estimate</Button>}>{data.reason}</Empty></Panel>;
  const full = data as Full;
  return (
    <div className={s.page}>
      <section className={cx(s.verdict, stale && s.waiting)} aria-label="Does the model work?">
        <h2>{full.verdict.headline}</h2>
        <p>{full.verdict.points[0]}</p>
        {full.stale && <p className={s.warning}>The models were fitted on older data. To fit them again, run <code>{full.update_command}</code></p>}
      </section>
      <PanelGrid columns="minmax(0, 1.45fr) minmax(0, 1fr)" rows="minmax(0, 1.18fr) minmax(0, 1fr)">
        <History data={full} stale={stale} />
        <Drivers data={full} stale={stale} />
        <div className={s.pair}><Errors data={full} stale={stale} /><Years data={full} stale={stale} /></div>
        <Trust data={full} stale={stale} />
      </PanelGrid>
    </div>
  );
}

const SPANS = { "3": 156, all: Infinity } as const;

function History({ data, stale }: { data: Full; stale: boolean }) {
  const [span, setSpan] = useParam<keyof typeof SPANS>("span", "3"), [what, setWhat] = useParam<"spread" | "gap">("draw", "spread"), { history: h, now, unit, spread } = data;
  // The last spread is a sum of two prices. Each opens its own source. Without a last spread there is nothing to ask.
  const at = usePriceDay(), legs = useApi("/api/prices/detail", { id: SPREAD, at }, { enabled: typeof now?.last?.value === "number" }).data, sum = legs && legs.row.date === now?.last?.period ? spreadSum(legs) : undefined;
  const view = useMemo(() => {
    const cut = <T,>(v: T[]) => v.slice(-Math.min(SPANS[span], v.length)), dates = cut(h.dates), line = (id: string, name: string, values: (number | null)[], more: Partial<LineSeries>): LineSeries => ({ id, name, unit, dates, values: cut(values), ...more });
    return what === "gap"
      ? { lines: [line("residual", "Spread minus fair value", h.residual, { data_class: "ESTIMATED", dash: false, colour: "--current", width: 1.5 })], bands: [] }
      : { lines: [line("actual", "Spread, weekly average", h.actual, { data_class: "DERIVED", colour: "--current", width: 1.75 }), line("fair", "Fair value", h.fair, { data_class: "ESTIMATED", colour: "--ink-1", width: 1.5 })], bands: h.low80.some((v) => v !== null) ? [{ id: "range", name: "80% range", dates, low: cut(h.low80), high: cut(h.high80) }] : [] };
  }, [h, unit, span, what]);
  return (
    <Panel title={what === "gap" ? "Gap to fair value" : `${spread} against fair value`} unit={unit} classes={["DERIVED", "ESTIMATED"]} stale={stale} source="EIA, NOAA, BARREL's model" date={now ? `report for the week to ${day(now.report_week)}` : undefined}
      footer="Each estimate used only what was public on the day of that week's report."
      tools={<>
        <Segmented small label="What to draw" value={what} onChange={setWhat} options={[{ value: "spread", label: "Spread" }, { value: "gap", label: "Gap", tip: "The spread minus fair value, week by week" }]} />
        <Segmented small label="Years to draw" value={span} onChange={setSpan} options={[{ value: "3", label: "3 years" }, { value: "all", label: "Since 2014" }]} />
      </>}>
      {now && <Estimate now={now} unit={unit} sum={sum} />}
      <LineChart label={`${spread} and fair value, by weekly report`} lines={view.lines} bands={view.bands} />
    </Panel>
  );
}

/** A range says what it promises. This says what it kept in the test. */
const held = (share: number | null | undefined, of = "") => (typeof share === "number" ? ` (held ${num(share, "", 0)}%${of})` : "");

function Estimate({ now, unit, sum }: { now: Now; unit: string; /** How the last spread was worked out. */ sum: ReturnType<typeof spreadSum> | undefined }) {
  const inside = now.last && typeof now.last.value === "number" && typeof now.low80 === "number" && typeof now.high80 === "number" ? now.last.value >= now.low80 && now.last.value <= now.high80 : null;
  return (
    <div className={s.now}>
      <span><Num of={now.fair} lead showUnit /></span>
      <dl>
        <dt>Fair value for</dt><dd>{shortDay(now.window_start)} to {day(now.window_end)}</dd>
        <dt>Ranges</dt><dd>{typeof now.low80 !== "number" ? "none yet, because they need the errors of at least 40 earlier weeks" : <>80% from {num(now.low80, unit)} to {num(now.high80, unit)}{held(now.held80, " of test weeks")}, 95% from {num(now.low95, unit)} to {num(now.high95, unit)}{held(now.held95)}</>}</dd>
        {now.last && <><dt>Last spread</dt><dd><b><Num value={now.last.value} unit={unit} lineage={sum} /></b> on {day(now.last.period!)}, <Delta value={now.gap} unit={unit} /> from fair value{inside !== null && ` and ${inside ? "inside" : "outside"} the 80% range`}</dd></>}
      </dl>
    </div>
  );
}

interface Step { id: string; label: string; from: number; to: number; driver?: Schema<"FairValueDriver">; level?: boolean }

/** From the usual spread to today's estimate, one input at a time. */
function Drivers({ data, stale }: { data: Full; stale: boolean }) {
  const { now, unit } = data;
  const steps = useMemo(() => {
    if (!now) return [];
    let level = now.average;
    const middle = now.drivers.map((d): Step => { const from = level; level += d.effect; return { id: d.id, label: d.label, from, to: level, driver: d }; });
    return [{ id: "average", label: "Average of the weeks it learned from", from: 0, to: now.average, level: true }, ...middle, { id: "fair", label: "Fair value", from: 0, to: now.fair.value ?? level, level: true }] satisfies Step[];
  }, [now]);
  // Names come first. Beside the panel of sources there is no room for the bars, and the figures say the same.
  const [measure, size] = useSize<HTMLDivElement>(), bars = !size.width || size.width >= 440, name = Math.min(250, Math.max(170, size.width - 154 - (bars ? 92 : 0)));
  const columns = useMemo((): Column<Step>[] => {
    const all = steps.flatMap((x) => (x.level ? [x.to] : [x.from, x.to])), low = Math.min(...all), high = Math.max(...all), x = (v: number) => 3 + ((v - low) / (high - low || 1)) * 78;
    return [
      { id: "label", header: "Input", width: name, grow: 1, value: (r) => brief(r.label) },
      { id: "input", header: "Reading", about: "What the report showed", width: 92, value: (r) => r.driver?.input, text: (r) => (r.driver ? (r.driver.input === null || r.driver.input === undefined ? "" : num(r.driver.input, r.driver.unit)) : ""), lineage: (r) => r.driver?.ref,
        cell: (r) => { const d = r.driver; return d && typeof d.input === "number" ? <span className={s.reading} data-opens={!!d.ref}>{d.unit === "%" || d.label.includes("against") || d.label.includes("above") ? num(d.input, d.unit, 1) : num(d.input, d.unit)}<i>{d.unit === "degree days" ? "HDD" : d.unit}</i></span> : null; } },
      { id: "effect", header: "Effect", about: "What it adds to the estimate", unit, hideUnit: true, width: 62, value: (r) => (r.level ? r.to : r.driver?.effect), cell: (r) => (r.level ? num(r.to, unit) : <Delta value={r.driver!.effect} unit={unit} />) },
      ...(!bars ? [] : [{ id: "bar", header: "", width: 50, grow: 4, value: () => null, cell: (r) => <svg className={s.step} viewBox="0 0 84 12" preserveAspectRatio="none" aria-hidden="true">{r.level ? <path d={`M${x(r.to)} 0v12`} stroke="var(--ink-1)" strokeWidth={2} vectorEffect="non-scaling-stroke" /> : <rect x={Math.min(x(r.from), x(r.to))} y={2} width={Math.max(1, Math.abs(x(r.to) - x(r.from)))} height={8} fill={r.to >= r.from ? "var(--above)" : "var(--below)"} />}</svg> } satisfies Column<Step>]),
    ];
  }, [steps, unit, name, bars]);
  return (
    <Panel title="What drives the latest estimate" unit={unit} classes="ESTIMATED" stale={stale} footer="Links in past data, not causes. Inputs overlap, so read them together.">
      {steps.length ? <div ref={measure} className={s.table}><DataTable label="What drives the latest estimate" columns={columns} rows={steps} rowKey={(r) => r.id} weight={(r) => (r.id === "fair" ? "total" : r.id === "average" ? "quiet" : undefined)} rowTip={(r) => (r.driver ? `${r.label}. ${r.driver.why ?? ""}` : undefined)} /></div>
        : <Empty title="There is no estimate for this week">{data.notes[0]}</Empty>}
    </Panel>
  );
}

/** The table has room for a short name. The pointer shows the full one. */
const brief = (label: string) => label.replace(" over two weeks", "");

const chance = (p: number | null) => (p === null ? "" : p < 0.001 ? "<0.001" : num(p, "", 3));

/** The model on show and the baseline to beat have the same colours in the table and in the chart beside it. */
const BAR = { shown: "--mag-4", baseline: "--ink-2", other: "--line-2" } as const;

/** How wrong each method was in weeks it had not seen. "No change" is the one to beat. */
function Errors({ data, stale }: { data: Full; stale: boolean }) {
  // On a date before the test there are only the weeks that also chose the settings. They stand in, under a name that says so.
  const { models, now, unit } = data, { weeks } = models[0]?.test ?? { weeks: 0 }, part = weeks ? "test" : "tuning";
  const rows = useMemo(() => [...models].sort((a, b) => (a[part].mae ?? Infinity) - (b[part].mae ?? Infinity)), [models, part]);
  // A figure that is cut in half reads as another figure. Beside the panel of sources the bars go first, then the test.
  const [measure, size] = useSize<HTMLDivElement>(), bars = !size.width || size.width >= 464, compared = rows.some((m) => typeof m[part].against_no_change === "number"), tested = compared && (bars || size.width >= 376);
  const columns = useMemo((): Column<Model>[] => {
    const most = Math.max(...rows.map((m) => m[part].mae ?? 0)), latest = new Map<string, number | null>([...(now?.alternatives ?? []).map((a) => [a.id, a.value] as const)]);
    const says = (m: Model) => (m.shown ? now?.fair.value : latest.get(m.id));
    return [
      { id: "name", header: "Method", width: bars ? 142 : 130, grow: 1, value: (m) => m.name, cell: (m) => <span className={cx(s.method, m.shown && s.shown)}>{m.name}</span> },
      { id: "error", header: "Average error", unit, hideUnit: true, about: "Average distance from the spread, in weeks the method had not seen", width: bars ? 104 : 62, grow: bars ? 2 : 0, value: (m) => m[part].mae, cell: (m) => (!bars ? num(m[part].mae, unit) : <span className={s.error}><span><i style={{ width: `${((m[part].mae ?? 0) / (most || 1)) * 100}%`, background: `var(${m.shown ? BAR.shown : m.id === "no_change" ? BAR.baseline : BAR.other})` }} /></span><b>{num(m[part].mae, unit)}</b></span>) },
      ...(!compared ? [] : [{ id: "against", header: "Against no change", about: "Below zero would be better than no change", unit, hideUnit: true, width: bars ? 108 : 74, value: (m) => m[part].against_no_change, text: (m) => (m.id === "no_change" ? "" : delta(m[part].against_no_change, unit)) } satisfies Column<Model>]),
      ...(!tested ? [] : [{ id: "p", header: "p", about: "Chance of a difference this large if both were equally good", width: 58, value: (m) => m[part].p, text: (m) => chance(m[part].p) } satisfies Column<Model>]),
      { id: "now", header: "Now", about: "What each method says for the latest week", unit, hideUnit: true, width: 52, value: says, text: (m) => { const v = says(m); return v === null || v === undefined ? "" : num(v, unit); } },
    ];
  }, [rows, now, unit, bars, compared, tested, part]);
  return (
    <Panel title="How wrong each method was" unit={unit} classes="DERIVED" stale={stale} note={weeks ? `${weeks} test weeks since January 2020` : `${models[0]?.tuning.weeks ?? 0} weeks that also chose the settings`}>
      <div ref={measure} className={s.table}><DataTable label="How wrong each method was" columns={columns} rows={rows} rowKey={(m) => m.id} wrapHead={!bars} rowTip={(m) => [m.shown ? "The model on show." : m.kind === "model" ? "" : "A baseline, not a model.", m.description, m.settings && `Settings: ${m.settings}`].filter(Boolean).join("\n")} /></div>
    </Panel>
  );
}

function Years({ data, stale }: { data: Full; stale: boolean }) {
  const { years, unit } = data, names = useMemo(() => years.map((y) => String(y.year)), [years]);
  const series = useMemo(() => [{ id: "no_change", name: "No change", values: years.map((y) => y.no_change), colour: BAR.baseline }, { id: "model", name: "Model on show", values: years.map((y) => y.model), colour: BAR.shown }], [years]);
  return <Panel title="Average error by year" unit={unit} classes="DERIVED" stale={stale}><BarChart label="Average error by year, model against no change" categories={names} unit={unit} series={series} /></Panel>;
}

type View = "summary" | "gaps" | "checks" | "effects";
/** Why to be careful: the tests of the model, and what its inputs can and cannot show. */
function Trust({ data, stale }: { data: Full; stale: boolean }) {
  const [wanted, setView] = useParam<View>("tests", "summary"), { statistics, checks, verdict, notes, gap_tests, unit } = data;
  // The checks use the whole history, so a past date has none. The gaps need weeks of the test.
  const tests = useMemo(() => gap_tests.filter((g) => g.period === "test" && g.weeks > 0), [gap_tests]);
  const views: Choice<View>[] = [
    { value: "summary", label: "Summary" }, ...(tests.length ? [{ value: "gaps" as const, label: "Gaps", tip: "Does the spread move back to fair value?" }] : []),
    ...(checks.length ? [{ value: "checks" as const, label: "Checks", tip: "What was tested, and what each test found" }] : []), ...(statistics ? [{ value: "effects" as const, label: "Inputs", tip: "What a typical move in each input adds" }] : []),
  ];
  const view = views.some((v) => v.value === wanted) ? wanted : "summary", effects = view === "effects" && statistics, gaps = view === "gaps";
  return (
    <Panel title={effects ? "What each input adds" : gaps ? "Do gaps close?" : "How far to trust it"} unit={effects ? "c/gal for a typical move" : gaps ? unit : undefined} classes={effects ? "ESTIMATED" : gaps ? "DERIVED" : undefined} stale={stale}
      tools={views.length > 1 && <Segmented small label="What to show" value={view} onChange={setView} options={views} />}
      footer={effects ? `Regression on ${num(statistics.regression_weeks, "", 0)} weeks. It explains ${num(statistics.r2 * 100, "", 0)}% of the variation.` : gaps ? "Average error of four guesses since January 2020. Each starts from the last spread." : undefined}>
      {effects ? <Effects rows={statistics.effects} /> : gaps ? <Gaps rows={tests} unit={unit} /> : view === "checks" ? (
        <dl className={s.checks}>{checks.map((c) => <div key={c.id}><dt><span className={s.mark} data-ok={c.ok} role="img" aria-label={c.ok ? "No problem found" : "A reason for care"}>{c.ok ? "" : "!"}</span>{c.title}</dt><dd>{c.text}</dd></div>)}</dl>
      ) : (
        <div className={s.trust}>
          <ul className={s.points}>{verdict.points.slice(1).map((p) => <li key={p}>{p}</li>)}</ul>
          {notes.map((n) => <p key={n} className={s.note}>{n}</p>)}
        </div>
      )}
    </Panel>
  );
}

/** Four guesses of a later spread. If gaps closed, the one that moves towards fair value would win, and by more than the one towards a plain average. */
function Gaps({ rows, unit }: { rows: Gap[]; unit: string }) {
  const [measure, size] = useSize<HTMLDivElement>(), wide = !size.width || size.width >= 440;
  const columns = useMemo((): Column<Gap>[] => {
    const guess = (id: string, header: string, value: (r: Gap) => number | null, more: Partial<Column<Gap>> = {}): Column<Gap> => ({ id, header, unit, hideUnit: true, width: 68, grow: 1, value, ...more }), group = "Part of the way to";
    return [
      { id: "ahead", header: "Spread", width: 100, grow: 1, value: (r) => (r.ahead ? `${r.ahead} reports later` : "Next week") },
      guess("same", "No change", (r) => r.no_change), guess("fair", "Fair value", (r) => r.fair, { group, strong: true }), guess("long", "Long-run avg", (r) => r.long_run, { group, width: 78 }), ...(wide ? [guess("year", "Past-year avg", (r) => r.past_year, { group, width: 80 })] : []),
      { id: "p", header: "p", about: "Chance of a difference this large between fair value and no change, if both were equally good", width: 54, value: (r) => r.against_no_change, text: (r) => chance(r.against_no_change) },
    ];
  }, [unit, wide]);
  return <div ref={measure} className={s.table}><DataTable label="Average error of four guesses of a later spread" columns={columns} rows={rows} rowKey={(r) => String(r.ahead)} rowTip={(r) => `${r.weeks} weeks. The lead of fair value over the long-run average has p = ${chance(r.against_long_run)}.`} /></div>;
}

const SIGN: Record<string, string> = { "1": "wider", "-1": "narrower", "0": "either" };
function Effects({ rows }: { rows: Effect[] }) {
  const columns = useMemo((): Column<Effect>[] => [
    { id: "label", header: "Input", width: 150, grow: 1, value: (r) => (r.id === "season_sin" ? "Time of year, spring against autumn" : r.id === "season_cos" ? "Time of year, winter against summer" : brief(r.label)) },
    { id: "effect", header: "Effect", width: 54, change: true, value: (r) => r.effect },
    { id: "range", header: "95% range", width: 92, value: (r) => r.low, text: (r) => `${num(r.low)} to ${num(r.high)}` },
    { id: "expected", header: "Expected", about: "What a rise should do to the spread, where economics is clear", width: 64, align: "left", value: (r) => SIGN[String(r.expected_sign)] },
    { id: "vif", header: "Overlap", about: "How far the other inputs already tell the same story (VIF). Above 5 is high.", width: 54, value: (r) => r.vif, digits: 1, flag: (r) => r.vif > 5 },
  ], []);
  return <DataTable label="What each input adds for a typical move" columns={columns} rows={rows} rowKey={(r) => r.id} rowTip={(r) => (r.unit ? `${r.label}. A typical move is ${num(r.typical_move, r.unit)} ${r.unit}.` : undefined)} />;
}
