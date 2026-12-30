import { useMemo, type ReactNode } from "react";
import type { Schema } from "@/api/client";
import { useParam } from "@/app/params";
import { of, PRODUCTS, REGIONS, type ScenarioResult } from "@/app/scenario";
import { useApp } from "@/app/store";
import { Tornado } from "@/charts";
import { DataTable, Empty, Panel, PanelGrid, Segmented, Skeleton, atStart, day, delta, shortDay, shortSpan, span, withUnit, type Column } from "@/ui";
import { baselineOf, driverOf, isNothing, isTouched, showAssumption, SOURCE, type BalanceRow, type Cell, type Part } from "./shared";
import { FUEL, PLACE, title } from "./words";

const madeOn = (result: ScenarioResult) => `Stocks to ${day(result.baseline.origin)}`;

/** The balance while the shock lasts, over the whole scenario and month by month. A click on a changed figure opens the assumption behind it. */
export function BalanceTab({ result, place, stale }: Part) {
  const { region, product } = place, name = title(place), table = of(result.balances, region, product);
  const rows = useMemo(() => (table?.rows ?? []).filter((r) => [...r.baseline, ...r.scenario].some((v) => v !== null && !isNothing(v, r.unit))), [table]);
  const columns = useMemo((): Column<BalanceRow>[] => {
    const driver = (r: BalanceRow) => driverOf(result, region, product, r.id), label = (id: string) => result.assumptions.find((a) => a.id === id)?.label ?? id;
    return [
      { id: "line", header: "Line", width: 214, value: (r) => r.label },
      { id: "unit", header: "Unit", width: 50, align: "left", value: (r) => r.unit },
      ...result.periods.flatMap((p, i): Column<BalanceRow>[] => {
        if (result.window && p.end < result.window.start) return [];          // nothing changes in the months before the shock
        const days = span(p.start, p.end), group = i > 1 || !result.window ? p.label : `${i ? "Shock to end" : "Shock"}, ${shortSpan(p.start, p.end)}`, about = `${days}, ${p.days} days`, unit = (r: BalanceRow) => r.unit;
        const open = { onOpen: (r: BalanceRow) => showAssumption(driver(r)!), canOpen: (r: BalanceRow) => !!r.change[i] && !!driver(r), tip: (r: BalanceRow) => { const id = driver(r); return r.change[i] && id ? `Set by this assumption: ${label(id)}. Click to change it.` : undefined; } };
        return [
          { id: `${p.id}.baseline`, group, header: "Baseline", data_class: "FORECAST", about: `Without the shock, ${about}`, width: 62, unit, value: (r) => r.baseline[i], lineage: (r) => baselineOf(result, { region, product }, r.id, i) },
          { id: `${p.id}.scenario`, group, header: "Scenario", data_class: "SCENARIO", about: `With the shock and the responses, ${about}`, width: 62, unit, value: (r) => r.scenario[i], ...open },
          { id: `${p.id}.change`, group, header: "Change", data_class: "SCENARIO", about: `Scenario minus baseline, ${about}`, width: 60, unit, change: true, value: (r) => r.change[i], ...open },
        ];
      }),
    ];
  }, [result, region, product]);
  return (
    <Panel title="Balance" classes={["FORECAST", "SCENARIO"]} note={name} stale={stale} source={SOURCE} date={madeOn(result)} hideFooter>
      <DataTable label={`Balance, ${name}`} columns={columns} rows={rows} rowKey={(r) => r.id} rowTip={(r) => r.note ?? undefined} weight={(r) => (r.side === "position" || r.id.startsWith("total") ? "total" : undefined)} />
    </Panel>
  );
}

