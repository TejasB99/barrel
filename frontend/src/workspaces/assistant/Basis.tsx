import type { ReactNode, Ref } from "react";
import { useApp } from "@/app/store";
import { cx, Panel, TextButton } from "@/ui";
import { Icon } from "@/ui/icons";
import { sourceId } from "./Answer";
import { addressOf, dataNote, referencesOf, type Answer } from "./ask";
import s from "./assistant.module.css";

type Reference = Answer["references"][number];

/** Whether there is anything to say about it. A question that still waits for a choice has not been answered yet. */
export const restsOn = (a: Answer) => a.status !== "needs_choice" && a.assumptions.length + a.limits.length + referencesOf(a).length > 0;

interface Props {
  answer: Answer;
  stale: boolean;
  /** Take the height of the place it stands in, and scroll inside it. */
  fill: boolean;
  /** Gets the element that is as tall as the text. */
  measure: Ref<HTMLDivElement>;
}

/** What the answer took for granted, what it leaves out, and where it came from. */
export function Basis({ answer: a, stale, fill, measure }: Props) {
  const references = referencesOf(a);
  return (
    <Panel hug={!fill} title="What this rests on" stale={stale} footer={dataNote(a)}>
      <div className={cx(s.basis, "fades")}><div ref={measure}>
        {a.assumptions.length > 0 && <Part title="Assumptions"><ul>{a.assumptions.map((x) => <li key={x}>{x}</li>)}</ul></Part>}
        {a.limits.length > 0 && <Part title="Limits"><ul>{a.limits.map((x) => <li key={x}>{x}</li>)}</ul></Part>}
        {references.length > 0 && <Part title="References"><ol>{references.map((r, i) => <li key={i} id={sourceId(i + 1)} tabIndex={-1}><span>{i + 1}</span><Name of={r} /></li>)}</ol></Part>}
      </div></div>
    </Panel>
  );
}

const Part = ({ title, children }: { title: string; children: ReactNode }) => <section><h3>{title}</h3>{children}</section>;

/** A published figure opens its lineage. A document and an answer of the server open in a new tab. */
function Name({ of: { label, ref, url, source } }: { of: Reference }) {
  const link = url ?? addressOf(source);
  if (ref) return <TextButton onClick={() => useApp.getState().explain(ref)}>{label}</TextButton>;
  return link ? <a href={link} target="_blank" rel="noreferrer">{label}<Icon name="external" size={11} /></a> : <span>{label}</span>;
}
