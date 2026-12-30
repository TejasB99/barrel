import { useMemo } from "react";
import { useParam } from "@/app/params";
import { LineChart, type Band, type LineSeries } from "@/charts";
import { day, inSentence, Panel, Segmented } from "@/ui";
import type { Detail } from "./data";
import { differs, spansOf, type Length } from "./facts";
import s from "./signals.module.css";

const LENGTHS: Length[] = [["1y", "1 year", 371], ["5y", "5 years", 1827]];
interface Props { detail: Detail; stale: boolean; latest: string | undefined; onPickDate: (date: string) => void }

/** What a test says about prices, then the score over time with the range other weights give. */
export function ScoreHistory({ detail: d, stale, latest, onPickDate, parts }: Props & { parts?: { shown: boolean; onChange: (shown: boolean) => void } }) {
  const { history: h } = d, name = inSentence(d.title), [span, setSpan] = useParam("span", "5y"), { value, from, options } = spansOf(h.dates, LENGTHS, span);
  const lines = useMemo((): LineSeries[] => [{ id: "score", name: "Score", unit: "", dates: h.dates, values: h.score, data_class: "DERIVED", digits: 1 }], [h]);
  const bands = useMemo((): Band[] => (h.low.some((v) => v !== null) ? [{ id: "range", name: "9 in 10 other sets of weights", dates: h.dates, low: h.low, high: h.high }] : []), [h]);
  const byPart = useMemo((): LineSeries[] => d.parts.filter((p) => h.points[p.id]?.some((v) => v !== null)).map((p) => ({ id: p.id, name: p.label, unit: "points", dates: h.dates, values: h.points[p.id]!, data_class: "DERIVED", digits: 1 })), [d.parts, h]);
  const tested = d.price_test, spans = options.length > 1 && <Segmented small label="Time span" value={value} onChange={setSpan} options={options} />;
  return (
    <Panel title={parts?.shown ? `Points by part, ${name}` : `Tightness of ${name}`} unit={parts?.shown ? "points above or below 50" : "0 to 100"} classes="DERIVED" stale={stale}
      tools={<>{parts && <Segmented small label="What to draw" value={parts.shown ? "parts" : "score"} onChange={(v) => parts.onChange(v === "parts")} options={[{ value: "score", label: "Score" }, { value: "parts", label: "Parts" }]} />}{spans}</>}
      source="EIA" date={`Week ending ${day(d.at)}`}>
      <p className={s.chartNote}><b>{parts?.shown ? "Above zero a part pushes the score towards tight, below zero towards loose." : tested ? <Quieter>{`${differs(d.weights, d.default_weights) ? "This test used the documented weights, not yours. " : ""}${tested.later_sentence} ${tested.now_sentence}`}</Quieter> : d.limitations[0]}</b></p>
      {parts?.shown ? <LineChart label={`Points each part adds to the tightness score, ${name}`} lines={byPart} from={from} at={d.at === latest ? null : d.at} onPickDate={onPickDate} link="signals-tightness" />
        : <LineChart label={`Tightness score, ${name}`} lines={lines} bands={bands} from={from} at={d.at === latest ? null : d.at} scale={[0, 100]} onPickDate={onPickDate} link="signals-tightness" empty="There is no score for these weeks." />}
    </Panel>
  );
}

/** A sentence whose statistics stand in brackets. The words come first, so the brackets are quieter. */
const Quieter = ({ children }: { children: string }) => children.split(/(\([^)]*\))/).map((x, i) => (i % 2 ? <span key={i} className={s.faint}>{x}</span> : x));

/** What moved the score: the points of each part over time. Shown beside the score when there is room for both. */
export function PartsHistory({ detail: d, stale, latest, onPickDate }: Props) {
  const { history: h } = d, name = inSentence(d.title), [span] = useParam("span", "5y"), { from } = spansOf(h.dates, LENGTHS, span);
  const lines = useMemo((): LineSeries[] => d.parts.filter((p) => h.points[p.id]?.some((v) => v !== null)).map((p) => ({ id: p.id, name: p.label, unit: "points", dates: h.dates, values: h.points[p.id]!, data_class: "DERIVED", digits: 1 })), [d.parts, h]);
  return (
    <Panel title={`Points by part, ${name}`} unit="points above or below 50" classes="DERIVED" stale={stale} source="EIA" date={`Week ending ${day(d.at)}`}>
      <LineChart label={`Points each part adds to the tightness score, ${name}`} lines={lines} from={from} at={d.at === latest ? null : d.at} onPickDate={onPickDate} link="signals-tightness" />
    </Panel>
  );
}
