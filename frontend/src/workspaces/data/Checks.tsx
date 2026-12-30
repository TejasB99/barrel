import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { delta, inSentence, Loaded, moment, month, num, Panel, PanelGrid, period, SplitPane, TextButton } from "@/ui";
import { useSeriesName, useZone } from "./data";
import { checkName, eiaName, lasted, moveOf, tidy } from "./facts";
import { Dot, Fitted, type Fitting } from "./parts";
import s from "./checks.module.css";

type Answer = Schema<"Checks">;
type Check = Schema<"Check">;
type Balance = Schema<"Reconciliation">;
type Gap = Schema<"Gap">;
type Stage = Schema<"Stage">;
type Figure = Schema<"UnusualFigure">;

/** Whether the data on screen can be trusted: what was tested, what failed, which new figures look odd, and which months do not add up. */
export function Checks() {
  const query = useApi("/api/data/checks"), zone = useZone(), d = query.data, stale = query.isPlaceholderData, { note, footer } = closing(d);
  if (query.error) return <Panel title="Checks of the data on screen"><Loaded query={query}>{() => null}</Loaded></Panel>;
  return (
    <SplitPane id="data-checks" initial={0.6} min={[460, 340]}>
      <PanelGrid rows="minmax(0, 1fr) fit-content(45%)">
        <Panel title="Checks of the data on screen" file="Checks of the data" note={d?.built_at ? `built on ${moment(d.built_at, zone, true)}` : undefined}
          footer={<>The forecasting models have a page of their own: <TextButton onClick={() => useApp.getState().open("forecasts", { params: { tab: "models" } })}>age, inputs and recent errors</TextButton></>}>
          <Loaded query={query} rows={16}>{(x) => <Results data={x} />}</Loaded>
        </Panel>
        <Panel title={UNUSUAL} classes={["REPORTED", "DERIVED"]} hug source="EIA" footer="A slip in a table and a real shock look the same from here. Look at the source before you act on a figure.">
          <Loaded query={query} rows={5}>{(x) => <Unusual rows={x.unusual} />}</Loaded>
        </Panel>
      </PanelGrid>
      <PanelGrid rows="auto minmax(0, max-content) minmax(max-content, 1fr)">
        <Panel title="Monthly balances" file="Monthly balances" unit="kb" classes="DERIVED" hug stale={stale} source="EIA, Petroleum Supply Monthly" hideFooter note={note}>
          <Loaded query={query} rows={8}>{(x) => <Balances data={x} />}</Loaded>
        </Panel>
        <Panel title="Months that balance worst" classes="DERIVED" stale={stale} source="EIA, Petroleum Supply Monthly" footer={footer}>
          <Loaded query={query} rows={8}>{(x) => <Gaps data={x} />}</Loaded>
        </Panel>
        <Panel title="Last build of each group of sources" hug><Loaded query={query} rows={5}>{(x) => <Stages data={x} zone={zone} />}</Loaded></Panel>
      </PanelGrid>
    </SplitPane>
  );
}

const nameOf = (c: Pick<Check, "name">) => checkName(c.name);
/** What happens to new data if a check fails. */
const effect = (c: Check) => (c.critical ? "Blocks the data" : "Only warns");

const beyond = (d: Answer) => d.largest_gaps.filter((g) => Math.abs(g.residual_kb ?? 0) > d.rounding_kb);
/** What stands over and under the two lists of balances. */
function closing(d: Answer | undefined): { note?: string; footer?: string } {
  if (!d?.reconciliation.length) return {};
  const outside = d.reconciliation.reduce((n, r) => n + r.outside, 0), shown = beyond(d).length;
  return {
    note: `what is left after every line, since ${month(d.balanced_since)}`,
    footer: !outside ? `Every month closes within the ${d.rounding_kb} kb that rounding allows. These are the largest gaps.`
      : shown < outside ? `The ${shown} largest of ${num(outside, "", 0)} gaps that rounding cannot explain.` : `Every other month closes within the ${d.rounding_kb} kb that rounding allows.`,
  };
}

