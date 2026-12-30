import { useMemo } from "react";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Combobox, NumberBox, Tabs, Workspace } from "@/ui";
import { Calibration } from "./Calibration";
import { subjects } from "./Controls";
import { chooseSubject, useChoices, useEvery, useSubject, useSubjectName } from "./data";
import { Directory } from "./Directory";
import { Economics } from "./Economics";
import { Notes } from "./Notes";
import { Process } from "./Process";
import { parseSubject, portable, subjectText, TYPE_SIZE } from "./settings";
import s from "./refineries.module.css";

export type Tab = "directory" | "process" | "economics" | "calibration";
const TABS: { value: Tab; label: string }[] = [{ value: "directory", label: "Directory" }, { value: "process", label: "Process model" }, { value: "economics", label: "Economics" }, { value: "calibration", label: "Calibration" }];
const isModel = (tab: Tab) => tab === "process" || tab === "economics";

/** What each plant can make, what it matters to its region, and what happens if part of it stops. */
export default function Refineries() {
  const [asked, setTab] = useParam<Tab>("tab", "directory"), tab = TABS.some((t) => t.value === asked) ? asked : "directory";
  const go = (next: Tab) => {
    const { refinery, params, set, closeContext } = useApp.getState();
    // The refinery that was chosen in the directory is the one that the reader wants to see in the model.
    if (refinery && isModel(next) && !isModel(tab)) { closeContext(); set({ params: { ...params, tab: next, plant: refinery } }); } else setTab(next);
  };
  return (
    <Workspace title="Refineries" subtitle={isModel(tab) ? <About /> : undefined} tools={<><Notes tab={tab} />{isModel(tab) && <PlantPicker />}</>}>
      <div className={s.page}>
        <Tabs label="View" value={tab} onChange={go} options={TABS} />
        <div className={s.view}>{tab === "process" ? <Process /> : tab === "economics" ? <Economics /> : tab === "calibration" ? <Calibration /> : <Directory />}</div>
      </div>
    </Workspace>
  );
}

/** One line about the plant in the model. */
function About() {
  const { subject, part } = useSubject(), name = useSubjectName(subject), list = useEvery().data, plant = subject.kind === "refinery" ? list?.refineries.find((r) => r.id === subject.id) : undefined;
  if (plant) return <>{plant.kind_name} refinery of {plant.parent} in {plant.site}, {plant.state}</>;
  return <>{subject.kind === "type" ? "The average of all US refineries of this type, scaled to one size" : `All refineries of ${name === "United States" ? "the United States" : `the ${name}`}, as if they were one plant.${part ? " EIA has no yields for a part of it." : ""}`}</>;
}

/** The plant that the model and its margin are about. Without a choice it is the region on screen. */
function PlantPicker() {
  const { subject, isOwn, size } = useSubject(), name = useSubjectName(subject), list = useEvery().data, choices = useChoices(), options = useMemo(() => subjects(list, choices), [list, choices]);
  const resize = (v: number | null) => { const { params, set } = useApp.getState(), { size: _, ...rest } = params; set({ params: v === null || v === TYPE_SIZE ? rest : { ...rest, size: String(v) } }); };
  return (
    <div className={s.plant}>
      {subject.kind === "type" && <><span>Size</span><NumberBox label="Crude capacity of the plant, thousand barrels a day" value={size} onChange={resize} min={1} max={2000} step={10} digits={0} unit="kb/d" width={34} changed={size !== TYPE_SIZE} /></>}
      <span>Plant</span><Combobox label="Plant in the model" placeholder={isOwn ? "Refinery, region or type" : name} value={isOwn ? subjectText(subject) : null} width={270} clearable options={options} onChange={(v) => chooseSubject(v ? parseSubject(v) : null, portable)} />
    </div>
  );
}
