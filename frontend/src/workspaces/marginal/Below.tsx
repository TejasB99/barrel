import { useMemo } from "react";
import { useIsPublic } from "@/app/meta";
import { useApp } from "@/app/store";
import { cx, DataTable, delta, month, num, Num, NumberBox, Panel, Segmented, TextButton, usePanelData, useSize, type Column } from "@/ui";
import type { Network } from "./data";
import { gapText } from "./facts";
import { lastResort, money, oneMoreCalculation, optionText, regionOf, whyText, type Region } from "./pattern";
import type { Lever, Plan } from "./plan";
import s from "./network.module.css";

export type View = "regions" | "limits" | "why" | "tests" | "prices";
const TITLES: Record<View, string> = { regions: "What one more barrel would save", limits: "Limits that bind", why: "Why the month cost more", tests: "If the assumptions change", prices: "Prices and costs to start from" };
const NAMES: Record<View, string> = { regions: "One more barrel", limits: "Limits", why: "Reasons", tests: "Tests", prices: "Prices" };

const NOTES: Partial<Record<View, string>> = {
  regions: "These values come from the model. They are not market prices, and nobody trades at them.",
  tests: "Each test moves one assumption and works the whole pattern out again. Where trips are not enough, the model needs a last resort, at an assumed cost.",
  prices: "A price at a foreign origin changes the pattern. A price in a US region does not, because each region keeps its supply: it shows whether a trip paid for itself.",
};

interface BelowProps {
  net: Network; plan: Plan; change: (patch: Partial<Plan>) => void; stale: boolean; region: string;
  /** The views to choose from. The first one is on at the start. */
  views: readonly View[]; view: View; onView: (view: View) => void;
  picked: string | undefined; onRegion: (id: string) => void; onPick: (id: string) => void; onPoint: (id: string | null) => void;
}

/** Trips alone supply every region. */
const isEnough = ({ regions }: Network) => regions.every((r) => !r.changes.length && (r.unmet.value ?? 0) < 0.05);

/** What follows from the cheapest pattern: the worth of a barrel in each region, what binds, why the month cost more, and how far the answer depends on the assumptions. */
export function Below(props: BelowProps) {
  const { net, stale, views, view, onView } = props, limits = net.binding.length;
  return (
    <Panel title={TITLES[view]} unit={view === "limits" ? "kb/d and $/bbl" : view === "why" || view === "tests" ? "$ million for the month" : "$/bbl"} classes="SCENARIO" stale={stale} note={net.product_name}
      source="BARREL's network model, on figures from EIA" date={month(net.period)}
      footer={NOTES[view] && <span>{NOTES[view]}{view === "regions" && isEnough(net) && " All demand is met, with stocks, exports and refinery output as they were."}</span>}
      tools={views.length > 1 && <Segmented small label="View" value={view} onChange={onView} options={views.map((v) => ({ value: v, label: v === "limits" ? `${NAMES[v]} (${limits})` : NAMES[v] }))} />}>
      {view === "regions" ? <Regions {...props} /> : view === "limits" ? <Limits {...props} /> : view === "why" ? <Reasons net={net} /> : view === "tests" ? <Tests net={net} /> : <Prices {...props} />}
    </Panel>
  );
}

