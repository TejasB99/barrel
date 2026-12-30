import { cx, day, num, tick } from "@/ui";
import type { Alert } from "./Anomalies";
import { placeOn, wholeRank } from "./facts";
import s from "./signals.module.css";

const at = (reach: number, v: number) => ({ left: `${placeOn(reach, v)}%` });
const signed = (v: number) => (v > 0 ? `+${tick(v)}` : tick(v));

/** The size of an alert in words, with its peak. A combination has a rank among earlier weeks instead of a distance. */
export function sizeInWords({ kind, active, score: now, peak_score: peak, peak_at }: Alert) {
  if (now === null) return "Not known for this week";
  const rank = kind === "combination", way = (v: number) => (v < 0 ? "below" : "above"), when = `in the week ending ${day(peak_at)}`;
  const size = rank ? `More unusual than ${wholeRank(now) === 100 ? "any earlier week" : `${wholeRank(now)}% of earlier weeks`}` : `${num(Math.abs(now), "", 1)} ${kind === "seasonal" ? "times the usual spread" : "standard errors"} ${way(now)} normal`;
  if (!active) return `${size}, ${when}`;
  return peak === null || peak === now ? size : `${size}, after a peak of ${rank ? `${wholeRank(peak)}%` : num(Math.abs(peak), "", 1)}${!rank && way(peak) !== way(now) ? ` ${way(peak)} normal` : ""} ${when}`;
}

/** The scale of the column, in its header. */
export const DistanceHead = ({ reach }: { reach: number }) => (
  <span className={s.scale} aria-label="Distance from normal">{[-1, -0.5, 0, 0.5, 1].map((x) => <i key={x} style={at(reach, x * reach)}>{signed(x * reach)}</i>)}</span>
);

/** How far an alert stands from normal, and how far it was at its peak, on one scale for every row. Inside the grey band an alert fades. */
export function Distance({ alert: a, reach, exit }: { alert: Alert; reach: number; exit: number }) {
  if (a.kind === "combination" || a.score === null || a.peak_score === null) return null;
  const now = placeOn(reach, a.score), peak = placeOn(reach, a.peak_score), low = a.score < 0;
  return (
    <span className={s.distance} aria-hidden="true">
      <i className={s.calm} style={{ ...at(reach, -exit), width: `${placeOn(reach, exit) - placeOn(reach, -exit)}%` }} />
      <i className={s.normal} style={at(reach, 0)} />
      {peak !== now && <><i className={s.back} style={{ left: `${Math.min(peak, now)}%`, width: `${Math.abs(peak - now)}%` }} /><i className={s.peak} style={{ left: `${peak}%` }} /></>}
      <i className={cx(s.point, a.kind === "level_shift" && s.step, a.fading || !a.active ? s.calmer : low ? s.low : s.high, Math.abs(a.score) > reach && (low ? s.offLow : s.offHigh))} style={{ left: `${now}%` }} />
    </span>
  );
}
