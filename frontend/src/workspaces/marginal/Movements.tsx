import { useMemo } from "react";
import { useParam } from "@/app/params";
import { DataTable, month, num, Num, Panel, Segmented, shortDay, TextButton, useSize, type Column } from "@/ui";
import { Axis, Shift } from "./Bars";
import type { Flow, Network } from "./data";
import { costCalculation, fromText, holdText, isUsed, leadCalculation, leadOf, limitLineage, ordered, patternCalculation, shiftCalculation, shiftOf, shiftScale } from "./pattern";
import s from "./supply.module.css";

interface MovementsProps { net: Network; region: string; stale: boolean; picked: string | undefined; onPick: (id: string) => void; onPoint: (id: string | null) => void; onMethod: () => void }

/** What moved and what the cheapest pattern would move, by the region that the barrels enter. */
export function Movements({ net, region, stale, picked, onPick, onPoint, onMethod }: MovementsProps) {
  const [routes, setRoutes] = useParam<"used" | "all">("routes", "used"), [measure, { width }] = useSize<HTMLDivElement>(), used = useMemo(() => net.flows.filter(isUsed), [net]);
  const rows = useMemo(() => ordered(routes === "all" ? net.flows : used, region), [net, routes, used, region]), scale = useMemo(() => shiftScale(net.flows), [net]), lead = leadOf(net);

  const columns = useMemo((): Column<Flow>[] => [
    { id: "from", header: "Into, and from", width: width < 600 ? 196 : 238, grow: 0.7, value: (f) => fromText(f) },
    { id: "actual", header: "Moved", data_class: "REPORTED", width: 54, unit: "kb/d", hideUnit: true, value: (f) => f.actual.value, lineage: (f) => f.actual.ref, about: `What EIA reported for ${net.month}` },
    { id: "optimised", header: "Cheapest", data_class: "SCENARIO", width: 62, unit: "kb/d", hideUnit: true, value: (f) => f.optimised.value, lineage: (f) => () => patternCalculation(f, net), about: "What moves in the cheapest pattern that the model finds" },
    { id: "change", header: "Change", data_class: "SCENARIO", width: 56, unit: "kb/d", hideUnit: true, change: true, value: (f) => f.change.value, rank: shiftOf, lineage: (f) => () => shiftCalculation(f, net), about: "Cheapest pattern less what moved" },
    ...(scale && width >= 600 ? [{ id: "shift", header: "Change on a scale", picture: true, head: <Axis scale={scale} only={width < 860 ? 0 : undefined} />, width: 78, grow: 1, unit: "kb/d", align: "left" as const, value: (f: Flow) => f.change.value, rank: shiftOf, cell: (f: Flow) => <Shift value={f.change.value ?? 0} scale={scale} /> } satisfies Column<Flow>] : []),
    { id: "cost", header: "Trip", data_class: "SCENARIO", width: width < 600 ? 50 : 68, unit: "$/bbl", hideUnit: width < 600, value: (f) => f.cost.value, lineage: (f) => () => costCalculation(f, net.sources), about: "Cost of one barrel on this way. For an import it includes fuel credits and the price at the origin, against the Gulf Coast." },
    ...(width >= 660 ? [{ id: "limit", header: "Limit", data_class: "DERIVED", width: 50, unit: "kb/d", hideUnit: true, value: (f: Flow) => f.limit.value, lineage: (f: Flow) => limitLineage(f, net.sources), tip: (f: Flow) => f.limit_text, about: "The most that the model may move this way" } satisfies Column<Flow>] : []),
    { id: "holds", header: "Binds", data_class: "SCENARIO", unit: "$/bbl", width: 94, align: "left", value: (f) => holdText(f), rank: (f) => f.worth?.value ?? null, tip: (f) => net.binding.find((b) => b.id === f.id)?.text, about: "The limit or the minimum that stops the model here, and what one barrel more room would save, $/bbl" },
  ], [net, scale, width]);

  const held = net.held.filter((h) => (h.volume.value ?? 0) >= 0.05), passed = net.checks.filter((c) => c.passed).length, run = net.checks.filter((c) => c.passed !== null).length;
  return (
    <Panel title="Actual movements and the cheapest pattern" unit="kb/d" classes={["REPORTED", "SCENARIO"]} stale={stale} note={`${net.product_name}, ${month(net.period)}`} source={`EIA for movements, public tariffs and freight studies for costs. Costs collected on ${shortDay(net.costs_as_of)}`} date={month(net.period)}
      tools={used.length < net.flows.length && <Segmented small label="Routes shown" value={routes} onChange={setRoutes} options={[{ value: "used", label: `In use (${used.length})`, tip: "Routes that carried barrels, or would in the cheapest pattern" }, { value: "all", label: `All (${net.flows.length})`, tip: "Every route in the model, with those that stay empty" }]} />}
      footer={<div className={s.notes}>
        {held.length > 0 && <span>Left as {held.length === 1 ? "it was" : "they were"}, because BARREL has no cost for {held.length === 1 ? "it" : "them"}: {held.map((h) => `${h.name}, ${num(h.volume.value, "kb/d")} kb/d`).join("; ")}.</span>}
        {net.notes.map((n) => <span key={n}>{n}</span>)}
        <span>{net.verified ? "BARREL worked the answer out again without the solver:" : "The answer failed a check, so do not rely on it:"} <TextButton onClick={onMethod}>{passed} of {run} checks passed</TextButton></span>
      </div>}>
      <div className={s.answer}>
        <div className={s.lead}><Num lead value={lead.value} unit="$ million" text={lead.text} lineage={() => leadCalculation(net)} /><span>{lead.words}</span></div>
        <p className={s.said}>{net.headline} <span>{net.statement}</span></p>
      </div>
      <div ref={measure} className={s.table}>
        {width > 0 && <DataTable label={`Actual movements and the cheapest pattern, ${net.product_name}, ${month(net.period)}`} columns={columns} rows={rows} rowKey={(f) => f.id} sortable follow selected={picked ?? null} onSelect={(f) => onPick(f.id)} onHover={(f) => onPoint(f?.id ?? null)}
          sectionOf={(f) => f.destination.name} weight={(f) => (isUsed(f) ? undefined : "quiet")} rowTip={(f) => f.name} />}
      </div>
    </Panel>
  );
}
