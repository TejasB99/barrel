import { useMemo } from "react";
import { addDays } from "@/app/periods";
import type { Calculation } from "@/app/store";
import { Button, cx, day, delta, inSentence, NOT_AVAILABLE, Num, num, NumberBox, Panel, Segmented, Slider, useSize, withUnit, type PanelData } from "@/ui";
import { BESIDE, Readings } from "./Beside";
import { Notes, Register, SERVER } from "./bits";
import type { Detail, WeightControl } from "./data";
import { classesOf, compared, PARTS } from "./facts";
import s from "./signals.module.css";

type Part = Detail["parts"][number];

/** What the table shows: the parts that make the score, or the readings that are left out of it. */
export type Shown = "counted" | "left";
/** A part that is a change in itself carries a sign. */
const isChange = (p: Part) => p.id === "momentum";
const inUnit = (p: Part, v: number | null) => (isChange(p) ? delta : num)(v, p.value.unit);

/** Why the score is what it is: each part, how unusual it is, what it weighs, and the points it adds to or takes from 50. */
export function Parts({ detail, stale, weights, shown = "counted", onShow }: { detail: Detail; stale: boolean; weights: WeightControl; shown?: Shown; /** Leave it out where the readings that are left out have a panel of their own. */ onShow?: (shown: Shown) => void }) {
  const { parts, default_weights: documented } = detail, chosen = weights.chosen ?? documented, without = new Map(detail.sensitivity.without.map((t) => [t.id, t.score])), scored = detail.score.value !== null, left = shown === "left";
  const change = (id: string, value: number) => { const next = { ...chosen, [id]: value }; weights.set(PARTS.every((p) => next[p] === documented[p]) ? null : next); };
  // One scale for every part. A market with small effects gets short bars, not long ones.
  const reach = Math.max(20, ...parts.map((p) => Math.abs(p.points ?? 0)));
  // Beside an open context panel there is room for the essential columns only. Where there is more, the sliders and the bars take it.
  const [measure, size] = useSize<HTMLDivElement>(), width = size.width || 735, roomy = width >= 660, wide = width >= 900, narrow = width < 500, tiny = width < 440;
  const columns = [undefined, narrow ? 84 : 88, ...(roomy ? [60] : []), narrow ? 44 : 48, tiny ? 56 : narrow ? 106 : roomy ? Math.max(132, width * 0.17) : 112, ...(roomy ? [50] : []), tiny ? 52 : narrow ? 84 : roomy ? Math.max(118, width * 0.16) : 104, ...(wide ? [92] : []), ...(roomy ? [74] : [])];

  const data = useMemo((): PanelData => ({
    name: `${detail.title}, parts of the tightness score, week ending ${day(detail.at)}`,
    columns: [{ label: "Part" }, { label: "Unit" }, { label: "Data class" }, { label: "Now" }, { label: "Five-year average" }, { label: "Part score", unit: "0 to 100" }, { label: "Weight" }, { label: "Share of the score", unit: "%" }, { label: "Points" }, { label: "Change in points over four weeks" }, { label: "Score without this part" }],
    rows: () => detail.parts.map((p) => [p.label, p.value.unit, p.value.data_class.toLowerCase(), p.value.value, p.average, p.tightness, p.weight, p.effective_weight, p.points, p.points_change_4w, detail.sensitivity.without.find((t) => t.id === p.id)?.score]),
  }), [detail]);

  return (
    <Panel title={`${detail.title}: ${left ? "left out" : "parts"} of the score`} classes={classesOf((left ? detail.context : parts).map((x) => x.value.data_class))} stale={stale} source="EIA" date={`Week ending ${day(detail.at)}`} hug
      tools={<>
        {weights.chosen && <Button small quiet icon="reset" data-tip={`Back to ${PARTS.map((p) => num(documented[p], "", 0)).join(", ")}`} onClick={() => weights.set(null)}>Reset weights</Button>}
        {onShow && <Segmented small label="Readings" value={shown} onChange={onShow} options={[{ value: "counted", label: "Counted", tip: "The five parts of the score" }, { value: "left", label: "Left out", tip: "Utilization, dependence, disruptions and prices, and why they do not count" }]} />}
      </>}
      footer={<Notes>{scored && detail.coverage !== null && detail.coverage < 99.5 && <span className={s.loud}>{detail.coverage_note}</span>}<span>{left ? BESIDE : detail.limitations[1]}</span></Notes>}>
      <div className={s.verdict} ref={measure}>
        {scored && <Num of={detail.score} unit="" digits={1} lead />}
        <div>
          <p>{detail.headline}</p>
          <p className={s.moves}>
            {scored ? <><Move value={detail.change_1w} usual={detail.usual_change_1w}>on the week</Move><Move value={detail.change_4w} usual={detail.usual_change_4w}>over four weeks</Move><Move value={detail.change_52w}>on the year</Move></> : detail.coverage_note}
          </p>
        </div>
      </div>
      {left ? <Readings detail={detail} /> : <><Register data={data} /><table className={s.parts}>
        <colgroup>{columns.map((w, i) => <col key={i} style={{ width: w }} />)}</colgroup>
        <thead><tr>
          <th scope="col">Part</th><th scope="col">Now</th>{roomy && <th scope="col" data-tip="Average of the same weeks in the last five years">5-yr avg</th>}
          <th scope="col" data-tip="0 is loose and 100 is tight, against the same weeks in the last five years">Score</th><th scope="col">Weight</th>
          {roomy && <th scope="col" data-tip="What the part counts for once the weights are scaled to 100% and parts without data are left out">Share</th>}<th scope="col" data-tip="What the part adds to 50 or takes from it">Points</th>
          {wide && <th scope="col" data-tip="How the points of the part changed over the last four weeks">4-week change</th>}
          {roomy && <th scope="col" data-tip="The score if this part counted for nothing">Without it</th>}
        </tr></thead>
        {parts.map((p) => {
          const absent = p.value.value === null, rest = without.get(p.id) ?? null;
          return (
            <tbody key={p.id} className={cx(absent && s.absent)}>
              <tr>
                <th scope="row" data-tip={`${p.definition}\n${p.why}`}>{p.label}</th>
                <td><Num value={p.value.value} unit={p.value.unit} showUnit change={isChange(p)} missing={p.sentence} lineage={absent ? undefined : (p.value.ref ?? (() => partOf(p, detail)))} /></td>
                {roomy && <td className={cx(p.average === null && s.faint)}>{absent ? "" : compared(inUnit(p, p.average))}</td>}
                <td className={cx(p.tightness === null && s.faint)}>{absent ? "" : compared(num(p.tightness, "", 0))}</td>
                <td rowSpan={2}>{tiny ? <NumberBox small label={`Weight of ${inSentence(p.label)}`} value={chosen[p.id] ?? 0} onChange={(v) => change(p.id, v ?? documented[p.id] ?? 0)} changed={chosen[p.id] !== documented[p.id]} min={0} max={100} step={1} digits={0} width={26} />
                  : <Slider compact label={`Weight of ${inSentence(p.label)}`} value={chosen[p.id] ?? 0} onChange={(v) => change(p.id, v)} original={documented[p.id] ?? 0} source="" min={0} max={100} step={1} digits={0} />}</td>
                {roomy && <td rowSpan={2}>{absent || !scored ? "" : withUnit(p.effective_weight, "%", 0)}</td>}
                <td rowSpan={2}>{p.points !== null && (tiny ? <Num value={p.points} unit="" digits={1} change lineage={() => pointsOf(p, detail)} /> : <Bar value={p.points} reach={reach} lineage={() => pointsOf(p, detail)} />)}</td>
                {wide && <td rowSpan={2}>{p.points_change_4w === null ? "" : delta(p.points_change_4w, "", 1)}</td>}
                {roomy && <td rowSpan={2}>{absent || !scored || !p.effective_weight ? "" : rest !== null ? num(rest, "", 1) : <span className={s.faint} data-tip="Too little is left to score this market without it">{NOT_AVAILABLE}</span>}</td>}
              </tr>
              <tr className={s.why}><td colSpan={roomy ? 4 : 3}>{p.sentence}</td></tr>
            </tbody>
          );
        })}
      </table></>}
      {!weights.valid && <p role="alert" className={s.problem}>At least one weight must be above zero. The figures still use the last set that was.</p>}
    </Panel>
  );
}

