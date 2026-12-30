import { useMemo } from "react";
import { useScenarioHere, type ScenarioResult } from "@/app/scenario";
import { useApp } from "@/app/store";
import { shortSpan, span, withUnit } from "@/ui/format";
import type { ExtraColumn, ExtraGroup, UseExtraColumns } from "@/workspaces/balance/extensions";
import { balanceOf, baselineOf, driverOf } from "./shared";

const NONE: ExtraGroup[] = [];
/** Lines of the workbook that a scenario does not have, and why. */
const ABSENT: Record<string, string> = {
  receipts: "The scenario works with net receipts and does not split them.", shipments: "The scenario works with net receipts and does not split them.", days_cover: "The scenario gives days of supply only.",
};
/** The weekly report counts barrels that leave for other regions as outflow. The scenario nets them off receipts, as the monthly report does, so these lines would not compare. */
const DRAWN_OTHERWISE = new Set(["total_supply", "total_disposition", "implied_outflow", "commercial_imports"]);

/** The scenario beside the published balance: baseline, scenario and change while the shock lasts. A click on a changed line opens the assumption behind it. */
const useScenarioColumns: UseExtraColumns = ({ product, region, freq, at, beside }) => {
  const here = useScenarioHere({ product, region, at }), result = here?.isCurrent ? here.result : null;
  return useMemo(() => (result ? scenarioColumns(result, { product, region, freq, beside }) : NONE), [result, product, region, freq, beside]);
};
export default useScenarioColumns;

export function scenarioColumns(result: ScenarioResult, { product, region, freq, beside }: { product: string; region: string; freq: string; beside?: string }): ExtraGroup[] {
  const balance = balanceOf(result, region, product);
  if (!balance) return NONE;
  const { start, end } = balance.period, days = span(start, end);
  const covers = (line: string) => !!balance.figure(line) && !(freq === "W" && DRAWN_OTHERWISE.has(line)), figure = (line: string) => (covers(line) ? balance.figure(line) : null);
  const balancing = withUnit(balance.figure("balancing")?.scenario, "kb/d"), unmet = balance.figure("unmet_demand")?.scenario ?? 0;
  const absent = (line: string) => (balance.figure(line) ? "The weekly report draws this line in another way. Choose monthly to compare it with the scenario."
    : line === "residual" ? `The scenario closes exactly: its total supply includes a balancing term of ${balancing}.` : ABSENT[line] ?? "The scenario has no such line.");
  /** What a total holds that the workbook has no line for. */
  const inside = (line: string) => (line === "total_supply" ? ` The total includes a balancing term of ${balancing}, which makes the projected flows match the baseline stocks.`
    : line === "total_disposition" && unmet ? ` Another ${withUnit(unmet, "kb/d")} of demand is not met.` : "");
  const driver = (line: string) => { const id = covers(line) && driverOf(result, region, product, line); return id ? result.assumptions.find((a) => a.id === id) : undefined; };
  const edit = {
    covers, data_class: "SCENARIO" as const,
    open: (line: string) => { const a = driver(line); return a ? () => useApp.getState().open("scenarios", { product, region, params: { tab: "assumptions", pick: a.id } }) : null; },
    tip: (line: string) => { const a = driver(line); return covers(line) ? `${a ? `Set by this assumption: ${a.label}. Click to change it.` : "The scenario does not change this line."}${inside(line)}` : absent(line); },
  };
  const columns: ExtraColumn[] = [
    { id: "scenario", header: "Scenario", about: `${result.scenario.name}, ${days}`, value: (line) => figure(line)?.scenario ?? null, ...edit },
    { id: "scenario-change", header: "Change", about: `Scenario minus its baseline, ${days}`, change: true, value: (line) => figure(line)?.change ?? null, ...edit },
  ];
  if (beside) return [{ group: `${beside}, scenario`, columns }];
  const baseline: ExtraColumn = {
    id: "scenario-baseline", header: "Baseline", about: `BARREL's projection without the shock, ${days}`, data_class: "FORECAST", covers, value: (line) => figure(line)?.baseline ?? null, tip: (line) => (covers(line) ? undefined : absent(line)),
    lineage: (line) => (covers(line) ? baselineOf(result, { region, product }, line) : null),
  };
  return [{ group: `Scenario, ${shortSpan(start, end)}`, columns: [baseline, ...columns] }];
}