/** The largest gap in every region and product. A click shows it above. */
export function MatrixTab({ result, place, stale }: Part) {
  const columns = useMemo((): Column<{ id: string }>[] => {
    const at = (r: { id: string }, product: string): Cell | undefined => { const c = of(result.cells, r.id, product); return isTouched(c) ? c : undefined; }, end = shortDay(result.dates.at(-1)!);
    return [
      { id: "region", header: "Region", width: 118, value: (r) => PLACE[r.id] },
      ...PRODUCTS.flatMap((p): Column<{ id: string }>[] => {
        const group = atStart(FUEL[p]!), onOpen = (r: { id: string }) => useApp.getState().set({ region: r.id, product: p });
        const tip = (r: { id: string }) => { const c = at(r, p); return c ? `${withUnit(c.gap_level, "MMbbl")} on ${day(c.gap_date)}, against ${withUnit(c.gap_baseline, "MMbbl")} in the baseline` : "Not touched by this scenario"; };
        const cover = (r: { id: string }) => { const c = at(r, p); return !c ? 0 : c.cover === null || c.cover_baseline === null ? null : c.cover - c.cover_baseline; };
        return [
          { id: `${p}.gap`, group, header: "Gap", about: "The largest distance from the baseline on one day", unit: "MMbbl", width: 60, grow: 1, change: true, value: (r) => at(r, p)?.gap ?? 0, text: (r) => (at(r, p) ? delta(at(r, p)!.gap, "MMbbl") : "0"), onOpen, tip },
          { id: `${p}.cover`, group, header: "Days of supply", about: "Change in days of supply on the day of the largest gap", unit: "days", hideUnit: true, width: 58, grow: 1, change: true, value: cover, text: (r) => (at(r, p) ? delta(cover(r), "days") : "0"), onOpen, tip },
          { id: `${p}.back`, group, header: "Back at baseline", about: "The first day when stocks are back at the baseline and stay there", width: 86, grow: 1, align: "right", value: (r) => at(r, p)?.recovery_date ?? "", text: (r) => { const c = at(r, p); return !c ? "" : c.recovery_date ? shortDay(c.recovery_date) : `after ${end}`; }, onOpen, tip },
        ];
      }),
    ];
  }, [result]);
  const rows = useMemo(() => REGIONS.map((id) => ({ id })), []);
  return (
    <Panel title="Regions and products" classes="SCENARIO" note="Largest gap to the baseline. A click shows it above." stale={stale} source={SOURCE} date={madeOn(result)} hideFooter>
      <DataTable label="Largest gap by region and product" columns={columns} rows={rows} rowKey={(r) => r.id} wrapHead selectedCell={{ row: place.region, column: `${place.product}.gap` }} weight={(r) => (r.id === "US" ? "total" : undefined)} />
    </Panel>
  );
}

type Effect = Schema<"ScenarioEffect"> & { shock: string };
interface Lost { id: string; shock: string; name: string; share: number | null; rate: number | null; volume: number; kind: "crude" | "fuel" | "other" }
interface Less { id: string; name: string; about?: string; baseline: number; share: number | null; rate: number; volume: number }

/** Which barrels go, who gets less, and what would make up for them. */
export function BarrelsTab(props: Part) {
  const { result, place } = props, [view, setView] = useParam<"yield" | "flow">("lost", "yield"), hasYield = result.production.length > 0, name = title(place);
  const reading = of(result.readings, place.region, place.product), fixes = reading?.fixes;
  return (
    <PanelGrid columns="repeat(3, minmax(0, 1fr))">
      {hasYield && view === "yield" ? <LostOutput {...props} tools={<Switch value={view} onChange={setView} />} /> : <Changed {...props} tools={hasYield ? <Switch value={view} onChange={setView} /> : undefined} />}
      <Short {...props} />
      <Panel title="What would close the gap" unit="kb/d" classes="SCENARIO" stale={props.stale} footer={fixes ? <span data-tip={fixes.note}>{withUnit(fixes.volume, "MMbbl")} in {fixes.days} days. Each line does it alone.</span> : undefined}>
        {fixes ? <DataTable label={`What would close the gap, ${name}`} columns={FIXES} rows={fixes.options} rowKey={(o) => `${o.type}.${o.partner ?? ""}`} wrapHead /> : <Empty title="Nothing to close">The shocks take no {name} away.</Empty>}
      </Panel>
    </PanelGrid>
  );
}
const Switch = ({ value, onChange }: { value: "yield" | "flow"; onChange: (v: "yield" | "flow") => void }) => <Segmented small label="Show the loss" value={value} onChange={onChange} options={[{ value: "yield", label: "By product" }, { value: "flow", label: "By flow" }]} />;

