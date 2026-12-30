import { useMemo, useState } from "react";
import { get, type ApiError } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useParam } from "@/app/params";
import { useVocab } from "@/app/meta";
import { usePrefs } from "@/app/prefs";
import { useApp } from "@/app/store";
import { Button, cx, DataTable, day, delta, Empty, ErrorNote, moment, num, Panel, PanelGrid, Segmented, shortDay, shortMoment, Skeleton, toast, useSize, type Column } from "@/ui";
import { forFile, Said, spread } from "./bits";
import { shortName, type Ledger } from "./data";
import { percent, versionOf } from "./facts";
import s from "./forecasts.module.css";

type Entry = Ledger["records"][number];
type Backtest = Ledger["backtests"][number];
type Score = Ledger["accuracy"][number];
const inUs = (target: string) => target.endsWith(".US");
/** The figures a table of estimates shares, whoever made them and whenever. */
const range = (r: { low80: number | null; high80: number | null }, unit: string) => `${num(r.low80, unit)} to ${num(r.high80, unit)}`;
const inside = (r: { inside80?: boolean | null }) => (r.inside80 === null || r.inside80 === undefined ? "" : r.inside80 ? "yes" : "no");
const PRODUCTS = ["CRUDE", "GASOLINE", "DISTILLATE", "JET"], REGIONS = ["US", "P1", "P2", "P3", "P4", "P5"];
/** The order of the other tables: crude, products, refinery utilization, and the country before its regions. */
const place = (target: string) => { const [, line = "", product = "", region = ""] = target.split("."); return (line === "utilization" ? 100 : 10 * PRODUCTS.indexOf(product)) + REGIONS.indexOf(region); };

/** What BARREL said before each report, kept so that nobody can change it afterwards, and what then came out. */
export function Record() {
  const asOf = useApp((a) => a.asOf), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined, query = useApi("/api/ledger", undefined, { timeless: true }), { data, error } = query;
  if (error) return <ErrorNote error={error} onRetry={() => void query.refetch()} />;
  if (!data) return <Panel title="Record"><Skeleton rows={16} /></Panel>;
  const { check } = data, scored = data.records.filter((r) => typeof r.actual?.value === "number").length, open = data.records.filter((r) => r.counts && !r.actual).sort((a, b) => a.release_at.localeCompare(b.release_at))[0];
  return (
    <div className={s.page}>
      <Said label="The record" lead={num(check.forecasts, "", 0)} under={<>estimates on record, {num(check.outcomes, "", 0)} with an outcome</>}>
        <p>{data.summary}</p>
        <p className={s.quiet}>{open && `The outcomes for the week ending ${day(open.week)} follow with EIA's report on ${moment(open.release_at, zone)}.`}{asOf && " The record is always the whole one: the date under As of does not change it."}</p>
      </Said>
      <div className={s.record}>
        <PanelGrid rows={data.records.length ? "minmax(0, 1.2fr) minmax(0, 1fr)" : "auto minmax(0, 1fr)"}>
          <Prospective data={data} scored={scored} />
          <Backtests data={data} />
        </PanelGrid>
        <Chain data={data} onCheck={() => query.refetch()} />
      </div>
    </div>
  );
}

