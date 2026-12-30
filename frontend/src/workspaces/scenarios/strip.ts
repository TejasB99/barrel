import { useMemo } from "react";
import { useScenarioHere } from "@/app/scenario";
import { useApp } from "@/app/store";
import type { BalanceQuery, StripScenario, StripTerm } from "@/app/strip";
import { shortSpan } from "@/ui/format";
import { balanceOf } from "./shared";

const NONE: StripTerm = { value: null, baseline: null }, open = () => useApp.getState().open("scenarios");

/** The balance strip in scenario mode: the balance over the days of the shock, against the scenario's own baseline. */
export default function useStrip({ product, region, at }: BalanceQuery): StripScenario | null {
  const here = useScenarioHere({ product, region, at });
  return useMemo(() => {
    if (!here) return null;
    const { name, gap, error, result, isCurrent } = here;
    if (gap) return { name, figures: null, note: gap };
    if (error) return { name, figures: null, note: { brief: "The scenario has no result.", reason: error.message, fix: { label: "Open scenarios", patch: { workspace: "scenarios", params: {} } } } };
    const balance = result && balanceOf(result, region, product);
    if (!balance) return { name, figures: null, open };
    const term = (id: string): StripTerm => { const f = balance.figure(id); return f ? { value: f.scenario, baseline: f.baseline } : NONE; };
    return {
      name, when: shortSpan(balance.period.start, balance.period.end), isOld: !isCurrent, open,
      figures: { opening: term("stocks_begin"), supply: term("total_supply"), disposition: term("total_disposition"), closing: term("stocks_end"), days: term("days_supply") },
    };
  }, [here, product, region]);
}
