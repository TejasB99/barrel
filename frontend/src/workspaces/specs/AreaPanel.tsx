import { useMemo, type ReactNode } from "react";
import { atStart, ClassTag, cx, day as dayName, Loaded, num, Num, Panel, shortDay, TextButton, usePanelData, type PanelData } from "@/ui";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/api/client";
import type { Area, AreaRules, RuleMap } from "./data";
import { Documents } from "./Documents";
import { ACTION, psi, shortLimit, type Level } from "./limits";
import { demandLineage, limitLineage } from "./lineage";
import { AreaPicker } from "./pickers";
import { onDay } from "./when";
import s from "./specs.module.css";

interface AreaPanelProps {
  query: UseQueryResult<AreaRules, ApiError>;
  /** Every area of the year, to choose from, and what comes next in each one. */
  map: RuleMap | undefined;
  regionName: (id: string) => string;
  level: Level;
  onPick: (area: Area) => void;
  onLevel: (level: Level) => void;
}

/** One area in full: its limit at each step of the chain, what comes next, and the rules behind it, layer by layer. */
export function AreaPanel({ query, map, regionName, level, onPick, onLevel }: AreaPanelProps) {
  const a = query.data, areas = map?.areas ?? NO_AREAS;
  return (
    <Panel title={a?.label ?? "Area"} classes={a ? "REPORTED" : []} file={a && `Gasoline limits, ${a.label}, ${a.date.slice(0, 4)}`} note={a && a.share.value !== null && `${num(a.share.value, "%")}% of US demand`} stale={query.isPlaceholderData}
      tools={<AreaPicker label="Find another area" placeholder="Find an area" areas={areas} regionName={regionName} width={132} onPick={onPick} />}>
      <Loaded query={query} rows={9} className={cx(s.scrolls, "fades")}>{(d) => <Rules area={d} level={level} map={map} onPick={onPick} onLevel={onLevel} />}</Loaded>
    </Panel>
  );
}

const NO_AREAS: Area[] = [];

