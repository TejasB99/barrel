import { useMemo } from "react";
import { cx, day, delta, inSentence, month, num, ordinal, Panel, useSize, withUnit, type PanelData } from "@/ui";
import { Register } from "./bits";
import type { Detail, WeightControl } from "./data";
import { bandEdges } from "./facts";
import s from "./signals.module.css";

/**
 * How much the answer depends on the weights, on one scale: the score, where 1,000 other sets of weights put it, three
 * named sets that can be tried, and every week since 2010.
 */
export function Ruler({ detail, stale, weights }: { detail: Detail; stale: boolean; weights: WeightControl }) {
  const { sensitivity: x, distribution: d, score } = detail, now = score.value, most = Math.max(1, ...d.counts), at = (v: number) => `${v}%`;
  const data = useMemo((): PanelData => ({
    name: `${detail.title}, tightness score with other weights`, columns: [{ label: "Weights" }, { label: "Score" }],
    rows: () => [["On screen", now], ...(x.low !== null ? [["Low of 9 in 10 other sets", x.low], ["High of 9 in 10 other sets", x.high]] : []), ...[...x.alternatives, ...x.without].map((t) => [t.label, t.score])] as [string, number | null][],
  }), [detail.title, now, x]);
  const since = d.start && `since ${month(d.start)}`, [measure, size] = useSize<HTMLParagraphElement>(), roomy = !size.width || size.width >= 620;
  return (
    <Panel title="How much the weights matter" file={`Tightness with other weights, ${inSentence(detail.title)}`} classes="DERIVED" stale={stale} hug note={x.low !== null && <>{num(x.sets, "", 0)} random sets of weights</>} source="EIA" date={`Week ending ${day(detail.at)}`} hideFooter>
      <Register data={data} />
      <p className={s.saying} ref={measure}>
        {x.low !== null && x.high !== null ? <>With 9 in 10 other sets of weights the score is {num(x.low, "", 0)} to {num(x.high, "", 0)}. {withUnit(x.same_band, "%", 0)} of them keep it in the same band, and {withUnit(x.same_side, "%", 0)} on the same side of 50.</>
          : "There is too little data in this market to compare sets of weights."}
      </p>
      {d.weeks > 0 && <div className={s.ruler}>
        <div className={s.rulerRow}>
          <span>All weeks {since}</span>
          <span className={cx(s.track, s.counts)}>{d.counts.map((n, i) => <i key={i} style={{ height: `${(n / most) * 100}%` }} data-tip={`${num(d.edges[i], "", 0)} to ${num(d.edges[i + 1], "", 0)}: ${num(n, "", 0)} of ${num(d.weeks, "", 0)} weeks`} />)}<Now value={now} /></span>
          <span className={s.wide} data-tip={[`Tighter than ${withUnit(d.percentile, "%", 0)} of weeks ${since}`, d.highest_at && `Tightest: ${num(d.highest, "", 0)}, week ending ${day(d.highest_at)}`, d.lowest_at && `Loosest: ${num(d.lowest, "", 0)}, week ending ${day(d.lowest_at)}`].filter(Boolean).join("\n")}>{d.percentile === null ? "" : `${ordinal(d.percentile)} percentile`}</span>
        </div>
        {x.low !== null && x.high !== null && (
          <div className={s.rulerRow}>
            <span>9 in 10 other sets</span><span className={s.track}><i className={s.span} style={{ left: at(x.low), width: at(x.high - x.low) }} /><Now value={now} /></span><span>{num(x.low, "", 0)}–{num(x.high, "", 0)}</span><span />
          </div>
        )}
        {x.alternatives.map((t) => t.score !== null && (
          <button key={t.id} type="button" className={s.rulerRow} data-tip={`Use ${t.label.toLowerCase()}`} onClick={() => weights.set(t.weights)}>
            <span className={s.offer}>{t.label}</span>
            <span className={s.track}>{now !== null && <i className={s.link} style={{ left: at(Math.min(now, t.score)), width: at(Math.abs(now - t.score)) }} />}<i className={s.dot} style={{ left: at(t.score) }} /><Now value={now} /></span>
            <span>{num(t.score, "", 0)}</span><span>{now === null ? "" : delta(t.score - now, "", 0)}</span>
          </button>
        ))}
        <div className={cx(s.rulerRow, s.axis)} aria-hidden="true"><span /><span className={s.track}>{bandEdges(detail.bands).map((b) => <span key={b.id} style={{ left: at(b.lower), width: at(b.upper - b.lower) }}>{roomy ? b.label : num(b.lower, "", 0)}</span>)}</span><span /><span /></div>
      </div>}
    </Panel>
  );
}

const Now = ({ value }: { value: number | null }) => (value === null ? null : <i className={s.now} style={{ left: `${value}%` }} />);
