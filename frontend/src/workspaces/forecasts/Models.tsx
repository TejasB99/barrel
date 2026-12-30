import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import { SNAPSHOT } from "@/api/snapshot";
import { useVocab, type Vocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { usePrefs } from "@/app/prefs";
import { Button, cx, DataTable, day, delta, Empty, ErrorNote, moment, month, num, Panel, PanelGrid, Segmented, shortDay, Skeleton, SplitPane, toast, withUnit, type Column } from "@/ui";
import { Said, spread } from "./bits";
import { outwards, shortName, useNowcast, useSubject, type MonitorGroup, type Monitoring, type Nowcast, type Subject } from "./data";
import { mean, percent, versionOf } from "./facts";
import s from "./forecasts.module.css";

type Horizon = MonitorGroup["horizons"][number];
type Series = MonitorGroup["rows"][number];
type Input = MonitorGroup["inputs"][number];
type Reading = MonitorGroup["readings"][number];
/** A set in good order does what it did in its test, which is not the same as beating a rule. */
const STATES: Record<string, string> = { good: "As tested", watch: "Watch", retrain: "Retrain" };
/** The tip and the details say why. A monthly balance has outcomes, but too few recent ones to compare. */
const nothing = (g: MonitorGroup) => (g.kind === "forward" ? "too few" : "no outcome");
const NOTHING = "no outcome";
/** Implied demand is what EIA calls product supplied. The tip gives the full name. */
const brief = (name: string) => (name.startsWith("Product supplied") ? "Implied demand" : name);

/** Every set of models: what it is, how old it is, whether it still works, and how to train it again. A reader of the public site cannot train them, so it shows no commands. */
export function Models() {
  const subject = useSubject(), vocab = useVocab(), query = useApi("/api/monitoring", undefined, { timeless: true }), { data, error } = query, nowcast = useNowcast(null).data, [picked, setPicked] = useParam("model", ""), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined;
  if (error) return <ErrorNote error={error} onRetry={() => void query.refetch()} />;
  if (!data) return <Panel title="Models"><Skeleton rows={16} /></Panel>;
  if (!data.available) return <Empty title="The models have not been checked" action={!SNAPSHOT && <Button small onClick={() => copy(data.command)}>Copy the command</Button>}>{data.reason}</Empty>;
  const chosen = data.groups.find((g) => g.id === picked) ?? data.groups[0]!;
  return (
    <div className={s.page}>
      <Said label="The state of the models">
        <p>{data.summary}</p>
        <p className={s.quiet}>{data.outdated ? data.outdated_text : <>{data.made_at && data.latest_week && `Checked ${moment(data.made_at, zone)} on data to ${shortDay(data.latest_week)}.`} BARREL checks again after every refresh and training{SNAPSHOT ? "." : <>, or when you run <code>{data.command}</code></>}</>}</p>
      </Said>
      <SplitPane id="forecasts-models" direction="column" initial="content" most={0.64} min={[180, 220]}>
        <Overview data={data} chosen={chosen} subject={subject} vocab={vocab} nowcast={nowcast} onPick={(g) => setPicked(g === data.groups[0] ? null : g.id)} />
        <Detail group={chosen} data={data} nowcast={nowcast} />
      </SplitPane>
    </div>
  );
}

const copy = (command: string) => void navigator.clipboard.writeText(command).then(() => toast("Copied. Run it in PowerShell, in BARREL's folder."), () => toast(`The browser did not allow copying. The command is: ${command}`, { bad: true }));
/** A miss of 0.93 of the one before is 7% smaller. */
const against = (ratio: number | null) => (ratio === null ? null : 100 * (ratio - 1));
const wider = (ratio: number | null) => { const v = against(ratio); return v === null ? "" : Math.abs(v) < 0.5 ? "the same" : `${num(Math.abs(v), "%", 0)}% ${v < 0 ? "smaller" : "larger"}`; };

/** The newest result for the market on screen, or for the nearest one that the set covers. */
function latest(g: MonitorGroup, vocab: Vocab, choices: { product: string; region: string }[], nowcast: Nowcast | undefined): { text: string; name: string } | null {
  const here = choices[0], where = (r: { product?: string | null; region: string }) => (r.region === here?.region ? "" : `, ${vocab.region(r.region)?.short ?? r.region}`);
  if (g.kind === "nowcast") {
    const rows = nowcast?.rows.filter((r) => g.id.endsWith(r.measure)) ?? [], row = pickNear(rows, choices) ?? rows[0];
    return row?.estimate ? { text: `${withUnit(row.estimate.value, row.unit)}${where(row)}`, name: `${row.name}, week ending ${day(nowcast!.week)}` } : null;
  }
  if (g.rows.length) {
    const near = Math.min(...g.rows.map((x) => x.horizon)), first = g.rows.filter((r) => r.horizon === near), row = pickNear(first, choices) ?? first[0]!;
    return typeof row.latest === "number" && row.latest_week ? { text: `${withUnit(row.latest, row.unit)}${where(row)}`, name: `${row.name}, ${g.kind === "forward" ? "month" : "week"} ending ${day(row.latest_week)}` } : null;
  }
  const near = pickNear(g.readings.map((r) => ({ ...r, product: r.product ?? here?.product ?? "" })), choices) ?? g.readings[0];
  if (!near) return null;
  const figure = typeof near.value !== "number" ? null : near.unit === "of 100" ? `${num(near.value, "", 0)} of 100` : near.unit === "MMbbl" ? withUnit(near.value, near.unit) : near.unit === "% of normal" ? `${delta(near.value, "%")}% in four weeks` : null;
  return { text: figure ? `${figure}${where(near)}` : near.text, name: `${near.name}, ${g.kind === "forward" ? "month" : "week"} ending ${day(near.period)}: ${near.text}` };
}
function pickNear<T extends { product?: string | null; region: string }>(rows: T[], choices: { product: string; region: string }[]): T | undefined {
  for (const c of choices) { const row = rows.find((r) => r.product === c.product && r.region === c.region); if (row) return row; }
  return undefined;
}

function Overview({ data, chosen, subject, vocab, nowcast, onPick }: { data: Monitoring; chosen: MonitorGroup; subject: Subject; vocab: Vocab; nowcast: Nowcast | undefined; onPick: (g: MonitorGroup) => void }) {
  const zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined;
  const choices = useMemo(() => { const near = outwards(vocab, subject.product, subject.region); return [...near, ...near.map((c) => ({ product: c.product, region: "US" }))]; }, [vocab, subject.product, subject.region]);
  const columns = useMemo((): Column<MonitorGroup>[] => {
    const recent = (g: MonitorGroup) => mean(g.horizons.map((h) => h.ratio)), rule = (g: MonitorGroup) => mean(g.horizons.map((h) => h.against_rule)), ages = new Map(data.data.map((d) => [d.id, d]));
    const oldest = (g: MonitorGroup) => ages.get(g.uses[0] ?? "report"), odd = (g: MonitorGroup) => g.inputs.filter((i) => i.unusual).length;
    return spread<MonitorGroup>([
      { id: "name", header: "Models", width: 182, grow: 1, value: (g) => g.name, tip: (g) => (brief(g.name) === g.name ? undefined : g.name), cell: (g) => <><i className={s.dot} data-state={g.state} role="img" aria-label={STATES[g.state] ?? g.state} /><span className={s.name} data-tip-cut={g.name}>{brief(g.name)}</span></> },
      { id: "state", header: "State", width: 62, align: "left", value: (g) => STATES[g.state] ?? g.state, tip: (g) => g.text },
      { id: "target", header: "Predicts", width: 157, grow: 2, align: "left", value: (g) => g.target, text: (g) => brief(g.target), tip: (g) => (brief(g.target) === g.target ? undefined : g.target) },
      { id: "horizon", header: "How far ahead", width: 128, grow: 1, align: "left", value: (g) => g.horizon },
      { id: "version", header: "Version", about: "When the models were trained. The tip has the full name of the version.", width: 104, align: "left", value: (g) => g.version, text: (g) => (g.trained ? versionOf(g.version, zone) : g.version.toLowerCase()), tip: (g) => [g.version, g.gaps.version].filter(Boolean).join(". ") },
      { id: "training", header: "Learned from", about: "The first year and the last report that the models have seen", width: 104, align: "left", value: (g) => (g.trained_from ? `${g.trained_from.slice(0, 4)} to ${g.trained_through.slice(0, 4) === data.latest_week?.slice(0, 4) ? shortDay(g.trained_through) : month(g.trained_through)}` : g.trained ? "last five years" : "no training"), tip: (g) => g.gaps.training ?? (g.trained_from ? `${day(g.trained_from)} to ${day(g.trained_through)}. Tested on reports since ${day(g.test_start)}.` : undefined) },
      { id: "latest", header: "Latest result", about: "For the product and region on screen, or the nearest that the set covers", width: 142, grow: 2, align: "left", value: (g) => latest(g, vocab, choices, nowcast)?.text ?? "n/a", tip: (g) => latest(g, vocab, choices, nowcast)?.name },
      { id: "recent", header: "Recent misses", about: "The last 26 reports against the reports before them", width: 80, align: "left", value: (g) => against(recent(g)), text: (g) => (recent(g) === null ? nothing(g) : wider(recent(g))), tip: (g) => (recent(g) === null ? g.gaps.recent : `Averaged over ${g.horizons.length === 1 ? "one horizon" : `${g.horizons.length} horizons`} and ${g.series} series. A change is a warning only if it is rare for these models.`), flag: (g) => g.horizons.some((h) => h.unusual) },
      { id: "rule", header: "Against a rule", about: "The typical miss against that of the best simple rule", width: 78, align: "left", value: (g) => against(rule(g)), text: (g) => (rule(g) === null ? nothing(g) : wider(rule(g))), tip: (g) => (rule(g) === null ? g.gaps.baseline : (rule(g) ?? 0) > 1.005 ? "The best simple rule was closer than the models." : undefined), tone: (g) => ((rule(g) ?? 0) > 1.005 ? "low" : undefined) },
      { id: "drift", header: "Odd inputs", about: "Inputs that have moved further from their past than they usually do", width: 68, align: "left", value: (g) => (g.inputs.length ? odd(g) : null), text: (g) => (g.inputs.length ? `${odd(g)} of ${g.inputs.length}` : "none used"), tip: (g) => g.gaps.inputs ?? undefined, flag: (g) => odd(g) > 0 },
      { id: "data", header: "Data to", about: "The newest data of the main source", width: 57, align: "left", value: (g) => oldest(g)?.until, text: (g) => { const d = oldest(g); return d?.until ? shortDay(d.until) : "n/a"; }, tip: (g) => g.uses.map((u) => ages.get(u)).filter(Boolean).map((d) => `${d!.name}: ${d!.text}`).join("\n") },
      ...(SNAPSHOT ? [] : [{ id: "train", header: "Train again", width: 92, align: "left", value: (g) => g.command, text: () => "Copy command", tip: (g) => g.command, onOpen: (g) => copy(g.command) } satisfies Column<MonitorGroup>]),
    ]);
  }, [data, vocab, choices, nowcast, zone]);
  return (
    <Panel title="Models in use" classes={["ESTIMATED", "FORECAST"]} note={`${data.groups.length} sets`} hug source="BARREL's model check" date={data.latest_week ? `reports to ${day(data.latest_week)}` : undefined} footer="Misses are backtests. The Record tab has the estimates made before a report.">
      <div className={s.table}><DataTable label="Models in use" columns={columns} rows={data.groups} rowKey={(g) => g.id} selected={chosen.id} onSelect={onPick} follow wrapHead /></div>
    </Panel>
  );
}

type DetailView = "horizons" | "series" | "inputs" | "results";
/** Everything the check found about one set. */
function Detail({ group: g, data, nowcast }: { group: MonitorGroup; data: Monitoring; nowcast: Nowcast | undefined }) {
  const [wanted, setView] = useParam<DetailView | "">("detail", ""), choices = ([["series", "Series", g.rows.length], ["horizons", "Horizons", g.horizons.length], ["results", "Results", g.readings.length], ["inputs", "Inputs", g.inputs.length]] as const).filter(([, , n]) => n > 0), view = choices.find(([id]) => id === wanted)?.[0] ?? choices[0]?.[0];
  const gaps = [["Version", g.gaps.version], ["Training period", g.gaps.training], ["Recent misses", g.gaps.recent], ["Against a rule", g.gaps.baseline], ["Input drift", g.gaps.inputs]].filter((x): x is [string, string] => !!x[1]);
  return (
    <PanelGrid columns="minmax(280px, 1fr) minmax(0, 2.1fr)">
      <Panel title={g.name} padded className={s.chain}>
        <p className={cx(s.state, g.state !== "good" && s.bad)}><b>{STATES[g.state] ?? g.state}</b>{g.text}</p>
        {gaps.map(([name, text]) => <div key={name}><h3>{name}</h3><p>{text}</p></div>)}
        {!SNAPSHOT && <><h3>To train or test again</h3><p className={s.print}><code>{g.command}</code></p><p><Button small onClick={() => copy(g.command)}>Copy command</Button></p></>}
        <h3>How to read the check</h3>
        <ul>{data.notes.map((n) => <li key={n}>{n}</li>)}</ul>
      </Panel>
      <Panel title={{ series: "Every forecast", horizons: "By horizon", results: "Latest results", inputs: "Drift of the inputs" }[view ?? "series"]} classes="DERIVED" note={g.name}
        tools={choices.length > 1 && view && <Segmented small label="What to show" value={view} onChange={(v) => setView(v === choices[0]![0] ? null : v)} options={choices.map(([value, label]) => ({ value, label }))} />}
        footer={view === "inputs" ? "Stability index (PSI): how far the last year is from the years before. The check compares it with the input's own past." : view === "series" ? "A corner mark means unusual for this series." : undefined}>
        {view === "series" ? <SeriesTable rows={g.rows} nowcast={g.kind === "nowcast" ? nowcast : undefined} months={g.kind === "forward"} /> : view === "horizons" ? <Horizons rows={g.horizons} months={g.kind === "forward"} /> : view === "results" ? <Readings rows={g.readings} /> : view === "inputs" ? <Inputs rows={g.inputs} /> : <Empty title="There are no figures for this set" />}
      </Panel>
    </PanelGrid>
  );
}

function SeriesTable({ rows, nowcast, months }: { rows: Series[]; nowcast?: Nowcast; months: boolean }) {
  const vocab = useVocab(), columns = useMemo((): Column<Series>[] => {
    const newest = (r: Series) => (typeof r.latest === "number" ? r.latest : (nowcast?.rows.find((x) => x.key === r.key)?.estimate?.value ?? null));
    return spread<Series>([
      { id: "name", header: "Forecast", width: 222, grow: 2, value: (r) => shortName(vocab, r.key, r.name), tip: (r) => r.name }, { id: "horizon", header: "Ahead", about: months ? "Months" : "Weeks", width: 66, grow: 1, value: (r) => r.horizon, text: (r) => `${r.horizon} ${months ? "month" : "week"}${r.horizon === 1 ? "" : "s"}` }, { id: "model", header: "Method", width: 162, grow: 1, align: "left", value: (r) => r.model },
      { id: "latest", header: "Latest", about: "The newest forecast", width: 60, unit: (r) => r.unit, value: newest }, { id: "recent", header: "Recent miss", about: "Average of the last 26 reports", width: 78, unit: (r) => r.unit, value: (r) => r.recent_miss, flag: (r) => r.unusual }, { id: "before", header: "Before", about: "Average of the reports before", width: 56, unit: (r) => r.unit, value: (r) => r.test_miss },
      { id: "change", header: "Change", unit: "%", width: 74, value: (r) => against(r.ratio), text: (r) => delta(against(r.ratio), "%", 0) }, { id: "rule", header: "Rule", about: "Recent miss of the best simple rule", width: 56, unit: (r) => r.unit, value: (r) => r.rule_miss, tip: (r) => r.rule },
      { id: "cover", header: "80% held", about: "Share of the last 52 outcomes inside the 80% range", width: 74, value: (r) => r.cover80, text: (r) => percent(r.cover80), flag: (r) => r.cover_unusual, tip: (r) => (typeof r.cover_low === "number" ? `Between ${percent(r.cover_low)} and ${percent(r.cover_high)} is normal luck.` : undefined) },
    ]);
  }, [vocab, nowcast, months]);
  return <DataTable label="Every forecast" columns={columns} rows={rows} rowKey={(r) => `${r.key}/${r.horizon}`} sortable />;
}

function Horizons({ rows, months }: { rows: Horizon[]; months: boolean }) {
  // A set without a published outcome has no recent misses, and a zero there would read as "all is well".
  const recent = rows.some((h) => h.ratio !== null), columns = useMemo(() => spread<Horizon>([
    { id: "horizon", header: "Ahead", width: 100, value: (h) => h.horizon, text: (h) => `${h.horizon} ${months ? "month" : "week"}${h.horizon === 1 ? "" : "s"}` }, { id: "series", header: "Tests", width: 60, value: (h) => h.series, digits: 0 },
    ...(recent ? [{ id: "recent", header: "Recent misses", about: "Against the reports before", width: 130, grow: 1, align: "left", value: (h) => against(h.ratio), text: (h) => (h.ratio === null ? NOTHING : wider(h.ratio)), flag: (h) => h.unusual } satisfies Column<Horizon>,
      { id: "odd", header: "Unusual series", width: 100, value: (h) => h.series_unusual, digits: 0 } satisfies Column<Horizon>] : []),
    { id: "rule", header: "Against the best rule", width: 140, grow: 1, align: "left", value: (h) => against(h.against_rule), text: (h) => (h.against_rule === null ? NOTHING : wider(h.against_rule)), tone: (h) => ((h.against_rule ?? 0) > 1.005 ? "low" : undefined) }, { id: "cover", header: "80% held", width: 76, value: (h) => h.cover80, text: (h) => (h.cover80 === null ? "n/a" : percent(h.cover80)) },
  ]), [months, recent]);
  return <DataTable label="By horizon" columns={columns} rows={rows} rowKey={(h) => String(h.horizon)} />;
}

function Readings({ rows }: { rows: Reading[] }) {
  const columns = useMemo((): Column<Reading>[] => [{ id: "name", header: "Market", width: 300, value: (r) => r.name }, { id: "text", header: "Result", width: 340, grow: 1, align: "left", value: (r) => r.text }, { id: "value", header: "Figure", width: 70, unit: (r) => r.unit, value: (r) => r.value, text: (r) => (r.value === null ? "" : num(r.value, r.unit)) }, { id: "unit", header: "Unit", width: 90, align: "left", value: (r) => r.unit }, { id: "period", header: "For", width: 86, align: "left", value: (r) => r.period, text: (r) => day(r.period) }], []);
  return <DataTable label="Latest results" columns={columns} rows={rows} rowKey={(r) => `${r.product}/${r.region}`} />;
}

function Inputs({ rows }: { rows: Input[] }) {
  const kinds = new Set(rows.map((r) => r.group)).size > 1, columns = useMemo(() => spread<Input>([
    { id: "name", header: "Input", width: 300, grow: 2, value: (r) => r.name }, ...(kinds ? [{ id: "group", header: "Kind", width: 76, align: "left", value: (r) => r.group } satisfies Column<Input>] : []), { id: "psi", header: "Drift (PSI)", about: "Population stability index: the last year against the years before", width: 78, value: (r) => r.psi, digits: 2, flag: (r) => r.unusual }, { id: "usual", header: "Usually", about: "The middle of this input's own past values", width: 60, value: (r) => r.usual, digits: 2 },
    { id: "percentile", header: "Percentile", about: "Where the drift stands in the input's own past", width: 72, value: (r) => r.percentile, text: (r) => percent(r.percentile) }, { id: "shift", header: "Shift", about: "How far the average has moved, in standard deviations", width: 56, value: (r) => r.shift, text: (r) => delta(r.shift, "", 2) }, { id: "missing", header: "Missing", width: 62, value: (r) => r.missing, text: (r) => percent(r.missing) },
  ]), [kinds]);
  return <DataTable label="Drift of the inputs" columns={columns} rows={rows} rowKey={(r) => r.id} sortable />;
}