/** Estimates made before the report. They are the only ones that count as a track record. */
function Prospective({ data, scored }: { data: Ledger; scored: number }) {
  const [view, setView] = useParam<"us" | "all" | "accuracy" | "late">("show", "all"), vocab = useVocab(), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined, [measure, size] = useSize<HTMLDivElement>(), roomy = size.width >= 1260;
  const rows = useMemo(() => [...(view === "late" ? data.late_records : data.records)].filter((r) => view !== "us" || inUs(r.target)).sort((a, b) => b.week.localeCompare(a.week) || place(a.target) - place(b.target) || b.n - a.n), [data, view]);
  const columns = useMemo(() => spread<Entry>([
    { id: "name", header: "Figure", width: 234, grow: 2, value: (r) => shortName(vocab, r.target, r.name), tip: (r) => r.name }, { id: "week", header: "Week to", width: 58, align: "left", value: (r) => r.week, text: (r) => shortDay(r.week), tip: (r) => `Week ending ${day(r.week)}. EIA's report: ${moment(r.release_at, zone)}.` },
    { id: "made", header: "Recorded", about: "When BARREL wrote this line", width: 122, align: "left", value: (r) => r.created_at, text: (r) => shortMoment(r.created_at, zone), tip: (r) => moment(r.created_at, zone, true) }, { id: "model", header: "Models trained", about: "The version of the models behind the estimate", width: 108, align: "left", value: (r) => r.model, text: (r) => versionOf(r.model, zone), tip: (r) => r.model },
    { id: "previous", header: "Before", data_class: "REPORTED", about: "The figure in the report before", width: 54, unit: (r) => r.estimate.unit, value: (r) => r.previous }, { id: "estimate", header: "Estimate", data_class: "ESTIMATED", width: 62, strong: true, unit: (r) => r.estimate.unit, value: (r) => r.estimate.value },
    { id: "range", header: "80% range", width: 98, value: (r) => range(r, r.estimate.unit) }, { id: "actual", header: "Published", data_class: "REPORTED", about: "The figure that EIA published first", width: 66, unit: (r) => r.estimate.unit, value: (r) => r.actual?.value, text: (r) => (r.actual ? num(r.actual.value, r.estimate.unit) : "not yet"), lineage: (r) => r.actual?.ref },
    { id: "error", header: "Miss", about: "The estimate minus the published figure", width: 50, unit: (r) => r.estimate.unit, value: (r) => r.error, text: (r) => (r.error === null || r.error === undefined ? "" : delta(r.error, r.estimate.unit)), flag: (r) => r.inside80 === false }, { id: "inside", header: "In range", width: 58, align: "left", value: inside },
    ...(roomy ? [{ id: "due", header: "Report", about: "When EIA publishes, or published, the figure", width: 122, align: "left", value: (r) => r.release_at, text: (r) => shortMoment(r.release_at, zone) } satisfies Column<Entry>, { id: "dataset", header: "Dataset", about: "The version of the data that the estimate was made from", width: 126, align: "left", value: (r) => r.dataset, tip: (r) => r.inputs } satisfies Column<Entry>] : []),
    { id: "hash", header: "Hash", about: "Fingerprint of this line. The next line contains it.", width: 68, align: "left", value: (r) => r.hash, text: (r) => r.hash.slice(0, 8), tip: (r) => r.hash },
  ]), [zone, vocab, roomy]);
  const choices = [{ value: "all" as const, label: "All figures" }, { value: "us" as const, label: "United States" }, ...(data.accuracy.length ? [{ value: "accuracy" as const, label: "Accuracy" }] : []), ...(data.late_records.length ? [{ value: "late" as const, label: "Late", tip: "Estimates recorded after the report. They never count." }] : [])];
  return (
    <Panel title={view === "late" ? "Recorded after the report" : "Estimates made before the report"} classes={["ESTIMATED", "REPORTED"]} note={scored ? `${scored} with an outcome` : "no outcome yet"} source="BARREL's ledger" date={data.check.last_write ? `last line written ${moment(data.check.last_write, zone, true)}` : undefined}
      tools={data.records.length > 0 && <Segmented small label="What to show" value={choices.some((c) => c.value === view) ? view : "all"} onChange={setView} options={choices} />}
      footer={view === "late" ? "These do not count as forecasts." : view === "accuracy" ? "Only estimates made before the report. Backtests are never part of these averages." : "Each line also keeps the dataset and the inputs that it was made from."}>
      {!data.records.length ? <Empty title="Nothing is on record yet">BARREL records its estimates after every refresh, or when this command runs before a report: <code>{data.command}</code></Empty>
        : view === "accuracy" && data.accuracy.length ? <Scores rows={data.accuracy} /> : <div ref={measure} className={s.fill}><DataTable label="Estimates made before the report" columns={columns} fileColumns={forFile(columns, (r) => r.low80, (r) => r.high80, (r) => r.estimate.unit)} rows={rows} rowKey={(r) => String(r.n)} rowTip={(r) => `Line ${r.n}. ${r.inputs}. Dataset ${r.dataset}.${r.counts ? "" : " A newer estimate for the same report counts instead."}`} weight={(r) => (r.counts ? undefined : "quiet")} /></div>}
    </Panel>
  );
}

/** How the recorded estimates did. Backtests are never part of it. */
function Scores({ rows }: { rows: Score[] }) {
  const vocab = useVocab();
  const columns = useMemo(() => spread<Score>([
    { id: "name", header: "Figure", width: 220, grow: 2, value: (r) => shortName(vocab, r.target, r.name), tip: (r) => r.name }, { id: "reports", header: "Reports", width: 62, value: (r) => r.reports, digits: 0 }, { id: "miss", header: "Typical miss", width: 82, unit: (r) => r.unit, value: (r) => r.average_miss },
    { id: "bias", header: "Mean error", about: "Above zero, the estimates were too high", width: 76, unit: (r) => r.unit, value: (r) => r.bias, text: (r) => delta(r.bias, r.unit) }, { id: "inside", header: "80% held", about: "How often the published figure was inside the 80% range", width: 74, value: (r) => r.inside80, text: (r) => percent(r.inside80) },
    { id: "way", header: "Right way", about: "How often the direction was right", width: 68, value: (r) => r.right_way, text: (r) => percent(r.right_way) },
    { id: "rule", header: "Best simple rule", width: 200, align: "left", value: (r) => best(r)?.name, text: (r) => { const x = best(r); return x ? `${x.name}, ${num(x.average_miss, r.unit)}` : ""; } },
  ]), [vocab]);
  return <DataTable label="Accuracy of the recorded estimates" columns={columns} rows={rows} rowKey={(r) => r.target} />;
}
const best = (r: Score) => [...r.rules].sort((a, b) => (a.average_miss ?? Infinity) - (b.average_miss ?? Infinity))[0];