function Results({ data }: { data: Answer }) {
  const [id, setId] = useParam("check", ""), isPast = useApp((a) => a.asOf !== null), failed = data.checks.filter((c) => !c.ok), passed = data.checks.length - failed.length;
  const rows = useMemo(() => [...data.checks].sort((a, b) => Number(a.ok) - Number(b.ok)), [data.checks]);     // what failed comes first
  const groups = useMemo(() => new Map(data.stages.map((x) => [x.id, x.name])), [data.stages]);
  const columns = useMemo((): Fitting<Check>[] => [
    { id: "name", header: "Check", width: 300, grow: 1, value: nameOf },
    { id: "result", header: "Result", width: 74, align: "left", value: (c) => (c.ok ? "Passed" : "Failed"), cell: (c) => <><Dot mark={c.ok ? "ok" : c.critical ? "down" : "partial"} />{c.ok ? "Passed" : "Failed"}</> },
    { id: "effect", header: "If it fails", width: 94, align: "left", from: 640, about: "If a check that blocks fails, the new data does not go live, and the data before it stays on screen.", value: effect },
    { id: "detail", header: "What it found", width: 142, grow: 2, align: "left", value: (c) => tidy(c.detail), cell: (c) => <span className={s.cut}>{tidy(c.detail)}</span> },
  ], []);
  const chosen = data.checks.find((c) => c.name === id) ?? failed[0], verdict = failed.length === 0 ? "Every check passed." : failed.some((c) => c.critical) ? "" : failed.length === 1 ? "The one that failed is a warning. It does not make the data unusable." : "The ones that failed are warnings. They do not make the data unusable.";
  return (
    <>
      <div className={s.verdict}>
        <p className={s.lead}><b>{num(passed, "", 0)} of {num(data.checks.length, "", 0)}</b> checks passed. <span>{verdict}{!!data.unusual?.length && ` ${num(data.unusual.length, "", 0)} new ${data.unusual.length === 1 ? "figure deserves" : "figures deserve"} a second look, below.`}{isPast && " The checks test the whole dataset, also what was not public yet on the date on screen."}</span></p>
        {data.rejected && (
          <div className={s.news} data-mark="down">
            <strong>A newer build was rejected. BARREL kept the data before it.</strong>
            {data.rejected.failed.map((c) => <p key={c.name}>{nameOf(c)}: {tidy(c.detail)}</p>)}
          </div>
        )}
        {data.warnings.map((w) => <p key={w} className={s.news} data-mark="partial">{tidy(w)}</p>)}
        {data.notes.map((w) => <p key={w} className={s.news}>{w}</p>)}
        {chosen && (
          <div className={s.news} data-mark={chosen.ok ? undefined : chosen.critical ? "down" : "partial"} aria-live="polite">
            <strong>{nameOf(chosen)}: {chosen.ok ? "passed" : "failed"}</strong>
            <p>{tidy(chosen.detail)}</p>
          </div>
        )}
      </div>
      <Fitted label="Checks" columns={columns} rows={rows} rowKey={(c) => c.name} sortable follow selected={chosen?.name ?? null} onSelect={(c) => setId(c.name)} sectionOf={(c) => short(groups.get(c.stage ?? "") ?? "Other")} />
    </>
  );
}

const UNUSUAL = "New figures that moved far more than usual", USUAL = "Nine out of ten changes at this time of year, over the last ten years, were between these two.";
const count = (r: Figure) => `From ${num(r.earlier_changes, "", 0)} earlier changes`;

/** The newest figures of the lines that BARREL works with, if they moved far outside their range of the last ten years. */
function Unusual({ rows }: { rows: Figure[] | null }) {
  const isPast = useApp((a) => a.asOf !== null), nameOf = useSeriesName();
  const columns = useMemo((): Fitting<Figure>[] => {
    // Prices belong to a place that is no region of BARREL, so they keep the name that EIA gives them.
    const called = (r: Figure) => { const name = nameOf(r.key); return name === r.key ? eiaName(r.name) : name; };
    return [
      { id: "name", header: "Figure", width: 200, grow: 6, value: called, onOpen: (r) => useApp.getState().explain(r.ref) },
      { id: "period", header: "For", width: 82, align: "left", value: (r) => r.period, text: (r) => period(r.period, r.freq) },
      { id: "unit", header: "Unit", width: 44, align: "left", value: (r) => r.unit },
      { id: "value", header: "Now", width: 58, grow: 1, from: 640, data_class: "REPORTED", unit: (r) => r.unit, value: (r) => r.value, lineage: (r) => r.ref },
      { id: "change", header: "Change", width: 64, grow: 1, change: true, data_class: "DERIVED", about: "Against the period before.", unit: (r) => r.unit, value: (r) => r.change, rank: (r) => Math.abs(r.change ?? 0), lineage: (r) => () => moveOf(r, called(r)) },
      { id: "low", header: "Usually from", width: 78, grow: 1, data_class: "DERIVED", about: USUAL, value: (r) => r.usual_low, text: (r) => delta(r.usual_low, r.unit), tip: count },
      { id: "high", header: "to", width: 58, grow: 1, data_class: "DERIVED", about: USUAL, value: (r) => r.usual_high, text: (r) => delta(r.usual_high, r.unit), tip: count },
    ];
  }, [nameOf]);
  if (!rows?.length) return <p className={s.nothing}>{!rows ? "This dataset is older than this check. Refresh the data to run it." : isPast ? "BARREL looks at the newest figures only, and they were not public yet on the date on screen." : "None. Every new figure moved about as far as it usually does at this time of year."}</p>;
  return <Fitted label={UNUSUAL} columns={columns} rows={rows} rowKey={(r) => r.key} sortable />;
}

