import type { Schema } from "@/api/client";
import { atStart } from "@/ui";
import s from "./scenarios.module.css";

/** What belongs to a result, as labels with figures in the server's words. One without a text is still being worked out. */
export function Facts({ facts }: { facts: Schema<"ScenarioFact">[] }) {
  return facts.length > 0 && <dl className={s.facts}>{facts.map((f) => <div key={f.id}><dt>{f.label}</dt><dd>{f.text ? atStart(f.text) : <span className={s.none}>Being worked out</span>}</dd></div>)}</dl>;
}