/** A source of extra supply in few words. The panel names the region that needs it. */
export const optionText = ({ type, partner, label }: Schema<"ScenarioOption">): string => type === "imports" ? "More imports" : type === "exports" ? "Fewer exports" : type === "runs" ? `Higher ${partner ? `${PLACE[partner]} ` : "refinery "}runs` : label.replace("Less shipped to", "Less to");

const FIXES: Column<Schema<"ScenarioOption">>[] = [
  { id: "name", header: "Source", width: 128, value: optionText, tip: (o) => o.label },
  { id: "needed", header: "Needed", about: "Extra barrels a day that would close the gap in time", unit: "kb/d", hideUnit: true, width: 54, value: (o) => o.needed },
  { id: "room", header: "Room", about: "From the baseline to the most helpful month of the last five years, at this time of year", unit: "kb/d", hideUnit: true, width: 50, value: (o) => o.room, tip: (o) => `Baseline ${withUnit(o.baseline, "kb/d")}, most helpful month ${withUnit(o.best, "kb/d")}` },
  { id: "enough", header: "Enough alone", width: 58, align: "right", value: (o) => (o.enough ? "Yes" : "No") },
];

/** Crude that is not refined, and what it would have made. The lines add up to the crude. */
function LostOutput({ result, stale, tools }: Part & { tools: ReactNode }) {
  const { production } = result, rows = useMemo(() => production.flatMap((p): Lost[] => [
    { id: `${p.shock}.crude`, shock: p.label, name: "Crude not refined", share: p.period ? 100 : null, rate: p.crude_rate, volume: p.crude, kind: "crude" },
    ...p.rows.map((r): Lost => ({ id: `${p.shock}.${r.product}`, shock: p.label, name: r.name, share: r.yield_pct, rate: r.rate, volume: r.volume, kind: r.modelled ? "fuel" : "other" })),
  ]), [production]), hasShares = rows.some((r) => r.share !== null);
  const columns = useMemo((): Column<Lost>[] => [
    { id: "name", header: "Product", width: 128, value: (r) => r.name },
    ...(hasShares ? [{ id: "share", header: "Yield", about: "Barrels from 100 barrels of crude", unit: "%", width: 52, value: (r: Lost) => r.share, tip: (r: Lost) => (r.share === null ? "The process model gives barrels and no yield." : undefined) }] : []),
    { id: "rate", header: "Lost", about: "Average while the shock lasts", unit: "kb/d", width: 54, value: (r) => r.rate },
    { id: "volume", header: "In all", unit: "MMbbl", width: 56, value: (r) => r.volume },
  ], [hasShares]), period = production.find((p) => p.period)?.period;
  return (
    <Panel title="Lost output" classes="SCENARIO" tools={tools} stale={stale} footer={<span data-tip={production.map((p) => p.note).join(" ")}>{period ? `EIA's average yields, ${period}` : "From BARREL's refinery process model"}</span>}>
      <DataTable label="Lost output by product" columns={columns} rows={rows} rowKey={(r) => r.id} wrapHead sectionOf={production.length > 1 ? (r) => r.shock : undefined} weight={(r) => (r.kind === "crude" ? "total" : r.kind === "other" ? "quiet" : undefined)} />
    </Panel>
  );
}

/** Every flow that the shocks change before the market responds. */
function Changed({ result, stale, tools }: Part & { tools: ReactNode }) {
  const rows = useMemo(() => result.shocks.filter((x) => x.enabled).flatMap((x) => x.effects.map((e): Effect => ({ ...e, shock: x.label }))), [result]), isMany = new Set(rows.map((r) => r.shock)).size > 1;
  const columns = useMemo((): Column<Effect>[] => [
    { id: "name", header: "Flow", width: 196, value: (r) => atStart(r.label) },
    { id: "peak", header: "Peak", about: "At full size", unit: "kb/d", width: 54, change: true, value: (r) => r.peak },
    { id: "volume", header: "In all", unit: "MMbbl", width: 56, change: true, value: (r) => r.volume },
  ], []);
  return (
    <Panel title="Changed flows" classes="SCENARIO" tools={tools} stale={stale} footer="Before the market responds">
      <DataTable label="Flows that the shocks change" columns={columns} rows={rows} rowKey={(r) => `${r.shock}.${r.label}`} wrapHead sectionOf={isMany ? (r) => r.shock : undefined} empty="No shock yet." />
    </Panel>
  );
}

