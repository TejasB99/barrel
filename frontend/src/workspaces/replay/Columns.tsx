import { useMemo } from "react";
import { useApp } from "@/app/store";
import { ClassTag, day, Panel, publisher, usePanelData, type PanelData } from "@/ui";
import type { Point, Step } from "./dissect";
import s from "./autopsy.module.css";

interface Props { step: Step; /** The name of the event, for the files. */ name: string }

/** One statement. A click shows where its figure came from; a source opens in its own tab. */
function Statement({ of: p }: { of: Point }) {
  return (
    <li>
      {p.data_class && <ClassTag of={p.data_class} />}
      <div>
        <p>
          {p.ref ? <button type="button" className={s.origin} data-tip="Show where this figure comes from" onClick={() => useApp.getState().explain(p.ref!)}>{p.text}</button> : p.text}
          <span className={s.from}>
            {p.source && <> {p.source.url ? <a href={p.source.url} target="_blank" rel="noreferrer" data-tip={`Open the source: ${p.source.publisher}, ${p.source.title}`}>{publisher(p.source.publisher)}</a> : <span data-tip={`${p.source.publisher}, ${p.source.title}`}>{publisher(p.source.publisher)}</span>}</>}
            {p.public && <>{p.source ? ", public" : " Public"} on {day(p.public)}</>}
          </span>
        </p>
      </div>
    </li>
  );
}

/** Statements as a file: what is said, for which date, when it was public, and who said it. */
function useStatements(name: string, points: Point[]): void {
  usePanelData(useMemo((): PanelData => ({
    name, columns: [{ label: "Statement" }, { label: "Class" }, { label: "Date" }, { label: "Public on" }, { label: "Source" }, { label: "Address" }],
    rows: () => points.map((p) => [p.text, p.data_class ?? "", p.date ?? "", p.public ?? "", p.source?.publisher ?? "", p.source?.url ?? ""]),
  }), [name, points]), "table");
}

function ShownList({ step }: { step: Step }) {
  useStatements(`${step.title}: what the data show`, step.data);
  return <ul className={s.statements}>{step.data.map((p) => <Statement key={p.text} of={p} />)}{!step.data.length && <li><p>Nothing was measured for this step.</p></li>}</ul>;
}
export const Shown = ({ step, name }: Props) => <Panel title="What the data show" file={`${name}, ${step.title}, what the data show`} note="measured or worked out"><ShownList key={step.id} step={step} /></Panel>;

export const Meanings = ({ step }: { step: Step }) => (
  <Panel title="What they may mean" note="not a finding">
    <ul key={step.id} className={s.statements}>{step.meaning.map((m) => <li key={m}><div><p>{m}</p></div></li>)}{!step.meaning.length && <li><div><p>These figures alone suggest no reading.</p></div></li>}</ul>
  </Panel>
);

function CauseList({ step }: { step: Step }) {
  useStatements(`${step.title}: what supports a cause`, step.cause);
  return (
    <ul className={s.statements}>
      {step.cause.map((p) => <Statement key={p.text} of={p} />)}
      {step.no_cause && <li className={s.none}><div><p>{step.no_cause}</p></div></li>}
    </ul>
  );
}
export const Causes = ({ step, name }: Props) => <Panel title="What supports a cause" file={`${name}, ${step.title}, what supports a cause`} note="sources and comparisons only"><CauseList key={step.id} step={step} /></Panel>;
