import { useLayoutEffect, useMemo, useRef, type ReactNode } from "react";
import { atStart, ClassTag, cx, day as dayName, shortDay, usePanelData, type PanelData } from "@/ui";
import type { Year } from "./data";
import { Documents } from "./Documents";
import s from "./specs.module.css";

type Entry = Year["dates"][number];
const LAYER: Record<Entry["layer"], string> = { federal: "Federal", state: "State", operator: "Pipeline" };
const KIND: Record<Entry["kind"], string> = { first_day: "First day", last_day: "Last day", period: "" };
/** "Refiners and importers, pipelines, terminals, stations", or one word where a date is for all of them. */
const whoText = (who: readonly string[]) => (who.length > 3 ? "Everyone" : atStart(who.join(", ")));

export interface Pointed { start: string; end: string; areas: string[] }
interface DatesProps {
  year: Year;
  day: string;
  /** The dates are those of another year than the map. */
  isLate: boolean;
  onGo: (day: string) => void;
  /** What the pointer is on: the days, for the slider, and the areas, for the map. An empty list means the whole country. */
  onPoint: (to: Pointed | null) => void;
}

/** The dates that the trade works to: law for each step of the chain, and what pipelines ask for before it. Then the waivers of the year, and what can still change. */
export function Dates({ year, day, isLate, onGo, onPoint }: DatesProps) {
  const box = useRef<HTMLDivElement>(null), next = year.dates.find((d) => (d.end ?? d.start) >= day);
  usePanelData(useMemo((): PanelData => ({
    name: `Dates in ${year.year}`, columns: [{ label: "First" }, { label: "Last" }, { label: "Kind" }, { label: "Layer" }, { label: "Where" }, { label: "Who" }, { label: "What changes" }, { label: "Estimated" }],
    rows: () => year.dates.map((d) => [d.start, d.end, KIND[d.kind] || "Period", LAYER[d.layer], d.where, d.who.join(", "), d.text, d.estimated ? "yes" : "no"]),
  }), [year]), "table");
  // The next date that matters stands at the top, and moves on with the day.
  useLayoutEffect(() => {
    const el = box.current, row = el?.querySelector<HTMLElement>("[data-next=true]");
    if (el && row) el.scrollTop = row.offsetTop - (el.querySelector("thead")?.offsetHeight ?? 0);
  }, [next?.id, year.year]);

  return (
    <div ref={box} className={cx(s.dates, isLate && s.late)} onPointerLeave={() => onPoint(null)}>
      <table aria-label={`Dates in ${year.year}`}>
        <thead><tr><th scope="col">Date</th><th scope="col">Layer</th><th scope="col">Where and who</th><th scope="col">What changes</th></tr></thead>
        <tbody>
          {year.dates.map((d) => (
            <tr key={d.id} data-past={(d.end ?? d.start) < day} data-next={d.id === next?.id} onPointerEnter={() => onPoint({ start: d.start, end: d.end ?? d.start, areas: d.everywhere ? [] : d.areas })}>
              <td><button type="button" data-tip={`Show ${dayName(d.start)} on the map`} onClick={() => onGo(d.start)}>{shortDay(d.start)}{d.end && ` to ${shortDay(d.end)}`}</button>{d.estimated && <> <ClassTag of="ESTIMATED" /></>}<small>{KIND[d.kind]}</small></td>
              <td><span className={cx(s.layer, d.layer === "operator" && s.practice)}>{LAYER[d.layer]}</span></td>
              <td>{d.where}<small>{whoText(d.who)}</small></td>
              <td><details><summary>{d.text}</summary><Documents ids={d.source_ids} sources={year.sources} /></details></td>
            </tr>
          ))}
        </tbody>
      </table>
      {year.waivers.length > 0 && (
        <Part title={`Waivers in ${year.year}`} about="EPA can set federal limits aside in an emergency. A state's own limit stands until the state acts.">
          {year.waivers.map((w) => <Item key={w.id} when={`${shortDay(w.start)} to ${shortDay(w.end)}`} what={w.name.split(", in force")[0]!} why={[w.where, w.notes].filter(Boolean).join(". ")} ids={w.source_ids} year={year} onGo={() => onGo(w.start)} />)}
        </Part>
      )}
      {year.watch.length > 0 && (
        <Part title="What can still change the rules">
          {year.watch.map((w) => <Item key={w.id} when={w.date ? dayName(w.date) : "No date"} what={w.what} why={w.why} ids={w.source_ids} year={year} onGo={w.date ? () => onGo(w.date!) : undefined} />)}
        </Part>
      )}
    </div>
  );
}

const Part = ({ title, about, children }: { title: string; about?: string; children: ReactNode }) => <section className={s.also}><h3>{title}{about && <span>{about}</span>}</h3>{children}</section>;

function Item({ when, what, why, ids, year, onGo }: { when: string; what: string; why: string; ids: readonly string[]; year: Year; onGo?: () => void }) {
  return (
    <div className={s.item}>
      {onGo ? <button type="button" onClick={onGo} data-tip="Show this day on the map">{when}</button> : <span>{when}</span>}
      <details><summary>{what}</summary><p>{why}</p><Documents ids={ids} sources={year.sources} /></details>
    </div>
  );
}