/** Who gets fewer barrels of the product on screen: by the share of each buyer in lost output if the scenario shares it, or by the movements that change. */
function Short({ result, place, stale }: Part) {
  const { product } = place, fuel = FUEL[product]!, loss = result.downstream.find((d) => d.product === product), lost = result.scenario.share_loss ? loss : undefined;
  const rows = useMemo((): Less[] => (lost ? lost.rows.map((r) => ({ id: `${r.kind}.${r.region ?? ""}`, name: r.kind === "exports" ? "Buyers abroad" : r.kind === "own" ? `${PLACE[r.region!]} itself` : PLACE[r.region!]!, about: `${r.label}: ${withUnit(r.baseline, "kb/d")} in the baseline`, baseline: r.baseline, share: r.share_pct, rate: -r.rate, volume: -r.volume }))
    : result.corridors.filter((c) => c.product === product).map((c) => ({ id: `${c.origin}.${c.destination}`, name: `${PLACE[c.origin]} to ${PLACE[c.destination]}`, baseline: c.baseline, share: null, rate: c.change, volume: c.volume }))), [lost, result, product]);
  const columns = useMemo((): Column<Less>[] => [
    { id: "name", header: lost ? "Buyer" : "Movement", width: 128, value: (r) => r.name },
    lost ? { id: "share", header: "Share", about: "Part of the loss that this buyer takes", unit: "%", width: 48, value: (r) => r.share } : { id: "baseline", header: "Baseline", unit: "kb/d", width: 58, value: (r) => r.baseline },
    { id: "rate", header: "Change", unit: "kb/d", width: 54, change: true, value: (r) => r.rate },
    { id: "volume", header: "In all", unit: "MMbbl", width: 56, change: true, value: (r) => r.volume },
  ], [lost]);
  return (
    <Panel title={lost ? "Who gets less" : "Movements that change"} classes="SCENARIO" note={atStart(fuel)} stale={stale} footer={lost ? <span data-tip={lost.note}>Some days after the loss, before any response</span> : loss ? <span data-tip="Share the loss with buyers, under Settings, to pass it on to them.">The region's own tanks take the lost output first</span> : "Average while the shock lasts"}>
      <DataTable label={lost ? `Who gets less ${fuel}` : `Movements of ${fuel} that change`} columns={columns} rows={rows} rowKey={(r) => r.id} rowTip={(r) => r.about} wrapHead empty={`No movement of ${fuel} between regions changes.`} />
    </Panel>
  );
}

/** Which assumption moves the largest gap most. */
export function SensitivityTab({ result: quick, place, stale: isOld, state: { full, isPartial } }: Part) {
  const result = isPartial && full ? full : quick, stale = isOld || isPartial, sens = of(result.readings, place.region, place.product)?.sensitivity, [pick] = useParam("pick", ""), name = title(place);
  const more = sens?.left_out ? ` Another ${sens.left_out} ${sens.left_out === 1 ? "assumption matters" : "assumptions matter"} less.` : "";
  return (
    <Panel title="What matters most" unit="MMbbl" classes="SCENARIO" note={`Largest gap, ${name}`} stale={stale} source={SOURCE} date={madeOn(result)} footer={`Each bar moves one assumption to its low or high value and leaves the others alone. Click a bar to change it.${more}`}>
      {sens?.rows.length ? <Tornado label={`What moves the largest gap most, ${name}`} rows={sens.rows} base={sens.base} unit={sens.unit} selected={pick || null} onPick={showAssumption} /> : stale ? <Skeleton rows={8} /> : <Empty title="Nothing moves it">This scenario does not touch {name}.</Empty>}
    </Panel>
  );
}
