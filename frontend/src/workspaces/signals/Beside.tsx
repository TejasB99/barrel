import { useMemo } from "react";
import type { Calculation } from "@/app/store";
import { cx, day, inSentence, NOT_AVAILABLE, Num, num, Panel, useSize, type PanelData } from "@/ui";
import { Notes, Register, SERVER } from "./bits";
import type { Detail } from "./data";
import { classesOf, compared } from "./facts";
import s from "./signals.module.css";

/** How a reading is made, the published figures behind it, and why it does not count. */
const madeOf = (c: Detail["context"][number], d: Detail): Calculation => ({
  title: `${c.label}, ${inSentence(d.title)}, week ending ${day(d.at)}`, value: c.value.value, unit: c.value.unit, data_class: c.value.data_class, formula: c.definition, basis: SERVER, note: `${c.sentence} ${c.left_out}`,
  inputs: [...c.inputs, { label: "Average of the same weeks in the last five years", value: c.average, unit: c.value.unit }],
});

/**
 * Readings that help to judge a score and are not counted in it: how unusual each one is, what the score would be if it
 * counted a little, and why it is left out.
 */
export function Readings({ detail }: { detail: Detail }) {
  const [measure, size] = useSize<HTMLDivElement>(), roomy = !size.width || size.width >= 560, { context } = detail, columns = [undefined, 118, ...(roomy ? [64] : []), 52, 92];
  const data = useMemo((): PanelData => ({
    name: `${detail.title}, readings left out of the tightness score, week ending ${day(detail.at)}`,
    columns: [{ label: "Reading" }, { label: "Unit" }, { label: "Data class" }, { label: "Now" }, { label: "Five-year average" }, { label: "Reading score", unit: "0 to 100" }, { label: "Tightness score with a tenth of the weight on it" }, { label: "In words" }, { label: "Why it is left out" }, { label: "Test" }],
    rows: () => detail.context.map((c) => [c.label, c.value.unit, c.value.data_class.toLowerCase(), c.value.value, c.average, c.tightness, c.score_with, c.sentence, c.left_out, c.test]),
  }), [detail]);
  return (
    <div ref={measure}>
      <Register data={data} />
      <table className={s.parts}>
        <colgroup>{columns.map((w, i) => <col key={i} style={{ width: w }} />)}</colgroup>
        <thead><tr>
          <th scope="col">Reading</th><th scope="col">Now</th>{roomy && <th scope="col" data-tip="Average of the same weeks in the last five years">5-yr avg</th>}
          <th scope="col" data-tip="0 is loose and 100 is tight, against the same weeks in the last five years">Score</th><th scope="col" data-tip="The tightness score of this market if the reading had a tenth of the weight">Score with it</th>
        </tr></thead>
        {context.map((c) => {
          const absent = c.value.value === null;
          return (
            <tbody key={c.id} className={cx(absent && s.absent)}>
              <tr>
                <th scope="row" data-tip={c.why}>{c.label}</th>
                <td>{absent ? <span data-tip={c.sentence}>{NOT_AVAILABLE}</span> : <Num of={c.value} showUnit={c.value.unit !== "events"} lineage={() => madeOf(c, detail)} />}</td>
                {roomy && <td>{absent ? "" : compared(num(c.average, c.value.unit))}</td>}
                <td>{absent ? "" : compared(num(c.tightness, "", 0))}</td>
                <td data-tip={c.test ?? undefined}>{c.score_with === null ? "" : num(c.score_with, "", 1)}</td>
              </tr>
              <tr className={cx(s.why, s.across)}><td colSpan={roomy ? 5 : 4}><span className={cx(!absent && s.loud)}>{c.sentence}</span> {c.left_out}</td></tr>
            </tbody>
          );
        })}
      </table>
    </div>
  );
}

export const BESIDE = "Not counted in the score. The last column gives each reading a tenth of the weight.";

/** The same readings as a panel of their own, where there is room for them under the parts. */
export const Beside = ({ detail, stale }: { detail: Detail; stale: boolean }) => (
  <Panel title={`${detail.title}: left out of the score`} classes={classesOf(detail.context.map((c) => c.value.data_class))} stale={stale} source="EIA" date={`Week ending ${day(detail.at)}`} hug footer={<Notes><span>{BESIDE}</span></Notes>}><Readings detail={detail} /></Panel>
);
