import { useApp } from "@/app/store";
import { Dialog } from "@/ui";
import { useChoices, useGrades, useYear, type Delivery, type RuleMap } from "./data";
import { Documents } from "./Documents";
import type { Level } from "./limits";
import { yearOf } from "./when";
import s from "./specs.module.css";

/** How the rules become limits, grades and answers, and what they leave open. All of it is in the server's words. */
export function Method({ map, day, level, delivery, onClose }: { map: RuleMap | undefined; day: string; level: Level; delivery: Delivery | undefined; onClose: () => void }) {
  const year = useYear(yearOf(day)).data, grades = useGrades(yearOf(day), level).data, limits = [...new Set([map, grades, delivery].flatMap((x) => x?.limitations ?? []))], rules = (year ?? map)?.method;
  // These points were written down after the last check. A view of the past must not know them.
  const asOf = useApp((a) => a.asOf), choices = useChoices().data, open = asOf ? [] : choices?.open_points ?? [];
  return (
    <Dialog title="Method and limits" width={720} onClose={onClose}>
      <div className={s.method}>
        {rules && <><h3>Limits and dates</h3><p>{rules}</p></>}
        {grades && <><h3>Grades</h3><p>{grades.method}</p></>}
        {delivery && <><h3>The check of a blend</h3><p>{delivery.method}</p></>}
        {limits.length > 0 && <><h3>What the rules here leave open</h3><ul className={s.points}>{limits.map((x) => <li key={x}>{x}</li>)}</ul></>}
        {open.length > 0 && <><h3>What no public source could answer</h3><dl className={s.open}>{open.map((x) => <div key={x.topic}><dt>{x.topic}</dt><dd>{x.why}</dd></div>)}</dl></>}
        {!!map?.sources.length && <><h3>Documents behind the map</h3><Documents sources={map.sources} /></>}
      </div>
    </Dialog>
  );
}