/** Estimates worked out later. They stay in a table of their own and never enter an average with the others. */
function Backtests({ data }: { data: Ledger }) {
  const vocab = useVocab(), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined;
  const columns = useMemo(() => spread<Backtest>([
    { id: "name", header: "Figure", width: 220, grow: 2, value: (r) => shortName(vocab, r.target, r.name), tip: (r) => r.name }, { id: "week", header: "Week to", width: 58, align: "left", value: (r) => r.week, text: (r) => shortDay(r.week), tip: (r) => day(r.week) }, { id: "until", header: "Data known by", about: "The estimate used nothing published after this time", width: 100, align: "left", value: (r) => r.data_until, text: (r) => day(r.data_until) },
    { id: "estimate", header: "Estimate", data_class: "ESTIMATED", width: 62, strong: true, unit: (r) => r.unit, value: (r) => r.estimate }, { id: "range", header: "80% range", width: 104, value: (r) => range(r, r.unit) }, { id: "actual", header: "Published", data_class: "REPORTED", width: 66, unit: (r) => r.unit, value: (r) => r.actual },
    { id: "error", header: "Miss", about: "The estimate minus the published figure", width: 56, unit: (r) => r.unit, value: (r) => r.error, text: (r) => delta(r.error, r.unit), flag: (r) => r.inside80 === false }, { id: "inside", header: "In range", width: 58, align: "left", value: inside }, { id: "model", header: "Models trained", about: "The version of the models behind the estimate", width: 108, align: "left", value: (r) => r.model, text: (r) => versionOf(r.model, zone), tip: (r) => r.model },
  ]), [vocab, zone]);
  const weeks = new Set(data.backtests.map((b) => b.week)).size;
  return (
    <Panel title="Backtests: worked out after the report" classes="DERIVED" note={`the last ${weeks} reports, US figures`} source="BARREL's model on EIA data" footer={data.backtest_note}>
      <DataTable label="Backtests" columns={columns} fileColumns={forFile(columns, (r) => r.low80, (r) => r.high80, (r) => r.unit)} rows={data.backtests} rowKey={(r) => `${r.target}@${r.week}`} />
    </Panel>
  );
}

const PRINT = /^[0-9a-f]{12,64}$/;
/** The check of the ledger, and a way to test it against a fingerprint kept somewhere else. */
function Chain({ data, onCheck }: { data: Ledger; onCheck: () => Promise<{ data?: Ledger; error: ApiError | null }> }) {
  const { check } = data, zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined, [busy, setBusy] = useState(false), [noted, setNoted] = useState(""), [found, setFound] = useState<{ ok: boolean; text: string } | null>(null);
  const typed = noted.trim().toLowerCase(), valid = PRINT.test(typed);
  const verify = async () => {
    setBusy(true);
    const r = await onCheck();
    setBusy(false);
    toast(r.error ? r.error.message : r.data!.check.text, { bad: !!r.error || !r.data?.check.ok });
  };
  const compare = async () => {
    setBusy(true);
    try { const { check: c } = await get("/api/ledger", { seen: typed }); setFound({ ok: c.ok, text: [...c.problems, ...c.notes].join(" ") || c.text }); }
    catch (e) { setFound({ ok: false, text: (e as Error).message }); }
    setBusy(false);
  };
  const copy = () => void navigator.clipboard.writeText(check.fingerprint ?? "").then(() => toast("Copied the fingerprint"), () => toast("The browser did not allow copying. Select the text instead.", { bad: true }));
  return (
    <Panel title="Is the record intact?" padded className={s.chain} tools={<Button small disabled={busy} onClick={() => void verify()}>Verify</Button>}>
      <p className={cx(s.state, !check.ok && s.bad)}><b>{check.ok ? "Intact" : "Changed"}</b> Checked {moment(check.checked_at, zone)}</p>
      <p>{check.text}</p>
      {[...check.problems, ...check.notes].map((p) => <p key={p}>{p}</p>)}
      {check.fingerprint && <><h3>Fingerprint of the last line</h3><p className={s.print}><code>{check.fingerprint}</code></p><p><Button small onClick={copy}>Copy</Button></p><p className={s.quiet}>Keep it somewhere else. It is the only proof that nobody rewrote the whole file.</p></>}
      <h3>Compare with one you kept</h3>
      <form className={s.compare} onSubmit={(e) => { e.preventDefault(); if (valid && !busy) void compare(); }}>
        <input aria-label="A fingerprint you kept" placeholder="12 characters or more" value={noted} spellCheck={false} autoComplete="off" onChange={(e) => { setNoted(e.target.value); setFound(null); }} />
        <Button small type="submit" disabled={!valid || busy}>Compare</Button>
      </form>
      {found && <p role="status" className={cx(s.state, !found.ok && s.bad)}>{found.text}</p>}
      <h3>Rules of the record</h3>
      <ul>{data.rules.map((r) => <li key={r}>{r}</li>)}</ul>
    </Panel>
  );
}