function Regions({ net, plan, change, region, picked, onRegion }: BelowProps) {
  // The public edition has no price at any place, so no published gap can stand beside the model's.
  const isPublic = useIsPublic(), needs = net.regions.some((r) => (r.unmet.value ?? 0) >= 0.05), changed = net.regions.some((r) => r.changes.length), [measure, { width }] = useSize<HTMLDivElement>();
  // What the model has to do goes before the comparisons, where there is not room for both.
  const most = 106 + 78 + 74 + 76 + 150 + 66 + 86 + (changed ? 150 : 0) + (needs ? 62 : 0), hasGaps = width >= most, hasDemand = width >= most - (hasGaps ? 0 : 150);
  const columns = useMemo((): Column<Region>[] => [
    { id: "region", header: "Region", width: 106, value: (r) => r.name },
    { id: "saves", header: "One more barrel saves", unit: "$/bbl", hideUnit: true, data_class: "SCENARIO", width: 78, value: (r) => r.one_more.value.value, lineage: (r) => () => oneMoreCalculation(r, net), tip: (r) => r.one_more.text, about: "How far the cost of supplying the whole country falls with one more barrel in this region. A minus sign means that the barrel adds cost, because it has to move on." },
    ...(hasGaps ? [{ id: "gulf", header: "Above the Gulf Coast", unit: "$/bbl", hideUnit: true, data_class: "SCENARIO", width: 74, value: (r: Region) => r.one_more.versus_gulf.value, text: (r: Region) => (r.id === "P3" ? "" : gapText(r.one_more.versus_gulf.value)), about: "The value here less the value on the Gulf Coast" } satisfies Column<Region>,
    ...(isPublic ? [] : [{ id: "market", header: "Published price gap", unit: "$/bbl", hideUnit: true, data_class: "DERIVED", width: 76, value: (r: Region) => r.one_more.market_gap?.value, text: (r: Region) => (r.id === "P3" ? "" : r.one_more.market_gap ? delta(r.one_more.market_gap.value, "$/bbl") : "n/a"), tip: (r: Region) => r.one_more.market_gap?.note ?? (r.id === "P3" ? undefined : "No free public price exists for this region and product."), about: "The gap between public spot prices here and on the Gulf Coast, average of the month. A rough guide beside the model's figure." } satisfies Column<Region>])] : []),
    { id: "next", header: "Cheapest way to bring one more", width: 150, grow: 1, align: "left", value: (r) => (r.options[0] ? `${optionText(r.options[0], net.flows)} at ${num(r.options[0].delivered, "$/bbl")}` : "none within the limits"), tip: (r) => r.options[0] && `${num(r.options[0].room, "kb/d")} kb/d of room is left`, about: "The first way into the region that has room left, with its cost when it arrives, $/bbl" },
    ...(hasDemand ? [{ id: "demand", header: "Demand", width: 66, unit: "kb/d", data_class: "REPORTED", value: (r: Region) => r.demand.value, lineage: (r: Region) => r.demand.ref } satisfies Column<Region>] : []),
    { id: "added", header: "Your change", width: 86, unit: "kb/d", data_class: "SCENARIO", apart: true, value: (r) => plan.demand[r.id] ?? 0, about: "Demand to add or take away. The model then finds the cheapest pattern for the new demand.",
      cell: (r) => <NumberBox small label={`Change in demand, ${r.name}, kb/d`} value={plan.demand[r.id] ?? null} placeholder="0" changed={!!plan.demand[r.id]} min={-Math.floor(r.demand.value ?? 0)} max={Math.floor(r.demand.value ?? 0)} step={10} width={42} onChange={(v) => { const { [r.id]: _, ...rest } = plan.demand; change({ demand: v ? { ...rest, [r.id]: v } : rest }); }} /> },
    ...(changed ? [{ id: "resort", header: "Last resort", width: 150, grow: 1, align: "left" as const, value: (r: Region) => lastResort(r), tip: (r: Region) => lastResort(r) || undefined, about: "What the model has to change besides movements" } satisfies Column<Region>] : []),
    ...(needs ? [{ id: "unmet", header: "Not met", width: 62, unit: "kb/d", data_class: "SCENARIO", value: (r: Region) => r.unmet.value, tone: (r: Region) => ((r.unmet.value ?? 0) >= 0.05 ? "low" as const : undefined) } satisfies Column<Region>] : []),
  ], [net, plan.demand, change, changed, needs, hasGaps, hasDemand, isPublic]);
  return <div ref={measure} className={s.fits}>{width > 0 && <DataTable label={`What one more barrel would save, ${net.product_name}, ${month(net.period)}`} columns={columns} rows={net.regions} rowKey={(r) => r.id} wrapHead selected={picked ? null : regionOf(region)} onSelect={(r) => onRegion(r.id)} onHover={(r) => useApp.getState().hover(r?.id ?? null)} />}</div>;
}

