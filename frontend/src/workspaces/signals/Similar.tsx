import { Fragment, useMemo, useState } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useParam } from "@/app/params";
import { PathChart, type Path } from "@/charts";
import { Button, cx, DataTable, day, delta, inSentence, Legend, num, Panel, PanelGrid, Segmented, Select, SplitPane, useSize, withUnit, type Column, type PanelData, type Tone } from "@/ui";
import { Early, Gap, Notes, Register, useNotes, Waiting } from "./bits";
import { useCoverage, useStale, useSubject } from "./data";
import { compared, isNarrow } from "./facts";
import s from "./signals.module.css";

type Answer = Schema<"AnalogResponse">;
type Measure = Answer["summary"][number]["measure"];
const MEASURES: Measure[] = ["stocks", "price", "spread"];
/** What the server followed. The public edition has no prices, so only stocks are left. */
const measuresOf = (d: Answer) => MEASURES.filter((m) => d.summary.some((x) => x.measure === m));
/** Short names for the columns. The server's own name is in the tooltip. */
const SHORT: Record<string, string> = { stocks: "Stocks", momentum: "4-wk change", supply: "Supply", imports: "Imports", outflow: "Outflow", utilization: "Utilization", exports: "Exports", price: "Price move", spread: "Spread", weather: "HDDs" };

/** The earlier weeks most like this one, what followed them, and whether that has ever been a useful guide. */
export function Similar() {
  const subject = useSubject(), { product, region, at, key, pickWeek } = subject;
  const [count, setCount] = useParam("matches", "10"), [metric, setMetric] = useParam<"mahalanobis" | "euclidean">("distance", "mahalanobis"), [after, setAfter] = useParam("after", "4"), [match, setMatch] = useParam("match", "");
  const { query: known, ready, gap, early, view } = useCoverage("analogs", subject), query = useApi("/api/signals/analogs", { product, region, at, count: Number(count), metric }, { enabled: ready }), stale = useStale(query, `${key}|${count}|${metric}`) || !view;
  const [measure, size] = useSize<HTMLDivElement>(), stacked = isNarrow(size.width), [pointed, setPointed] = useState<string | null>(null), d = query.data, columns = useMemo(() => (d ? columnsOf(d, Number(after)) : []), [d, after]), rows = useMemo(() => (d ? rowsOf(d) : []), [d]);
  useNotes(useMemo(() => d && [{ title: "How similar weeks are found", lines: [d.method] }, { title: "How the method was tested", lines: [d.test_note, d.verdict] }, { title: "Limits", lines: d.limitations }], [d]));

  if (gap) return <Gap view={gap} />;
  if (early) return <Early view={early} />;
  if (known.error || query.error) return <Waiting rows={16} request={known.error ? known : query} />;
  if (!d) return <Panel title="Similar periods"><Waiting rows={16} request={query} /></Panel>;
  const chosen = d.analogs.find((a) => a.week === match), name = inSentence(d.title), measures = measuresOf(d), source = d.features.some((f) => f.id === "weather") ? "EIA, NOAA" : "EIA";
  return (
    <div ref={measure} className={s.room}><SplitPane id="signals-similar" direction="column" initial="content" most={0.58} min={[230, 290]}>
      <Panel className={s.long} title={`Weeks most like ${day(d.at)}: ${name}`} classes="DERIVED" stale={stale} source={source} footer={<Notes source={source}><span>{d.limitations[1]}</span></Notes>} date={`${num(d.candidates, "", 0)} earlier ${d.candidates === 1 ? "week" : "weeks"} compared, ${d.first_week.slice(0, 4)} to ${d.last_week.slice(0, 4)}`}
        tools={<>
          {chosen && <Button small quiet data-tip="Every screen moves to that week" onClick={() => pickWeek(chosen.week)}>Go to {day(chosen.week)}</Button>}
          <Select small label="Number of matches" prefix="Matches" value={count} onChange={setCount} options={["5", "10", "15", "20", "25"].map((n) => ({ value: n, label: n }))} />
          <Segmented small label="How distance is measured" value={metric} onChange={setMetric} options={[{ value: "mahalanobis", label: "Overlap removed", tip: "Mahalanobis distance. Features that usually move together count once." }, { value: "euclidean", label: "All features equal", tip: "Euclidean distance. Every feature counts in full, also when two say the same thing." }]} />
          <Segmented small label="Weeks after" value={after} onChange={setAfter} options={d.horizons.map((h) => ({ value: String(h), label: `${h} wk`, tip: `Show what followed after ${h} ${h === 1 ? "week" : "weeks"}` }))} />
        </>}>
        <div className={cx(s.answer, s.plain)}><p><b>{d.headline}</b> <span className={s.said}>{d.limitations[0]}</span></p><p className={s.verdictLine}>{d.verdict}</p></div>
        <div className={s.fits}><DataTable label={`Weeks most like ${day(d.at)}, ${name}`} columns={columns} rows={rows} rowKey={(r) => r.week} follow selected={chosen?.week ?? null} onSelect={(r) => setMatch(r.now || r.week === match ? null : r.week)} onHover={(r) => setPointed(r && !r.now ? r.week : null)} weight={(r) => (r.now ? undefined : "quiet")} /></div>
      </Panel>
      <PanelGrid columns={stacked ? "minmax(0, 1fr)" : `repeat(${measures.length}, minmax(0, 1fr))`} rows={stacked ? `repeat(${measures.length}, 340px)` : undefined} className={s.scroll}>
        {measures.map((m) => <Followed key={m} answer={d} measure={m} stale={stale} focus={pointed ?? chosen?.week ?? null} onPick={(x) => setMatch(x === match ? null : x)} onHover={setPointed} />)}
      </PanelGrid>
    </SplitPane></div>
  );
}