const Move = ({ value, usual, children }: { value: number | null; usual?: number | null; children: string }) => value !== null && (
  <span><b>{delta(value, "", 1)}</b> {children}{typeof usual === "number" && <small data-tip="The average size of such a change in this market, up or down">usual {num(usual, "", 1)}</small>}</span>
);

/** Points towards tight go right, towards loose go left. */
function Bar({ value, reach, lineage }: { value: number; reach: number; lineage: () => Calculation }) {
  const share = (Math.abs(value) / reach) * 50;
  return <span className={s.bar}><span><i style={{ width: `${share}%`, ...(value < 0 ? { right: "50%" } : { left: "50%" }), background: `var(${value < 0 ? "--dev-6" : "--dev-2"})` }} /></span><Num value={value} unit="" digits={1} change lineage={lineage} /></span>;
}

const pointsOf = (p: Part, d: Detail): Calculation => ({
  title: `Points from ${inSentence(p.label)}, ${inSentence(d.title)}, week ending ${day(d.at)}`, value: p.points, unit: "", change: true, formula: "The part's share of the score, times how far its own score is from 50.", basis: SERVER,
  inputs: [{ label: "Score of the part, 0 to 100", value: p.tightness, unit: "" }, { label: "Share of the score", value: p.effective_weight, unit: "%" }], note: p.why,
});
/** A part without a series of its own. The stock change opens the two readings behind it. */
const partOf = (p: Part, d: Detail): Calculation => {
  const stocks = d.parts.find((x) => x.id === "inventories")!, before = addDays(d.at, -28), now = stocks.value.value, average = { label: "Average of the same weeks in the last five years", value: p.average, unit: p.value.unit };
  return {
    title: `${p.label}, ${inSentence(d.title)}, week ending ${day(d.at)}`, value: p.value.value, unit: p.value.unit, change: isChange(p), formula: p.definition, basis: SERVER, note: p.why, data_class: p.value.data_class,
    inputs: isChange(p) && now !== null && p.value.value !== null ? [{ label: `Stocks, ${day(d.at)}`, value: now, unit: stocks.value.unit, ref: stocks.value.ref }, { label: `Stocks, ${day(before)}`, value: now - p.value.value, unit: stocks.value.unit, ref: stocks.key && `series:${stocks.key}@${before}` }, average]
      : [...(p.id === "cover" ? [{ label: `Stocks, ${day(d.at)}`, value: now, unit: stocks.value.unit, ref: stocks.value.ref }] : []), average],
  };
};
