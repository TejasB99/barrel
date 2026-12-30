import { useState, type ReactNode } from "react";
import { hasScreen } from "@/app/links";
import { Button, ClassTag, day, inSentence, Loaded, month, num, Num, period, some, TextButton, toast, withUnit, type DataClass } from "@/ui";
import side from "@/app/side.module.css";
import { openPlant, simulateOutage, useRefinery, type Refinery } from "./data";
import { productName } from "./diagram/names";
import { StatusMark } from "./StatusMark";
import s from "./panel.module.css";

/** Units below this many lines are always there. The rest opens with a click. */
const FIRST_UNITS = 7;

/**
 * Everything that BARREL knows and estimates about one refinery. What EIA reports, what the model estimates and what a region
 * reports as a whole stand in sections of their own, so nobody takes one for the other.
 */
export default function RefineryPanel({ id }: { id: string }) {
  const query = useRefinery(id);
  return <Loaded query={query} rows={14}>{(r) => (query.isPlaceholderData && r.id !== id ? null : <Sheet key={r.id} of={r} />)}</Loaded>;
}

function Sheet({ of: r }: { of: Refinery }) {
  const hasRun = r.capacity.value !== null && r.capacity.value > 0;
  return (
    <>
      <section className={`${side.section} ${s.head}`}>
        <h3>{r.name}</h3>
        <p>{r.site}, {r.state}. {r.padd_name}{r.district_name !== r.padd_name && `, ${r.district_name}`}.</p>
        <p>{r.kind_name}: {inSentence(r.kind_rule)}</p>
      </section>
      <Status of={r} />
      {hasRun && <Capacity of={r} />}
      <Units of={r} />
      <Estimate of={r} />
      <OwnerReport of={r} />
      <Region of={r} />
      <Events of={r} />
      <Owners of={r} />
      <Around of={r} />
      <section className={side.section}>
        <p className={s.note}>{r.edition_note} Position {num(r.lat, "", 3)}, {num(r.lon, "", 3)}. {r.location_note}</p>
        {r.limitations.map((x) => <p key={x} className={s.note}>{x}</p>)}
        <p className={s.note}><a href={r.url} target="_blank" rel="noreferrer">{r.source}</a></p>
      </section>
      <Actions of={r} hasRun={hasRun} />
    </>
  );
}

const Heading = ({ title, of, unit }: { title: string; of?: DataClass; unit?: string }) => <div className={s.heading}><h3>{title}</h3>{of && <ClassTag of={of} />}{unit && <span>{unit}</span>}</div>;
const From = ({ source, children }: { source: { publisher: string | null; title: string | null; url: string | null; published: string | null } | null; children?: ReactNode }) =>
  source && <small>{children}{source.url ? <a href={source.url} target="_blank" rel="noreferrer" data-tip={source.title ?? undefined}>{source.publisher ?? "Source"}</a> : source.publisher}{source.published && `, ${/^\d{4}-\d{2}-\d{2}$/.test(source.published) ? day(source.published) : source.published}`}</small>;

/** The condition now, only from a cited report. EIA's yearly label is a different thing and says so. */
function Status({ of: r }: { of: Refinery }) {
  const { status, closure } = r;
  return (
    <section className={side.section}>
      <div className={s.status}>
        <StatusMark of={status.code} closed={!!closure} size={11} /><b>{closure ? `Closed in ${month(`${closure.month}-01`)}` : status.label}</b>
        {closure && <p>{closure.text} <From source={closure.source} /></p>}
        {(!closure || status.code === "unknown") && <p>{status.text} <From source={status.source} /></p>}
        {!closure && <p className={s.note}>{r.eia_class_note}</p>}
      </div>
    </section>
  );
}

function Capacity({ of: r }: { of: Refinery }) {
  const idle = r.capacity_idle.value ?? 0;
  return (
    <section className={side.section}>
      <Heading title="Crude capacity" of="REPORTED" unit={day(r.capacity_date)} />
      <div className={s.lead}><Num value={r.capacity.value} unit="kb/d" tip={r.capacity.note ?? undefined} /><small>kb/d on a calendar day</small></div>
      <table className={s.table}><tbody>
        {r.share_of_padd.value !== null && <tr><td>Share of the {r.padd_name}</td><td>{withUnit(r.share_of_padd.value, "%")}</td></tr>}
        {r.share_of_us.value !== null && <tr><td>Share of the United States</td><td>{withUnit(r.share_of_us.value, "%")}</td></tr>}
        <tr><td>On a day without any stop</td><td>{withUnit(r.capacity_stream_day.value, "kb/d")}</td></tr>
        {idle > 0 && <tr><td data-tip={r.capacity_idle.note ?? undefined}>Idle on that day</td><td>{withUnit(idle, "kb/d")}</td></tr>}
        {r.complexity.value !== null && <tr><td data-tip={r.complexity.note ?? undefined}>Complexity, Nelson index <ClassTag of={r.complexity.data_class} /></td><td>{num(r.complexity.value, "", 1)}</td></tr>}
      </tbody></table>
    </section>
  );
}

