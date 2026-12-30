import { useState } from "react";
import { useParam } from "@/app/params";
import { isDraft, shareScenario, titleOf, useScenario } from "@/app/scenario";
import { useApp } from "@/app/store";
import { Button, Checkbox, Segmented, Workspace } from "@/ui";
import { Compare } from "./Compare";
import { useOutageLink, usePassedScenario, usePlaceName } from "./data";
import { Inputs } from "./Inputs";
import { Method } from "./Method";
import { Result } from "./Result";
import { Reverse } from "./Reverse";
import s from "./scenarios.module.css";

type View = "scenario" | "compare" | "reverse";
const VIEWS: { value: View; label: string }[] = [{ value: "scenario", label: "Scenario" }, { value: "compare", label: "Compare" }, { value: "reverse", label: "Reverse stress test" }];

/** If this happens, what happens to the balance, where, for how long, and what would fix it? */
export default function Scenarios() {
  const [view, setView] = useParam<View>("view", "scenario"), state = useScenario(), isShared = useApp((a) => a.mode === "scenario"), [isMethod, setMethod] = useState(false), place = usePlaceName(), { id, source, spec, result } = state;
  useOutageLink();
  usePassedScenario();
  // An edited copy is best compared with what it was made from.
  const compare = () => { const { set } = useApp.getState(); set({ params: { view: "compare", ids: isDraft(id) && ["template", "saved"].includes(source.kind) ? `${source.id},${id}` : id } }); };
  return (
    <Workspace title="Scenarios" subtitle={view === "scenario" ? spec && titleOf(id, source, spec.name) : place} tools={
      <>
        {result && view === "scenario" && <Button small quiet onClick={() => setMethod(true)}>Method and limits</Button>}
        {view === "scenario" && <Checkbox checked={isShared} disabled={!spec} onChange={(on) => shareScenario(on, id)}>Show across the application</Checkbox>}
        {/* Without a comparison of the reader's own, the one that begins here is the scenario on screen. */}
        <Segmented small label="View" value={view} onChange={(next) => (next === "compare" && spec && !useApp.getState().params.ids ? compare() : setView(next))} options={VIEWS} />
      </>
    }>
      {view === "compare" ? <Compare /> : view === "reverse" ? <Reverse /> : <div className={s.lab}><Inputs state={state} onCompare={compare} /><Result state={state} /></div>}
      {isMethod && result && <Method result={result} onClose={() => setMethod(false)} />}
    </Workspace>
  );
}
