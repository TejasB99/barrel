import { useMemo, type CSSProperties, type ReactNode } from "react";
import { useIsPublic } from "@/app/meta";
import { useApp } from "@/app/store";
import { ClassTag, IconButton, inSentence, month, Num, num, NumberBox, Panel, TextButton, usePanelData, withUnit, type DataClass } from "@/ui";
import { put } from "./ask";
import type { Flow, Network } from "./data";
import { gapText, GROUPS, lineCalculation } from "./facts";
import { inRegion, lastResort, limitLineage, money, oneMoreCalculation, optionText, patternCalculation, startsOf, type Region } from "./pattern";
import type { ArcField, Plan } from "./plan";
import { Part, range } from "./Trip";
import s from "./network.module.css";
import t from "./trip.module.css";

interface Shared { net: Network; plan: Plan; change: (patch: Partial<Plan>) => void; stale: boolean }

/** Take a figure of the reader back, or say what stands there without it. */
const Back = ({ usual, unit, what, onClick }: { usual: number | null; unit: string; what: string; onClick: () => void }) => <TextButton onClick={onClick}>{usual === null ? `Remove your ${what}` : `Back to ${num(usual, unit)}`}</TextButton>;

const useArc = ({ plan, change }: Pick<Shared, "plan" | "change">, id: string) => ({
  has: (field: ArcField) => plan.arcs.some((e) => e.id === id && e.field === field),
  /** What the reader typed. A box shows it even while the server refuses it. */
  typed: (field: ArcField) => plan.arcs.find((e) => e.id === id && e.field === field)?.value,
  set: (field: ArcField, value: number | null) => change({ arcs: put(plan.arcs, (e) => e.id === id && e.field === field, value === null ? null : { id, field, value }) }),
});

/** One movement: why the model changes it, the room it has, and what a barrel costs on this way. The boxes hold the figures that the reader can change. */
export function MovementDetail({ net, plan, change, stale, flow: f, onClose }: Shared & { flow: Flow; onClose: () => void }) {
  const arc = useArc({ plan, change }, f.id), usual = (field: ArcField) => f.usual[field], hold = net.binding.find((b) => b.id === f.id);
  const box = (field: ArcField, now: number | null, unit: string, label: string, digits: number, step: number, width: number) => (
    <NumberBox small label={`${label}, ${f.name}, ${unit}`} value={arc.typed(field) ?? (now === null ? null : Number(now.toFixed(digits)))} digits={digits} changed={arc.has(field)} unit={unit} min={0} max={field === "cost" ? 1000 : 100_000} step={step} width={width}
      onChange={(v) => { const was = usual(field); arc.set(field, v !== null && was !== null && Math.abs(v - was) < 0.005 ? null : v); }} />
  );
  const back = (field: ArcField, unit: string, what: string) => arc.has(field) && <Back usual={usual(field)} unit={unit} what={what} onClick={() => arc.set(field, null)} />;
  usePanelData(useMemo(() => ({
    name: `Cost of a trip, ${f.name}`, columns: [{ label: "Cost" }, { label: "Value", unit: "$/bbl" }, { label: "Low", unit: "$/bbl" }, { label: "High", unit: "$/bbl" }, { label: "Basis" }, { label: "How" }],
    rows: () => [...f.lines.map((l) => [l.label, l.value, l.low, l.high, l.basis, l.how]), ["Cost in the model", f.cost.value, null, null, "", f.trip]],
  }), [f]), "table");
  const to = f.destination.id, corridor = f.kind === "domestic" ? `${f.origin.id}>${to}` : null;
  return (
    <Panel title={f.name} classes="SCENARIO" stale={stale} source="EIA, public tariffs and freight studies" date={month(net.period)} tools={<IconButton small icon="close" label={`Back to the ${f.destination.name}`} onClick={onClose} />}>
      <div className={t.trip}>
        <Part title="What the model does"><p>{f.why}</p>{hold && <p>{hold.text}</p>}</Part>
        <Volume flow={f} net={net}>
          <label>Limit {box("limit", f.limit.value, "kb/d", "Limit", 1, 10, 46)}</label>{back("limit", "kb/d", "limit")}
          <label>Minimum {box("minimum", f.minimum.value, "kb/d", "Minimum", 1, 10, 40)}</label>{back("minimum", "kb/d", "minimum")}
        </Volume>
        <Part title="Cost of a barrel on this way" value={`${withUnit(f.cost.value, "$/bbl")}${f.days === null ? "" : `, ${num(f.days, "", 0)} days`}`}>
          <p>{f.trip}</p>
          <div className={t.boxes}><label>Trip {box("cost", f.trip_cost, "$/bbl", "Cost of the trip", 2, 0.1, 40)}</label>{back("cost", "$/bbl", "cost")}{range(f.cost_low, f.cost_high) && <span data-tip="The sum of every line at the low end and at the high end">Range {range(f.cost_low, f.cost_high)}</span>}</div>
          <Lines flow={f} net={net} />
        </Part>
        {f.market && <Part title="Did the prices pay for it?"><p>{f.market.text}</p></Part>}
        {corridor && <div className={t.undo}><TextButton onClick={() => useApp.getState().open("flows", { params: { corridor } })}>History of {f.origin.name} to {f.destination.name}</TextButton></div>}
      </div>
    </Panel>
  );
}