type Limit = Network["binding"][number];
const KINDS: Record<Limit["kind"], string> = { limit: "at its limit", minimum: "at its minimum", together: "all imports together", both_ways: "kept both ways" };

function Limits({ net, picked, onRegion, onPick, onPoint }: BelowProps) {
  const flows = useMemo(() => new Set(net.flows.map((f) => f.id)), [net]);
  const columns = useMemo((): Column<Limit>[] => [
    { id: "name", header: "Movement or rule", width: 210, grow: 1, value: (b) => b.name },
    { id: "kind", header: "Is", width: 118, align: "left", value: (b) => KINDS[b.kind] },
    { id: "volume", header: "Volume", unit: "kb/d", width: 86, value: (b) => b.volume.value },
    { id: "worth", header: "Would save", unit: "$/bbl", width: 104, value: (b) => b.worth.value, about: "What the whole country would save with one barrel more room, or one barrel less of a minimum" },
    { id: "text", header: "Why", width: 130, grow: 1.6, align: "left", value: (b) => b.text, cell: (b) => <span className={s.why} data-tip-cut={b.text}>{whyText(b.text)}</span> },
  ], []);
  const open = (b: Limit) => { const into = /^imports>(P[1-5])$/.exec(b.id)?.[1]; if (flows.has(b.id)) onPick(b.id); else if (into) onRegion(into); };
  return <DataTable label="Limits that bind" columns={columns} rows={net.binding} rowKey={(b) => b.id} sortable selected={picked ?? null} onSelect={open} onHover={(b) => onPoint(b && flows.has(b.id) ? b.id : null)} rowTip={(b) => b.name} empty="No limit binds. The model moves every barrel the cheapest way." />;
}