interface Row { week: string; now: boolean; similarity: number | null; features: Map<string, { z: number | null; value: number | null }>; outcomes: Record<string, (number | null)[]> }
function rowsOf(d: Answer): Row[] {
  const read = (list: { id: string; z: number | null; value: number | null }[]) => new Map(list.map((f) => [f.id, f]));
  return [{ week: d.at, now: true, similarity: null, features: read(d.features), outcomes: {} }, ...d.analogs.map((a) => ({ week: a.week, now: false, similarity: a.similarity, features: read(a.features), outcomes: a.outcomes }))];
}

/** Far enough from normal to colour: one usual spread for a light tint, two for a strong one. */
const toneOf = (z: number | null | undefined): Tone | undefined => (typeof z !== "number" ? undefined : z <= -2 ? "lower" : z <= -1 ? "low" : z >= 2 ? "higher" : z >= 1 ? "high" : undefined);

function columnsOf(d: Answer, after: number): Column<Row>[] {
  const i = Math.max(0, d.horizons.indexOf(after)), followed = `${measuresOf(d).length > 1 ? "What followed after" : "After"} ${after} ${after === 1 ? "week" : "weeks"}`, unit = (m: Measure) => d.summary.find((x) => x.measure === m)?.unit ?? "";
  return [
    { id: "week", header: "Week ending", width: 112, value: (r) => r.week, text: (r) => day(r.week) },
    { id: "similarity", header: "Closer than", unit: "% of pairs", about: "Similarity: the share of all pairs of earlier weeks that are further apart than the week on screen and this one. Even an ordinary match beats most pairs.", width: 126, value: (r) => r.similarity, text: (r) => (r.now ? "" : (r.similarity ?? 0) >= 99.95 ? ">99.9" : num(r.similarity, "%")) },
    ...d.features.map((f): Column<Row> => ({
      id: f.id, header: SHORT[f.id] ?? f.label, group: "Distance from normal then, in units of the usual spread", about: `${f.label}, against the five years before. Distances are counted up to 5.`, width: f.id === "momentum" ? 84 : 72, grow: 1, digits: 1, value: (r) => r.features.get(f.id)?.z,
      text: (r) => { const x = r.features.get(f.id), text = delta(x?.z, "", 1); return typeof x?.value === "number" ? compared(text) : text; }, tone: (r) => toneOf(r.features.get(f.id)?.z), tip: (r) => { const x = r.features.get(f.id); return typeof x?.value !== "number" ? "Not reported for this week" : `${f.label}: ${withUnit(x.value, f.unit, f.unit === "$/bbl" ? 2 : undefined)}${x.z === null ? "\nThere are too few earlier years to say what was normal." : ""}`; },
    })),
    ...measuresOf(d).map((m): Column<Row> => ({ id: `after-${m}`, header: { stocks: "Stocks", price: "Price", spread: "Spread" }[m], unit: unit(m) === "% of normal" ? "%" : unit(m), group: followed, pin: "right", about: d.summary.find((x) => x.measure === m)?.label, width: m === "spread" ? 88 : 70, digits: unit(m) === "$/bbl" ? 2 : 1, change: true, value: (r) => (r.now ? undefined : (r.outcomes[m]?.[i] ?? null)), text: (r) => (r.now ? "" : delta(r.outcomes[m]?.[i], unit(m), unit(m) === "$/bbl" ? 2 : 1)) })),
  ];
}

