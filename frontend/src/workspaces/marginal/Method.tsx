import { day, Dialog, num } from "@/ui";
import type { Catalogue } from "./ask";
import type { Network, Result } from "./data";
import s from "./network.module.css";

interface MethodProps {
  method: readonly string[]; limits: readonly string[]; costsAsOf: string; onClose: () => void;
  checks?: Network["checks"]; missing?: readonly string[]; sources?: Result["sources"];
}

/** How the figures are made, what they leave out, and the documents behind them. All of it is in the server's words. */
export function Method({ method, limits, costsAsOf, checks, missing, sources, onClose }: MethodProps) {
  return (
    <Dialog title="Method and limits" width={720} onClose={onClose}>
      <div className={s.method}>
        <h3>How the figures are made</h3><ul>{method.map((m) => <li key={m}>{m}</li>)}</ul>
        <h3>What they do not say</h3><ul>{[...limits, ...(missing ?? [])].map((m) => <li key={m}>{m}</li>)}</ul>
        {checks && <><h3>Checks of this answer</h3><dl>{checks.map((c) => <div key={c.id}><dt>{c.name}: {c.passed === null ? "not run" : c.passed ? "passed" : "failed"}</dt><dd>{c.text}{c.value !== null && c.id !== "actual" && <small> Difference {num(Math.abs(c.value) < 0.005 ? 0 : c.value, "", 2)} {c.unit}.</small>}</dd></div>)}</dl></>}
        {!!sources?.length && <><h3>Documents behind the costs, collected on {day(costsAsOf)}</h3><ul>{sources.map((x) => <li key={x.id}>{x.publisher}: {x.url ? <a href={x.url} target="_blank" rel="noreferrer">{x.title}</a> : x.title}{x.date && <small>, {x.date}</small>}</li>)}</ul></>}
      </div>
    </Dialog>
  );
}

export const methodOfSupply = (c: Catalogue, r?: Result) => ({ method: c.method, limits: c.limitations, costsAsOf: c.costs_as_of, sources: r?.sources });
export const methodOfNetwork = (n: Network) => ({ method: n.method, limits: n.limitations, costsAsOf: n.costs_as_of, checks: n.checks, missing: n.missing_costs, sources: n.sources });