function Reasons({ net }: { net: Network }) {
  const parts = net.reasons.filter((r) => r.part_of_gap), saving = net.totals.saving?.value ?? null;
  usePanelData(useMemo(() => ({ name: "Why the month cost more", columns: [{ label: "Reason" }, { label: "Amount", unit: "$ million" }, { label: "Part of the gap" }, { label: "Explanation" }], rows: () => net.reasons.map((r) => [r.title, r.amount?.value ?? null, r.part_of_gap ? "yes" : "no", r.text]) }), [net]), "table");
  return (
    <div className={s.reasons}>
      {saving !== null && parts.length > 0 && <p>The month's trips cost {money(saving)} more than the cheapest pattern. {parts.length > 1 ? "The first two amounts add up to that gap" : "The first amount is that gap"}. The other reasons have no share of it that BARREL could measure.</p>}
      <dl>
        {net.reasons.map((r) => <div key={r.id} className={cx(r.part_of_gap && s.counts)}><dt>{r.title}</dt><dd className={s.amount}>{r.amount && <Num of={r.amount} digits={1} />}</dd><dd>{r.text}</dd></div>)}
      </dl>
    </div>
  );
}

type Case = Network["sensitivity"][number];

function Tests({ net }: { net: Network }) {
  const now: Case = useMemo(() => ({ id: "now", label: "As it stands", cost: net.totals.optimised, change: { ...net.totals.optimised, value: null }, trips: net.totals.trips.value, last_resort: net.totals.last_resort.value, unmet: { ...net.totals.last_resort, value: null }, saving: net.totals.saving, one_more: net.regions.map((r) => ({ region: r.id, name: r.name, value: r.one_more.value.value })), text: net.headline }), [net]);
  const columns = useMemo((): Column<Case>[] => [
    { id: "label", header: "If", width: 226, grow: 1, value: (c) => c.label },
    { id: "change", header: "Change", unit: "$ million", hideUnit: true, group: "Cheapest pattern", width: 54, digits: 1, value: (c) => c.change.value, text: (c) => (c.id === "now" ? "" : delta(c.change.value, "", 1)), about: "Cost of the cheapest pattern, less its cost as it stands" },
    { id: "trips", header: "Trips", unit: "$ million", hideUnit: true, group: "Cheapest pattern", width: 48, digits: 1, value: (c) => c.trips },
    { id: "resort", header: "Last resort", unit: "$ million", hideUnit: true, group: "Cheapest pattern", width: 54, digits: 1, value: (c) => c.last_resort, text: (c) => (c.last_resort !== null && c.last_resort < 0.05 ? "" : num(c.last_resort, "", 1)), about: "What it costs to change stocks, exports or refinery output, or to leave demand unmet, where trips are not enough. These costs are assumptions." },
    ...net.regions.map((r, i): Column<Case> => ({ id: r.id, header: r.name, unit: "$/bbl", hideUnit: true, group: "One more barrel would save, $/bbl", width: 60, value: (c) => c.one_more[i]?.value })),
  ], [net]);
  return <DataTable label="If the assumptions change" columns={columns} rows={[now, ...net.sensitivity]} rowKey={(c) => c.id} wrapHead rowTip={(c) => c.text} weight={(c) => (c.id === "now" ? "total" : undefined)} />;
}

/** A price or a cost that the model starts from, in one list. */
interface Start { id: string; group: string; name: string; value: number | null; usual: number | null; gulf: number | null; text: string; isOwn: boolean; set: (value: number | null) => void }

function Prices({ net, plan, change }: BelowProps) {
  const rows = useMemo((): Start[] => {
    const without = <T extends object>(all: T, id: string) => Object.fromEntries(Object.entries(all).filter(([k]) => k !== id)) as T;
    return [
      ...net.prices.map((p): Start => ({ id: p.id, group: p.kind === "region" ? "Price in" : "Price from", name: p.name, value: plan.prices[p.id] ?? p.price.value, usual: p.usual, gulf: p.versus_gulf, text: p.price.note ?? p.basis, isOwn: plan.prices[p.id] !== undefined, set: (v) => change({ prices: v === null ? without(plan.prices, p.id) : { ...plan.prices, [p.id]: v } }) })),
      ...net.levers.map((l): Start => ({ id: l.id, group: "Last resort", name: l.label, value: plan.levers[l.id] ?? l.cost.value, usual: l.usual, gulf: null, text: l.reason, isOwn: plan.levers[l.id] !== undefined, set: (v) => change({ levers: v === null ? without(plan.levers, l.id) : { ...plan.levers, [l.id as Lever]: v } }) })),
    ];
  }, [net, plan.prices, plan.levers, change]);
  const isPublic = useIsPublic();
  const columns = useMemo((): Column<Start>[] => [
    { id: "name", header: "What", width: 236, value: (r) => r.name },
    { id: "value", header: "$/bbl", width: 88, apart: true, value: (r) => r.value, cell: (r) => <NumberBox small label={`${r.group} ${r.name}, $/bbl`} value={r.value === null ? null : Number(r.value.toFixed(2))} digits={2} changed={r.isOwn} min={r.group === "Last resort" ? 0 : 0.01} max={r.group === "Last resort" ? 10_000 : 1000} step={0.5} width={52} onChange={(v) => r.set(v !== null && r.usual !== null && Math.abs(v - r.usual) < 0.005 ? null : v)} /> },
    { id: "gulf", header: isPublic ? "vs US average" : "vs Gulf Coast", unit: "$/bbl", hideUnit: true, width: 84, value: (r) => r.gulf, text: (r) => (r.gulf === null || (r.id === "P3" && !isPublic) ? "" : gapText(r.gulf)), about: isPublic ? "Against EIA's average wholesale price in the month" : "Against the Gulf Coast price of the month" },
    { id: "text", header: "Where it comes from", width: 200, grow: 1, align: "left", apart: true, value: (r) => r.text, cell: (r) => <span className={s.why}>{r.isOwn && <TextButton onClick={() => r.set(null)}>Back to {num(r.usual, "$/bbl")}</TextButton>} <span data-tip-cut={r.text}>{r.text}</span></span> },
  ], [isPublic]);
  return <DataTable label="Prices and costs to start from" columns={columns} rows={rows} rowKey={(r) => r.id} sectionOf={(r) => r.group} />;
}