function Rules({ area: a, level, map, onPick, onLevel }: { area: AreaRules; level: Level; map: RuleMap | undefined; onPick: (area: Area) => void; onLevel: (level: Level) => void }) {
  usePanelData(useMemo((): PanelData => ({
    name: `Limits in ${a.label}, ${a.date.slice(0, 4)}`, columns: [{ label: "Level" }, { label: "First day" }, { label: "Last day" }, { label: "Without ethanol", unit: "psi" }, { label: "With 10% ethanol", unit: "psi" }, { label: "With 10 to 15% ethanol", unit: "psi" }, { label: "Limit" }, { label: "Rule" }, { label: "Status" }],
    rows: () => a.periods.map((p) => [a.today.find((t) => t.level === p.level)?.name ?? p.level, p.start, p.end, p.limits?.base.psi, p.limits?.e10.psi, p.limits?.e15.psi, p.limits?.text ?? "No summer limit", p.rule, p.action && ACTION[p.action]]),
  }), [a]), "table");
  // The map answers for itself. While one of the two is a day ahead of the other, what comes next would belong to another day.
  const areas = map?.areas ?? NO_AREAS, next = map?.date === a.date && map.level === a.level ? areas.find((x) => x.id === a.id)?.next : undefined;
  const now = a.today.find((t) => t.level === level) ?? a.today[0]!, federal = a.rules.filter((r) => r.layer === "federal"), state = a.rules.filter((r) => r.layer === "state");
  const near = areas.filter((x) => x.state === a.state && x.id !== a.id), known = now.limits?.e10.psi ?? null;
  return (
    <>
      <div className={s.answer}>
        {known !== null ? <span className={s.figure}><Num lead value={known} unit="psi" text={pairOf(now)} lineage={() => limitLineage(a, now)} /><small>psi</small></span> : <span className={cx(s.figure, s.words)}>{now.limits ? "Not known" : now.class_id === "exempt" ? "Not covered" : "No summer limit"}</span>}
        <p>{now.limits && <b>{known === null ? safeText(now.limits.text) : now.limits.base.psi === known ? "With or without ethanol. " : "Without ethanol, and with 10%. "}</b>}{now.reason}</p>
      </div>
      <table className={s.chain} aria-label="Limits along the chain">
        <thead><tr><th scope="col">Who</th><th scope="col">Limit, psi</th><th scope="col">Since</th><th scope="col">Until</th></tr></thead>
        <tbody>
          {a.today.map((t) => (
            <tr key={t.level} aria-selected={t.level === level}>
              <th scope="row"><button type="button" onClick={() => onLevel(t.level)} data-tip="Show this level on the map">{t.name}</button></th>
              <td>{t.limits && t.limits.e10.psi !== null ? <Num value={t.limits.e10.psi} unit="psi" text={pairOf(t)} lineage={() => limitLineage(a, t)} /> : t.limits ? "not known" : t.class_id === "exempt" ? "not covered" : "no summer limit"}</td>
              <td>{t.since ? dayName(t.since) : "always"}</td><td>{t.until ? dayName(t.until) : "no end"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <dl className={s.facts}>
        {next && <Fact name="Then">{next.text}</Fact>}
        <Fact name="Grade">{a.grade.name ? <>{a.grade.name}{a.grade.neat !== null && `, at most ${psi(a.grade.neat)} psi before ethanol and ${psi(a.grade.finished)} after it`}. {a.grade.operator_grades && <small>{a.grade.operator_grades}</small>}</> : a.grade.text}</Fact>
        <Fact name="E15">{a.e15.text}</Fact>
        {a.cautions.filter((c) => !a.e15.text.includes(c)).map((c, i) => <Fact key={c} name={i ? "" : "Check"}>{c}</Fact>)}
        {near.length > 0 && <Fact name={`Also in ${a.state}`}><span className={s.links}>{near.map((x) => <TextButton key={x.id} onClick={() => onPick(x)}>{x.name}</TextButton>)}</span></Fact>}
      </dl>
      <Layer title="Federal rules">{federal.map((r) => <Rule key={r.id} rule={r} area={a} />)}</Layer>
      <Layer title="State rules">{state.length ? state.map((r) => <Rule key={r.id} rule={r} area={a} />) : <p className={s.none}>BARREL knows of none.</p>}</Layer>
      <Layer title="Pipeline grades" about="Commercial practice, not law">
        {a.pipelines.length ? a.pipelines.map((p) => <Operator key={p.id} pipeline={p} area={a} />) : <p className={s.none}>BARREL knows of no pipeline that publishes grades for this state.</p>}
      </Layer>
      {a.waivers.length > 0 && <Layer title="Waivers" about="within a year of this day">{a.waivers.map((w) => <Line key={w.id} name={w.name.split(", in force")[0]!} status={`${shortDay(w.start)} to ${dayName(w.end)}`}><p>{[w.where, w.notes].filter(Boolean).join(". ")}</p><Documents ids={w.source_ids} sources={a.sources} /></Line>)}</Layer>}
      <Layer title="Counties and demand">
        {a.demand.value !== null && <p>Gasoline demand of <Num of={a.demand} showUnit lineage={() => demandLineage(a)} /> <ClassTag of="ESTIMATED" /> in {a.demand.period}.</p>}
        <Line name={`${a.counties.length} ${a.counties.length === 1 ? "county" : "counties"}`} status={a.split_note ? "Some only in part" : ""}><p>{a.counties.map((c) => c.name + (c.split ? " (part)" : "")).join(", ")}.</p></Line>
      </Layer>
    </>
  );
}

/** "7.4", or "7.8 / 8.8" where 10% ethanol gets extra room. */
const pairOf = ({ limits }: AreaRules["today"][number]) => shortLimit({ base: limits?.base.psi ?? null, e10: limits?.e10.psi ?? null });
/** What is legal although the limit is not known: "7.0 psi, or 8.0 psi with 10% ethanol, is legal in any case." */
const safeText = (text: string) => { const rest = text.replace(/^not known(, but )?/i, ""); return rest && `${atStart(rest)}. `; };
export const Fact = ({ name, children }: { name: string; children: ReactNode }) => <><dt>{name}</dt><dd>{children}</dd></>;
export const Layer = ({ title, about, children }: { title: string; about?: string; children: ReactNode }) => <section className={s.layerOf}><h3>{title}{about && <span>{about}</span>}</h3>{children}</section>;

/** A line that opens to show what stands behind it. */
export const Line = ({ name, status, quiet, children }: { name: string; status: ReactNode; quiet?: boolean; children: ReactNode }) => (
  <details className={cx(s.line, quiet && s.quiet)}><summary><span data-tip-cut={name}>{name}</span><em>{status}</em></summary>{children}</details>
);

function Rule({ rule: r, area }: { rule: AreaRules["rules"][number]; area: AreaRules }) {
  return (
    <Line name={r.name} status={ACTION[r.now]} quiet={r.now === "out_of_season"}>
      <p>{r.limit && <b>{r.limit}. </b>}{r.season && `${r.season}. `}{r.text}</p>
      {r.warning && <p className={s.warning}>{r.warning}</p>}
      <Documents ids={r.source_ids} sources={area.sources} />
    </Line>
  );
}

/** What one operator publishes. Without a public document its grades stay unknown, and BARREL does not guess them from the law. */
function Operator({ pipeline: p, area }: { pipeline: AreaRules["pipelines"][number]; area: AreaRules }) {
  const now = p.lines.flatMap((l) => { const step = onDay(l.steps, area.date); return step ? [step] : []; })[0], hasDates = p.lines.some((l) => l.steps.length);
  const status = !p.public ? "No public document" : now?.psi ? `${psi(now.psi)} psi ${now.before_ethanol ? "before" : "after"} ethanol` : hasDates ? "Nothing for this day" : p.lines.length ? `No dates for ${area.date.slice(0, 4)}` : "No schedule for this area";
  return (
    <Line name={p.name} quiet={!p.public} status={status}>
      {p.lines.map((l, i) => (
        <table key={i} className={s.schedule}>
          <caption>{[l.product, l.codes && `grade ${l.codes}`, l.place].filter(Boolean).join(", ")}{l.note ? <small>{l.note}</small> : l.counts_at && <small>{l.counts_at}</small>}</caption>
          <tbody>{l.steps.map((x) => <tr key={x.start} aria-current={x.start <= area.date && area.date <= x.end ? "date" : undefined}><th scope="row">{shortDay(x.start)} to {shortDay(x.end)}</th><td>{psi(x.psi)} psi {x.before_ethanol ? "before" : "after"} ethanol {x.data_class === "ESTIMATED" && <ClassTag of="ESTIMATED" />}</td></tr>)}</tbody>
        </table>
      ))}
      {p.sulfur_max_ppm !== null && <p>At most {num(p.sulfur_max_ppm, "", 0)} ppm sulfur{p.benzene_max_pct !== null && ` and ${num(p.benzene_max_pct, "", 1)}% benzene`}.</p>}
      <p>{p.text}{p.document_date && ` The document is of ${dayName(p.document_date)}.`}</p>
      <Documents ids={p.source_ids} sources={area.sources} />
    </Line>
  );
}
