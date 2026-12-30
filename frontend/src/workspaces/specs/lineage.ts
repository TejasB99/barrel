import type { Calculation } from "@/app/store";
import { inSentence } from "@/ui";
import type { AreaRules } from "./data";
import { dated } from "./Documents";

type Step = AreaRules["today"][number];

/** What stands behind the limit of an area at one step of the chain: the rule that sets it, and the documents of that rule. */
export function limitLineage(area: AreaRules, step: Step): Calculation {
  const { limits, rule } = step, one = (label: string, value: number | null | undefined) => ({ label, value: value ?? null, unit: "psi" });
  return {
    title: `Vapor pressure limit for ${inSentence(step.name)} in ${area.label}`, value: limits?.base.psi ?? null, unit: "psi", data_class: limits?.data_class ?? "UNAVAILABLE",
    basis: rule ? `${rule.name}${{ applies: " sets it", lifted: " is set aside, and this holds instead", kept: " sets it, and the state kept it under a waiver", unknown: " leaves it open" }[rule.action]}.` : "No rule on file sets a limit on this day.",
    inputs: limits ? [one("Without ethanol", limits.base.psi), one("With 9 to 10% ethanol", limits.e10.psi), one("With 10 to 15% ethanol", limits.e15.psi)] : [],
    note: step.reason, sources: area.sources.filter((s) => rule?.source_ids.includes(s.id)).map((s) => ({ ...s, date: s.date && dated(s.date) })),
  };
}

/** The demand of an area is an estimate: EIA counts gasoline by state, and people live in counties. */
export const demandLineage = (area: AreaRules): Calculation => ({
  title: `Gasoline demand in ${area.label}${area.demand.period ? `, ${area.demand.period}` : ""}`, value: area.demand.value, unit: area.demand.unit, data_class: area.demand.data_class, basis: area.demand.note ?? undefined, formula: "Demand of the state × people in these counties ÷ people in the state",
  inputs: [{ label: "Share of US gasoline demand", value: area.share.value, unit: "%" }],
});