/** Reported units, each against all units of its kind in the PADD. */
function Units({ of: r }: { of: Refinery }) {
  const [all, setAll] = useState(false), units = r.units.filter((u) => u.id !== "CDU"), shown = all ? units : units.slice(0, FIRST_UNITS), most = Math.max(1, ...units.map((u) => u.share_of_padd_pct ?? 0));
  if (!units.length) return <section className={side.section}><Heading title="Units" of={r.units_class} /><p>EIA lists no other unit here.</p></section>;
  return (
    <section className={side.section}>
      <Heading title="Units" of={r.units_class} unit="kb/d, share of PADD" />
      <div className={s.units} data-tip={r.units_note}>
        {shown.map((u) => [
          <span key={u.id}>{u.name}</span>, <span key={`${u.id} bar`} className={s.bar}><i style={{ width: `${(100 * (u.share_of_padd_pct ?? 0)) / most}%` }} /></span>,
          <b key={`${u.id} size`}>{num(u.capacity, u.unit)}{u.unit !== "kb/d" && <small> {u.unit}</small>}</b>, <small key={`${u.id} share`}>{u.share_of_padd_pct === null ? "" : withUnit(u.share_of_padd_pct, "%")}</small>,
        ])}
      </div>
      {units.length > FIRST_UNITS && <p className={s.note}><TextButton onClick={() => setAll(!all)}>{all ? "Main units only" : `${units.length - FIRST_UNITS} more units`}</TextButton></p>}
    </section>
  );
}

/** What the site would run and make at the average rate of its region. Nobody reported these figures. */
function Estimate({ of: r }: { of: Refinery }) {
  const e = r.estimate;
  if (!e.throughput) return <section className={side.section}><Heading title="Estimated output" of="UNAVAILABLE" /><p>{e.reason} {e.note}</p></section>;
  const rows = e.products.filter((p) => p.kbd >= 0.05).sort((a, b) => b.kbd - a.kbd);
  return (
    <section className={side.section}>
      <Heading title="Estimated run and output" of={e.data_class} unit="kb/d" />
      <p>Crude run <b data-tip={e.throughput.note ?? undefined}>{num(e.throughput.value, "kb/d")}</b> at the average rate of the {r.padd_name}, <span data-tip={e.utilization?.note ?? undefined}>{withUnit(e.utilization?.value ?? null, "%")}</span>.</p>
      <table className={s.table}>
        <thead><tr><th>Product</th><th>kb/d</th><th data-tip="Percent of the crude run">Yield</th><th data-tip="Share of what the model gives for all refineries of the PADD">Of output</th><th data-tip={`Share of what the PADD used, ${e.demand_months ?? "last 12 months"}`}>Of demand</th></tr></thead>
        <tbody>{rows.map((p) => <tr key={p.id}><td>{productName(p.id, p.name)}</td><td>{some(p.kbd, "kb/d")}</td><td>{withUnit(p.pct_of_crude, "%")}</td><td>{p.share_of_padd_output_pct === null ? "" : withUnit(p.share_of_padd_output_pct, "%")}</td><td>{p.share_of_padd_demand_pct === null ? "" : withUnit(p.share_of_padd_demand_pct, "%")}</td></tr>)}</tbody>
      </table>
      {r.margin && <p style={{ marginTop: 6 }}>Margin at {r.margin.prices_text ?? `spot prices of ${day(r.margin.prices)}`}: <b data-tip={r.margin.gross.note ?? undefined}>{num(r.margin.gross.value, "$/bbl")}</b> gross, <b data-tip={r.margin.cash.note ?? undefined}>{num(r.margin.cash.value, "$/bbl")}</b> after operating cost{r.margin.cash.note?.includes("credits") && " and RINs"}, $ for each barrel of crude.</p>}
      {e.crude && <p className={s.note}>{e.crude}: {num(e.gravity, "", 1)} °API, {num(e.sulfur, "", 2)}% sulfur. {e.crude_note}</p>}
      {[e.accuracy, r.fit?.text, ...e.doubts].map((x) => x && <p key={x} className={s.note}>{x}</p>)}
    </section>
  );
}

/** The yearly figures of the few owners that publish them for this site. */
function OwnerReport({ of: r }: { of: Refinery }) {
  const o = r.owner_report, latest = o?.years[0];
  if (!o || !latest) return null;
  return (
    <section className={side.section}>
      <Heading title={`Published by ${o.owner}`} of="REPORTED" unit="% of throughput" />
      <table className={s.table}>
        <thead><tr><th>Year</th>{o.years.map((y) => <th key={y.year}>{y.year}</th>)}</tr></thead>
        <tbody>
          <tr><td>Throughput, kb/d</td>{o.years.map((y) => <td key={y.year}>{num(y.throughput.value, "kb/d")}</td>)}</tr>
          {latest.parts.map((p) => <tr key={p.id}><td>{p.name}</td>{o.years.map((y) => <td key={y.year}>{num(y.parts.find((x) => x.id === p.id)?.pct, "%")}</td>)}</tr>)}
        </tbody>
      </table>
      <p className={s.note}>{o.text} {o.note} <From source={o.source} /></p>
    </section>
  );
}