/** Names of the groups, short enough to stand in front of a row. */
const SHORT: Record<string, string> = { "EIA petroleum data": "Petroleum", "EIA Short-Term Energy Outlook": "Outlook", "Refinery capacity": "Refineries", "Degree days": "Weather", "Demand by state": "States", "Treasury bill rates": "Rates" };
const short = (name: string) => SHORT[name] ?? name;

function Balances({ data }: { data: Answer }) {
  const vocab = useVocab(), rounding = data.rounding_kb;
  const columns = useMemo((): Fitting<Balance>[] => [
    { id: "product", header: "Product", width: 118, grow: 3, value: (r) => vocab.product(r.product)?.name ?? r.product },
    { id: "months", header: "Months", width: 58, grow: 1, from: 420, about: "Every PADD and the US, month by month.", digits: 0, value: (r) => r.months },
    { id: "p99", header: "99% within", unit: "kb", hideUnit: true, width: 72, grow: 1, about: "Only one month in a hundred has a larger gap.", value: (r) => r.p99_abs_kb },
    { id: "within", header: "Inside rounding", unit: "%", width: 108, grow: 1, about: `Share of months with a gap of ${rounding} kb or less, which rounding explains.`, digits: 2, value: (r) => (r.within_rounding === null ? null : r.within_rounding * 100) },
    { id: "outside", header: "Outside", width: 58, grow: 1, about: "Months with a larger gap. Each one is in the list below.", digits: 0, value: (r) => r.outside },
  ], [vocab, rounding]);
  return <Fitted label="Monthly balances" columns={columns} rows={data.reconciliation} rowKey={(r) => r.product} sortable empty="This dataset has no monthly balances to test." />;
}

/** So many rows if every month closes, because then the list only shows how small the gaps are. */
const FEW = 5;

function Gaps({ data }: { data: Answer }) {
  const vocab = useVocab(), rows = useMemo(() => { const large = beyond(data); return large.length ? large : data.largest_gaps.slice(0, FEW); }, [data]);
  const columns = useMemo((): Fitting<Gap>[] => [
    { id: "product", header: "Product", width: 132, grow: 3, value: (r) => vocab.product(r.product)?.name ?? r.product, onOpen: (r) => useApp.getState().open("balance", { product: r.product, region: r.region, freq: "M", at: r.period }) },
    { id: "region", header: "Region", width: 98, grow: 1, align: "left", value: (r) => vocab.region(r.region)?.short ?? r.region },
    { id: "period", header: "Month", width: 64, grow: 1, align: "left", value: (r) => r.period, text: (r) => month(r.period) },
    { id: "kb", header: "Gap", unit: "kb", width: 64, grow: 1, change: true, about: "Each figure opens the lines of its balance.", value: (r) => r.residual_kb, rank: (r) => Math.abs(r.residual_kb ?? 0), lineage: (r) => r.ref },
    { id: "kbd", header: "Gap", unit: "kb/d", width: 72, grow: 1, change: true, from: 420, about: "The same as a daily rate.", value: (r) => r.residual_kbd, rank: (r) => Math.abs(r.residual_kbd ?? 0), lineage: (r) => r.ref },
  ], [vocab]);
  return <Fitted label="Months that balance worst" columns={columns} rows={rows} rowKey={(r) => `${r.product}.${r.region}.${r.period}`} sortable sort={{ column: "kb", descending: true }} rowTip={tip} empty="No month of this dataset has a gap." />;
}
const tip = (r: Gap) => `Open the balance for ${month(r.period)}`;

function Stages({ data, zone }: { data: Answer; zone: string | undefined }) {
  const columns = useMemo((): Fitting<Stage>[] => [
    { id: "name", header: "Group", width: 154, grow: 3, value: (r) => r.name },
    { id: "ok", header: "Result", width: 66, grow: 1, align: "left", value: (r) => (r.ok ? "Done" : "Failed"), cell: (r) => <><Dot mark={r.ok ? "ok" : "down"} />{r.ok ? "Done" : "Failed"}</>, tip: (r) => r.error ?? undefined },
    { id: "at", header: "Finished", width: 138, grow: 1, align: "left", value: (r) => r.refreshed_at, text: (r) => (r.refreshed_at ? moment(r.refreshed_at, zone) : ""), tip: (r) => (r.kept_previous.length ? `Kept from the build before: ${inSentence(r.kept_previous.join(", "))}` : undefined) },
    { id: "took", header: "Took", width: 72, grow: 1, from: 420, value: (r) => r.seconds, text: (r) => (r.seconds === null ? "" : lasted(r.seconds)) },
  ], [zone]);
  return <Fitted label="Last build of each group of sources" columns={columns} rows={data.stages} rowKey={(r) => r.id} sortable empty="The build kept no record of its steps." />;
}