const TITLES: Record<Measure, string> = { stocks: "Stocks afterwards", price: "Price afterwards", spread: "Spread afterwards" };
/** What followed the similar weeks, beside what usually follows any week, and what the replay through history says about it. */
function Followed({ answer: d, measure, stale, focus, onPick, onHover }: { answer: Answer; measure: Measure; stale: boolean; focus: string | null; onPick: (week: string) => void; onHover: (week: string | null) => void }) {
  const view = useMemo(() => {
    const rows = d.horizons.map((h) => d.summary.find((x) => x.measure === measure && x.weeks === h)), tests = d.horizons.map((h) => d.validation.find((x) => x.measure === measure && x.weeks === h));
    const unit = rows[0]?.unit ?? "", table: PanelData = {
      name: `${TITLES[measure]}, the middle and the tests`, columns: [{ label: "Weeks after" }, { label: "Similar weeks, middle", unit }, { label: "All earlier weeks, middle", unit }, { label: "Gain in tests over all earlier weeks", unit: "%" }, { label: "Gain in tests over a simple rule", unit: "%" }],
      rows: () => d.horizons.map((h, i) => [h, rows[i]?.analogs.median, rows[i]?.all_weeks.median, tests[i]?.skill, tests[i]?.rule_skill]),
    };
    return {
      rows, tests, unit, table, steps: [0, ...d.horizons], paths: d.analogs.map((a): Path => ({ id: a.week, name: `After ${day(a.week)}`, values: [0, ...(a.outcomes[measure] ?? [])] })),
      middle: { id: "middle", name: "Similar weeks, middle", values: [0, ...rows.map((r) => r?.analogs.median ?? null)] },
      against: { name: "All earlier weeks", low: [0, ...rows.map((r) => r?.all_weeks.low ?? null)], high: [0, ...rows.map((r) => r?.all_weeks.high ?? null)], middle: [0, ...rows.map((r) => r?.all_weeks.median ?? null)] },
    };
  }, [d, measure]);
  const label = view.rows[0]?.label ?? "", digits = view.unit === "$/bbl" ? 2 : 1;
  // Beside an open context panel there is room for short names only. The tooltips say the rest.
  const [attach, size] = useSize<HTMLDivElement>(), brief = size.width > 0 && size.width < 390;
  /** The same test in every market, so that one good result among many is not taken for skill. */
  const elsewhere = (i: number, better: "better" | "rule_better", worse: "worse" | "rule_worse") => { const o = d.overall.find((x) => x.measure === measure && x.weeks === d.horizons[i]); return o && `All ${o.markets} markets: clearly better in ${o[better] || "none"}, clearly worse in ${o[worse] || "none"}`; };
  /** A result is shaded only if it holds after allowing for all the tests that were run. */
  const test = (skill: number | null | undefined, result: string | undefined, elsewhere: string | undefined) => <td className={cx(result === "better" && s.better, result === "worse" && s.worse)} data-tip={result && [`${result === "better" ? "Clearly better" : result === "worse" ? "Clearly worse" : "No clear difference"}, tested to ${d.tested_to ? day(d.tested_to) : ""}`, elsewhere].filter(Boolean).join("\n")}>{skill === null || skill === undefined ? "" : `${delta(skill, "%", 0)}%`}</td>;
  return (
    <Panel title={TITLES[measure]} file={`${TITLES[measure]}, weeks like ${day(d.at)}, ${inSentence(d.title)}`} unit={view.unit} classes="DERIVED" stale={stale} source="EIA" date={`Week ending ${day(d.at)}`}>
      <p className={cx(s.chartNote, s.lines)}><b data-tip-cut={label}>{label}</b><span>Thin lines: one match each. Band: 8 in 10 of all earlier weeks.</span></p>
      <PathChart label={`${TITLES[measure]}, ${inSentence(d.title)}: ${measure === "stocks" ? inSentence(label) : label}`} steps={view.steps} stepName="weeks after" unit={view.unit === "% of normal" ? "%" : view.unit} paths={view.paths} middle={view.middle} against={view.against} legend={false} focus={focus} onPick={onPick} onHover={onHover} empty="No earlier week is comparable, so there is nothing to follow." />
      <Register data={view.table} />
      <div ref={attach} className={s.fold}><table className={s.followed}>
        <thead><tr><th scope="col">Weeks after</th>{d.horizons.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>
          <tr><th scope="row" data-tip="The middle of what followed the similar weeks"><Legend items={[{ id: "similar", label: brief ? "Similar weeks" : "Similar weeks, middle", colour: "--ink-1" }]} /></th>{view.rows.map((r, i) => <td key={i}>{d.analogs.length ? delta(r?.analogs.median, view.unit, digits) : ""}</td>)}</tr>
          <tr><th scope="row" data-tip="The middle of what followed every earlier week"><Legend items={[{ id: "all", label: brief ? "All earlier weeks" : "All earlier weeks, middle", colour: "--ink-2", mark: "dash" }]} /></th>{view.rows.map((r, i) => <td key={i}>{delta(r?.all_weeks.median, view.unit, digits)}</td>)}</tr>
          <tr><th scope="row" data-tip={`How much smaller the error was in tests than with the record of all earlier weeks. Below zero it was larger. ${d.test_note}`}>{brief ? "Gain over all weeks" : "Gain in tests over all earlier weeks"}</th>{view.tests.map((t, i) => <Fragment key={i}>{test(t?.skill, t?.result, elsewhere(i, "better", "worse"))}</Fragment>)}</tr>
          <tr><th scope="row" data-tip={`How much smaller the error was in tests than with a simple rule: ${measure === "stocks" ? "stocks drift back to normal" : "prices stay where they are"}. Below zero it was larger.`}>{brief ? "Gain over a simple rule" : "Gain in tests over a simple rule"}</th>{view.tests.map((t, i) => <Fragment key={i}>{test(t?.rule_skill, t?.rule_result, elsewhere(i, "rule_better", "rule_worse"))}</Fragment>)}</tr>
        </tbody>
      </table></div>
    </Panel>
  );
}
