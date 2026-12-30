import { useMemo } from "react";
import { of, useScenarioHere } from "@/app/scenario";
import { useApp } from "@/app/store";
import { Button, DataTable, Empty, ErrorNote, Panel, PanelGrid, Skeleton, day, shortSpan, span, type Column } from "@/ui";
import { Paths } from "./Charts";
import { usePlace } from "./data";
import { balanceOf, baselineOf, driverOf, isNothing, SOURCE, type BalanceRow } from "./shared";
import { title } from "./words";

/** Baseline against scenario for the region on the map: the path of its stocks, and the balance while the shock lasts. */
export function OnMap() {
  const place = usePlace(), at = useApp((a) => a.at), set = useApp((a) => a.set), here = useScenarioHere({ ...place, at }), { region, product } = place, result = here?.result;
  const balance = useMemo(() => (result ? balanceOf(result, region, product) : null), [result, region, product]);
  const columns = useMemo((): Column<BalanceRow>[] => {
    if (!result || !balance) return [];
    const { start, end } = balance.period, days = span(start, end), unit = (r: BalanceRow) => r.unit, driver = (r: BalanceRow) => driverOf(result, region, product, r.id);
    const open = { onOpen: (r: BalanceRow) => useApp.getState().open("scenarios", { params: { tab: "assumptions", pick: driver(r)! } }), canOpen: (r: BalanceRow) => !!driver(r), tip: (r: BalanceRow) => { const a = result.assumptions.find((x) => x.id === driver(r)); return a && `Set by this assumption: ${a.label}. Click to change it.`; } };
    return [
      { id: "line", header: "Line", width: 176, value: (r) => r.label }, { id: "unit", header: "Unit", width: 56, align: "left", value: (r) => r.unit },
      { id: "baseline", header: "Baseline", about: `BARREL's projection without the shock, ${days}`, width: 64, unit, value: (r) => r.baseline[0], lineage: (r) => baselineOf(result, { region, product }, r.id) },
      { id: "scenario", header: "Scenario", about: `With the shock and the responses, ${days}`, width: 64, unit, value: (r) => r.scenario[0], ...open },
      { id: "change", header: "Change", about: `Scenario minus baseline, ${days}`, width: 60, unit, change: true, value: (r) => r.change[0], ...open },
    ];
  }, [result, balance, region, product]);
  if (!here) return <Empty title="No scenario is on" action={<Button onClick={() => set({ mode: "scenario", at: null })}>Show a scenario</Button>}>The map, the workbook and the balance strip can all show what an outage or a delay does. You choose which one under Scenarios.</Empty>;
  if (here.gap) return <Empty title={here.gap.brief.replace(/\.$/, "")} action={<Button onClick={() => set(here.gap!.fix.patch)}>{here.gap.fix.label}</Button>}>{here.gap.reason}</Empty>;
  if (here.error) return <ErrorNote error={here.error} title="The scenario has no result" onRetry={here.retry} />;
  if (!result || !balance) return <Skeleton rows={7} />;
  const stale = !here.isCurrent, rows = balance.rows.filter((r) => [r.baseline[0], r.scenario[0]].some((v) => typeof v === "number" && !isNothing(v, r.unit))), name = title(place);
  return (
    <PanelGrid columns="minmax(0, 1.2fr) minmax(0, 1fr)">
      <Paths {...{ result, place, stale }} flat />
      <Panel title={here.name} classes={["FORECAST", "SCENARIO"]} note={`${name}, ${shortSpan(balance.period.start, balance.period.end)}`} stale={stale} source={SOURCE} date={`Stocks to ${day(result.baseline.origin)}`} tools={<Button small quiet onClick={() => useApp.getState().open("scenarios")}>Open the scenario</Button>}>
        <DataTable label={`Baseline and scenario, ${name}`} columns={columns} rows={rows} rowKey={(r) => r.id} weight={(r) => (r.side === "position" || r.id.startsWith("total") ? "total" : undefined)} empty={of(result.cells, region, product)?.changed ? undefined : "The scenario does not touch this region."} />
      </Panel>
    </PanelGrid>
  );
}