/** What moved, what the model would move, and between which bounds. */
function Volume({ flow: f, net, children }: { flow: Flow; net: Network; children: ReactNode }) {
  const now = f.actual.value ?? 0, then = f.optimised.value ?? 0, limit = f.limit.value ?? 0, top = Math.max(limit, now, then, 1) * 1.02, at = (x: number) => `${((x / top) * 100).toFixed(1)}%`;
  return (
    <Part title="Volume" value="kb/d">
      <div className={s.scale} role="img" aria-label={`Moved ${num(f.actual.value, "kb/d")}, cheapest pattern ${num(then, "kb/d")}, limit ${num(limit, "kb/d")} kb/d`}>
        <i className={s.moved} style={{ width: at(now) }} /><i className={s.model} style={{ width: at(then) }} />
        {(f.minimum.value ?? 0) > 0 && <i className={s.least} style={{ left: at(f.minimum.value!) }} data-tip={`Minimum ${withUnit(f.minimum.value, "kb/d")}`} />}<i className={s.most} style={{ left: at(limit) }} data-tip={`Limit ${withUnit(limit, "kb/d")}`} />
      </div>
      <div className={s.marks}>
        <span><i className={s.moved} />Moved <Num of={f.actual} /></span><span><i className={s.model} />Cheapest pattern <Num of={f.optimised} lineage={() => patternCalculation(f, net)} /></span><span><i className={s.most} />Limit <Num of={f.limit} lineage={limitLineage(f, net.sources)} /></span><span>Average of 12 months <Num of={f.average_12m} tip={f.average_12m.note ?? undefined} /></span>
      </div>
      <p className={t.small}>{f.limit_text}{f.minimum_text && ` ${f.minimum_text}`}</p>
      <div className={t.boxes}>{children}</div>
    </Part>
  );
}

