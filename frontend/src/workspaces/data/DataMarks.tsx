import type { ReactNode } from "react";
import { useMeta } from "@/app/meta";
import { ClassTag, NOT_AVAILABLE, NOT_REPORTED, type DataClass } from "@/ui";
import s from "./methods.module.css";

const LINE = "M1 11C14 11 18 5 31 5S48 9 62 6 84 3 95 4";
const line = (colour: string, dash?: string) => <path d={LINE} fill="none" stroke={`var(${colour})`} strokeWidth={1.6} strokeDasharray={dash} />;

/** How each class looks on a chart, with the same colours and strokes as the charts. */
const LOOK: [of: DataClass, name: string, drawing: ReactNode, look: string][] = [
  ["REPORTED", "Reported", line("--current"), "A solid line."],
  ["DERIVED", "Derived", line("--current"), "A solid line. A click shows the sum behind it."],
  ["ESTIMATED", "Estimated", line("--current", "4 2"), "A dashed line."],
  ["FORECAST", "Forecast", <><path d="M31 5C48 9 62 6 95 0V12C62 11 48 11 31 5Z" fill="var(--forecast)" opacity={0.25} /><path d="M1 11C14 11 18 5 31 5" fill="none" stroke="var(--current)" strokeWidth={1.6} /><path d="M31 5C48 9 62 6 95 6" fill="none" stroke="var(--forecast)" strokeWidth={1.6} /></>, "Amber, with a band for the likely range."],
  ["SCENARIO", "Scenario", <>{line("--current")}<path d="M31 5C40 5 48 13 62 12S84 9 95 10" fill="none" stroke="var(--scenario)" strokeWidth={1.6} /></>, "Red beside the line without the scenario."],
  ["UNAVAILABLE", "Unavailable", null, "Nothing is drawn. BARREL never fills the place with a guess."],
];

/** The six kinds of figure in BARREL, and the two ways to say that there is none. */
export function DataMarks() {
  const { data } = useMeta();
  return (
    <div className={s.marks}>
      <p>A panel with figures carries a letter that says what kind they are. A figure that BARREL worked out never looks like one that EIA published.</p>
      <table>
        <thead><tr><th>Mark</th><th>What it means</th><th>On a chart</th></tr></thead>
        <tbody>
          {LOOK.map(([of, name, drawing, look]) => (
            <tr key={of}><th scope="row"><span><ClassTag of={of} /></span>{name}</th><td>{data?.data_classes[of]}</td><td>{drawing && <svg width={96} height={16} viewBox="0 0 96 16" aria-hidden="true">{drawing}</svg>}<small>{look}</small></td></tr>
          ))}
          <tr><th scope="row">{NOT_REPORTED}</th><td>Not reported. A public source covers this figure, and gave none for this period. BARREL never prints it as zero.</td><td><small>A gap in the line.</small></td></tr>
          <tr><th scope="row">{NOT_AVAILABLE}</th><td>Not available. No public source publishes this figure at all.</td><td><small>Nothing is drawn.</small></td></tr>
        </tbody>
      </table>
      <p>A figure that gets a dotted line under the pointer opens its source, its formula, its release date and the figures behind it.</p>
    </div>
  );
}
