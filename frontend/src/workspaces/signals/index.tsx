import { useState } from "react";
import { useMeta, useReferenceMark } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { cx, day, Empty, inSentence, MethodNotes, month, Tabs, Workspace, type MethodPart } from "@/ui";
import { Anomalies } from "./Anomalies";
import { NotesContext } from "./bits";
import { useCoverage, useSubject, type SignalView } from "./data";
import { Regimes } from "./Regimes";
import { Similar } from "./Similar";
import { Tightness } from "./Tightness";
import s from "./signals.module.css";

/** `made` is what the server fits or tests ahead of time for the tab. */
const VIEWS = [
  { value: "tightness", label: "Tightness", View: Tightness, id: "tightness", made: "Link with prices" }, { value: "anomalies", label: "Anomalies", View: Anomalies, id: "anomalies", made: "Model for unusual combinations" },
  { value: "regimes", label: "Regimes", View: Regimes, id: "regimes", made: "Regimes" }, { value: "similar", label: "Similar periods", View: Similar, id: "analogs", made: "Method" },
] as const;
type ViewName = (typeof VIEWS)[number]["value"];

/** Which conditions are unusual, how long they have lasted, and what followed similar ones. */
export default function Signals() {
  const [tab, setTab] = useParam<ViewName>("tab", "tightness"), { week, at } = useSubject(), monthly = useApp((a) => a.freq === "M"), mode = useApp((a) => a.mode);
  const [notes, setNotes] = useState<MethodPart[]>([]);
  const { value, View, id, made } = VIEWS.find((v) => v.value === tab) ?? VIEWS[0], mark = useReferenceMark(), few = useMeta().data?.reference_set;
  // The strip above follows the mode in the top bar. Signals describe what was reported, so in the other modes the title says so.
  const basis = mark || (mode === "historical" ? "Signals use weekly figures." : `Signals use reported weekly figures, not the ${mode}.`);
  const header = { title: "Market signals", subtitle: week && `Week ending ${day(week)}${monthly && at ? `, the last one in ${month(at)}` : ""}. ${basis}` };
  if (few) return <Workspace {...header}><Empty title="There are no signals for the reference figures">BARREL shows its small reference set, {few}. A signal compares a week with earlier years, so it needs the full data. Run refresh.ps1 to download it.</Empty></Workspace>;
  return (
    <Workspace {...header} tools={<MethodNotes parts={notes} />}>
      <div className={s.screen}>
        <div className={s.top}><Tabs label="Signal" value={value} onChange={setTab} options={VIEWS.map((v) => ({ value: v.value, label: v.label }))} /><Age id={id} made={made} /></div>
        <div className={s.view}><NotesContext value={setNotes}><View /></NotesContext></div>
      </div>
    </Workspace>
  );
}

/** How old the stored model or test behind a tab is. It stands out once a new year has data that it has not seen. */
function Age({ id, made }: { id: SignalView["id"]; made: string }) {
  const { view } = useCoverage(id, useSubject()), training = view?.available ? view.training : null, text = training && `${made}: ${inSentence(training.note)}`;
  return <p className={cx(s.age, training && training.state !== "up to date" && s.old)}>{text && <span data-tip-cut={text}>{text}</span>}</p>;
}