function Lines({ flow: f, net }: { flow: Flow; net: Network }) {
  return (
    <table className={s.list} aria-label={`Cost lines, ${f.name}`}>
      <thead><tr><th scope="col">Line</th><th scope="col">Range</th><th scope="col">$/bbl</th></tr></thead>
      <tbody>
        {f.lines.map((l) => (
          <tr key={l.id} data-line={l.id}>
            <th scope="row"><i className={t.dot} style={{ "--part": `var(${GROUPS.find((g) => g.parts.includes(l.part))?.colour ?? "--ink-3"})` } as CSSProperties} />{l.label} <ClassTag of={l.data_class as DataClass} /></th>
            <td><small>{range(l.low, l.high)}</small></td><td>{l.value === null ? <small data-tip={l.how}>n/a</small> : <Num value={l.value} unit="$/bbl" lineage={() => lineCalculation(l, net.sources, `${l.label}, ${f.name}`)} tip={l.how} />}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** One region: what one more barrel there would save, the next ways to bring it, and what the model has to keep. */
export function RegionDetail({ net, plan, change, stale, region: r, onPick }: Shared & { region: Region; onPick: (id: string) => void }) {
  const isPublic = useIsPublic(), { one_more: m } = r, rule = `imports>${r.id}`, arc = useArc({ plan, change }, rule), together = net.rules.find((x) => x.id === rule), added = plan.demand[r.id], flows = new Set(net.flows.map((f) => f.id)), starts = startsOf(r, net.flows);
  const setDemand = (v: number | null) => { const { [r.id]: _, ...rest } = plan.demand; change({ demand: v ? { ...rest, [r.id]: v } : rest }); };
  usePanelData(useMemo(() => ({
    name: `Ways to bring one more barrel, ${r.name}`, columns: [{ label: "Way" }, { label: "Cost on arrival", unit: "$/bbl" }, { label: "Cost of the trip", unit: "$/bbl" }, { label: "Room left", unit: "kb/d" }, { label: "In use" }],
    rows: () => r.options.map((o) => [optionText(o, net.flows), o.delivered, o.trip, o.room, o.in_use ? "yes" : "no"]),
  }), [r, net]), "table");
  return (
    <Panel title={`One more barrel ${inRegion(r.name)}`} unit="$/bbl" classes="SCENARIO" stale={stale} source="BARREL's network model, on figures from EIA" date={month(net.period)}>
      <div className={t.trip}>
        <div className={s.worth}>
          <div><Num lead of={m.value} lineage={() => oneMoreCalculation(r, net)} showUnit /><span>{(m.value.value ?? 0) < 0 ? "it would add cost" : "it would save"}</span></div>
          <p>{m.text}</p>
        </div>
        <dl className={s.beside}>
          <div><dt>Above the Gulf Coast, in the model</dt><dd>{r.id === "P3" ? "This is the Gulf Coast" : gapText(m.versus_gulf.value)}</dd></div>
          <div><dt>Published price gap to it</dt><dd>{m.market_gap ? <Num of={m.market_gap} change tip={m.market_gap.note ?? undefined} /> : <span data-tip={isPublic ? "This public edition has no spot prices." : r.id === "P3" ? "The gap is measured from here." : "No free public price exists for this region and product."}>n/a</span>}</dd></div>
          <div><dt>One barrel less would cost</dt><dd>{num(m.one_less.value, "$/bbl")}</dd></div>
        </dl>
        <Part title="Next ways to bring a barrel" value="cost on arrival, cheapest first">
          <table className={s.list} aria-label={`Ways to bring one more barrel, ${r.name}`}>
            <thead><tr><th scope="col">From</th><th scope="col">Room, kb/d</th><th scope="col">Trip</th><th scope="col">Arrives at</th></tr></thead>
            <tbody>{r.options.map((o) => <tr key={o.id}><th scope="row">{flows.has(o.id) ? <TextButton onClick={() => onPick(o.id)}>{optionText(o, net.flows)}</TextButton> : optionText(o, net.flows)}{o.in_use && <small>, in use</small>}</th><td>{num(o.room, "kb/d")}</td><td>{num(o.trip, "$/bbl")}</td><td>{num(o.delivered, "$/bbl")}</td></tr>)}</tbody>
          </table>
          {!r.options.length && <p>Every way into the region is full. Raise a limit to see the next one.</p>}
          {starts.length > 0 && <p className={t.small}>A barrel arrives at the cost of its trip plus what it is worth in the region where it starts: {starts.map(([name, value]) => `${num(value, "$/bbl")} ${inRegion(name)}`).join(", ")}.</p>}
        </Part>
        <Part title="What the model starts from" value="kb/d">
          <table className={s.list} aria-label={`Balance of the month, ${r.name}`}><tbody>
            {([["Demand", r.demand], ["Refinery output", r.output], ["Other supply", r.other_supply], ["Exports", r.exports], ["Stock change", r.stock_change]] as const).map(([name, q]) => <tr key={name}><th scope="row">{name}</th><td><Num of={q} /></td></tr>)}
            <tr><th scope="row">Imports, <small>and in the cheapest pattern</small></th><td>{num(r.imports_actual, "kb/d")} <small>to</small> {num(r.imports_optimised, "kb/d")}</td></tr>
            <tr><th scope="row">From other regions, net, <small>and in the cheapest pattern</small></th><td>{num(r.receipts_actual, "kb/d")} <small>to</small> {num(r.receipts_optimised, "kb/d")}</td></tr>
          </tbody></table>
          {r.changes.length > 0 && <p>Trips are not enough, so the model also has to change this: {inSentence(lastResort(r))}.</p>}
          {(r.unmet.value ?? 0) >= 0.05 && <p>{withUnit(r.unmet.value, "kb/d")} of demand is not met.</p>}
          <div className={t.boxes}>
            <label>Change in demand <NumberBox small label={`Change in demand, ${r.name}, kb/d, in the panel`} value={added ?? null} placeholder="0" changed={!!added} unit="kb/d" min={-Math.floor(r.demand.value ?? 0)} max={Math.floor(r.demand.value ?? 0)} step={10} width={42} onChange={setDemand} /></label>
            {together && <label data-tip={together.text}>All imports, at most <NumberBox small label={`Limit for all imports together, ${r.name}, kb/d`} value={arc.typed("limit") ?? (together.limit.value === null ? null : Number(together.limit.value.toFixed(1)))} changed={arc.has("limit")} unit="kb/d" min={0} max={100_000} step={10} width={46} onChange={(v) => arc.set("limit", v)} /></label>}
            {arc.has("limit") && <TextButton onClick={() => arc.set("limit", null)}>Remove your limit</TextButton>}
          </div>
        </Part>
        <Part title="Stocks" value={`${withUnit(r.stocks_end.value, "MMbbl")} at the end of the month`}><p>The model may go down to <Num of={r.stocks_minimum} showUnit />. {r.stocks_minimum.note}</p></Part>
        <Part title="How to read these values"><p>{net.shadow_note}</p></Part>
      </div>
    </Panel>
  );
}

/** The whole country, when the top bar names no region: the two patterns side by side. */
export function CountryDetail({ net, stale }: Pick<Shared, "net" | "stale">) {
  const { totals: x } = net, rows: [string, ReactNode, ReactNode][] = [
    ["Cost of the trips", money(x.actual.value), money(x.trips.value)], ["Cost of a barrel, $/bbl", num(x.actual_per_bbl.value, "$/bbl"), num(x.optimised_per_bbl.value, "$/bbl")], ["Barrels on the move, kb/d", num(x.actual_volume.value, "kb/d"), num(x.optimised_volume.value, "kb/d")],
    ["Changes of last resort", "", (x.last_resort.value ?? 0) < 0.05 ? "none" : money(x.last_resort.value)],
  ];
  return (
    <Panel title="The whole country" classes="SCENARIO" stale={stale} source="BARREL's network model, on figures from EIA" date={month(net.period)}>
      <div className={t.trip}>
        <Part title="The month and the cheapest pattern">
          <table className={s.list} aria-label="The month and the cheapest pattern"><thead><tr><th scope="col" /><th scope="col">{net.month}</th><th scope="col">Cheapest</th></tr></thead><tbody>{rows.map(([name, a, b]) => <tr key={name}><th scope="row">{name}</th><td>{a}</td><td>{b}</td></tr>)}</tbody></table>
        </Part>
        <Part title="How to read these values"><p>{net.shadow_note}</p></Part>
      </div>
    </Panel>
  );
}