/** What EIA reports for the district as a whole. */
function Region({ of: r }: { of: Refinery }) {
  const o = r.observed;
  if (!o.figures.length) return null;
  return (
    <section className={side.section}>
      <Heading title={o.figures[0]!.region_name} of="REPORTED" unit="whole region" />
      <table className={s.table}><tbody>{o.figures.map((f) => <tr key={f.id}><td>{f.name}</td><td><Num of={f} digits={f.unit === "%" ? 1 : 2} /></td><td className={s.quiet}>{f.unit}</td><td className={s.quiet}>{f.period && period(f.period, "M")}</td></tr>)}</tbody></table>
      <p className={s.note}>{o.note}</p>
    </section>
  );
}

const NO_END = "No source in BARREL reports the end.";
function Events({ of: r }: { of: Refinery }) {
  return (
    <section className={side.section}>
      <Heading title="Reported events" unit={r.events.length ? String(r.events.length) : undefined} />
      {r.events.length > 0 && (
        <ul className={s.events}>{r.events.map((e) => (
          <li key={e.id}>
            <b>{e.title}</b><small>{e.when}. {e.category_name}.{e.timing === "open" && ` ${NO_END}`}</small>
            {e.summary && <p>{e.summary}</p>}
            {e.facts.map((f) => <p key={f.date + f.text}>{f.text} <From source={f.source} /></p>)}
            {e.caveats.map((c) => <p key={c} className={s.note}>{c}</p>)}
          </li>
        ))}</ul>
      )}
      <p className={s.note}>{r.events.length ? r.events_note : `BARREL's library has no event at this site. ${r.events_note}`}</p>
    </section>
  );
}

function Owners({ of: r }: { of: Refinery }) {
  return (
    <section className={side.section}>
      <Heading title="Owner" />
      <dl className={side.facts}><dt>Operator</dt><dd>{r.operator}</dd><dt>Parent company</dt><dd>{r.parent}</dd></dl>
      {r.sales.map((x) => <p key={x.date + x.text}><b>{x.when}.</b> {x.text}{x.after_list && " EIA's list still names the seller."} <From source={x.source} /></p>)}
      <p className={s.note}>{r.owner_note} {r.sales_note}</p>
    </section>
  );
}

/** Pipelines, terminals, ports and priced routes near the site. Distance is not proof of a connection. */
function Around({ of: r }: { of: Refinery }) {
  const near = r.nearby.filter((n) => n.count > 0), none = r.nearby.filter((n) => !n.count).map((n) => inSentence(n.name));
  return (
    <section className={side.section}>
      <Heading title="What stands nearby" unit="miles" />
      {near.map((n) => (
        <details key={n.id} className={s.group}>
          <summary>{n.name}<b>{n.count} within {num(n.within_miles, "", 0)}</b></summary>
          <ul className={s.places}>
            {n.places.map((p, i) => <li key={`${p.name} ${i}`}>{p.name}<span>{num(p.miles, "", 1)}</span>{(p.operator || p.detail) && <small>{[p.operator, p.detail].filter(Boolean).join(". ")}</small>}</li>)}
            {n.count > n.places.length && <li><span>{n.count - n.places.length} more</span></li>}
            <li><small data-tip={n.note ?? undefined}>{n.url ? <a href={n.url} target="_blank" rel="noreferrer">{n.source}</a> : n.source}{n.vintage && `, ${n.vintage}`}</small></li>
          </ul>
        </details>
      ))}
      {(["crude_in", "products_out"] as const).map((way) => {
        const list = r.routes.filter((x) => x.direction === way);
        return list.length > 0 && (
          <details key={way} className={s.group}>
            <summary>{way === "crude_in" ? "Ways to bring crude here" : "Ways to take products away"}<b>{list.length} with a cost</b></summary>
            <ul className={s.places}>{list.map((x) => <li key={x.id}>{x.name}<span>{num(x.cost, "$/bbl")} $/bbl</span><small data-tip={x.note ?? undefined}>{x.cost_high - x.cost_low > 0.005 && `${num(x.cost_low, "$/bbl")} to ${num(x.cost_high, "$/bbl")}. `}{x.basis}{x.days !== null && `, ${num(x.days, "", 0)} days`}. <From source={x.sources[0] ?? null} /></small></li>)}</ul>
          </details>
        );
      })}
      {none.length > 0 && <p className={s.note}>None within reach: {none.join(", ")}.</p>}
      <p className={s.note}>{r.nearby_note} {r.routes_note}</p>
    </section>
  );
}

function Actions({ of: r, hasRun }: { of: Refinery; hasRun: boolean }) {
  const [busy, setBusy] = useState(false), closed = !!r.closure;
  if (!hasRun) return null;
  const outage = () => { setBusy(true); simulateOutage(r).catch((e: Error) => toast(`The scenario could not be opened. ${e.message}`, { bad: true })).finally(() => setBusy(false)); };
  return (
    <div className={s.actions}>
      <Button onClick={() => openPlant("process", r.id)}>Open in process model</Button>
      {hasScreen("scenarios") && !closed && <Button onClick={outage} disabled={busy}>Simulate an outage</Button>}
    </div>
  );
}
