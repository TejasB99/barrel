import { Checkbox, NumberBox, Segmented, TextButton } from "@/ui";
import type { Network } from "./data";
import { changesOf, START, type CostCase, type Plan } from "./plan";
import s from "./supply.module.css";

const CASES: { value: CostCase; label: string; tip: string }[] = [
  { value: "low", label: "Low", tip: "Every cost at the low end of its range" }, { value: "mid", label: "Typical", tip: "The usual cost of each trip" }, { value: "high", label: "High", tip: "Every cost at the high end of its range" },
];

/** What the model may assume for the whole country. Limits and costs of one movement are in its own panel, and demand is in the table of regions. */
export function Rules({ plan, change, net }: { plan: Plan; change: (patch: Partial<Plan>) => void; net: Network | undefined }) {
  const credits = net?.fuel_credits, made = changesOf(plan), usual = credits?.usual ?? (plan.credits === undefined ? credits?.value : undefined);
  return (
    <div className={s.question} role="group" aria-label="Rules of the model">
      <span className={s.ask}>Costs <Segmented label="Costs" value={plan.costs} onChange={(costs) => change({ costs })} options={CASES} /></span>
      <span className={s.ask}>Fixed by contract
        <NumberBox label="Share of every movement that is fixed by contract, percent" value={plan.fixed ?? 0} changed={!!plan.fixed} onChange={(v) => change({ fixed: v || undefined })} unit="%" min={0} max={100} step={5} digits={0} width={26} tip="The share of what moved that the model must leave as it was" />
      </span>
      {credits && (
        <span className={s.ask}>Fuel credits on imports
          <NumberBox label="Renewable fuel credits on a barrel of imports, $/bbl" value={plan.credits ?? credits.value} changed={plan.credits !== undefined} onChange={(v) => change({ credits: v === null || (typeof usual === "number" && Math.abs(v - usual) < 0.005) ? undefined : v })} unit="$/bbl" min={0} max={100} step={0.5} digits={2} width={34} tip={credits.how} />
        </span>
      )}
      <span data-tip={net?.reasons.find((r) => r.id === "both_ways")?.text ?? "Barrels that crossed the same border in each direction serve different places."}>
        <Checkbox checked={!plan.cancels} onChange={(keep) => change({ cancels: !keep })}>Keep barrels that crossed both ways</Checkbox>
      </span>
      {made > 0 && <TextButton className={s.reset} onClick={() => change(START)}>Take back {made === 1 ? "your change" : `your ${made} changes`}</TextButton>}
    </div>
  );
}
