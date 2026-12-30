import type { CSSProperties } from "react";
import { cx, Legend, num, tick, withUnit, type LegendItem } from "@/ui";
import type { Option } from "./data";
import { GROUPS, segments, type Scale } from "./facts";
import s from "./supply.module.css";

const left = (scale: Scale, value: number) => `${(scale.at(value) * 100).toFixed(2)}%`;
const span = (scale: Scale, a: number, b: number): CSSProperties => ({ left: left(scale, Math.min(a, b)), width: `${(Math.abs(scale.at(b) - scale.at(a)) * 100).toFixed(2)}%` });

/** The scale of the bars, in the head of their column. In a narrow column `only` names the one mark that has room. */
export const Axis = ({ scale, only }: { scale: Scale; only?: number }) => (
  <span className={s.axis} aria-hidden="true">{scale.ticks.filter((t) => scale.at(t) > 0.03 && scale.at(t) < 0.97 && (only === undefined || t === only)).map((t) => <i key={t} style={{ left: left(scale, t) }}>{tick(t)}</i>)}</span>
);

/** One option on the shared scale: from the price at the origin to the landed cost, with the range that the costs allow and the price at the destination. */
export function Bar({ option: o, scale, here }: { option: Option; scale: Scale; here: number | null }) {
  const start = o.origin_price.value, end = o.landed.value;
  if (start === null || end === null) return null;
  const parts = segments(o, start), words = [`Price at the origin ${num(start, "$/bbl")}`, ...parts.map((p) => `${p.label} ${num(p.value, "$/bbl")}`), `Landed ${withUnit(end, "$/bbl")}`, ...(o.landed_low !== null && o.landed_high !== null ? [`Range ${num(o.landed_low, "$/bbl")} to ${num(o.landed_high, "$/bbl")}`] : [])].join("\n");
  return (
    <span className={s.bar} role="img" aria-label={words.replaceAll("\n", ". ")} data-tip={words}>
      {scale.ticks.map((t) => <i key={t} className={s.grid} style={{ left: left(scale, t) }} />)}
      {here !== null && <i className={s.here} style={{ left: left(scale, here) }} />}
      {parts.map((p) => <i key={p.id} className={cx(s.part, p.value < 0 && s.less)} style={{ ...span(scale, p.from, p.to), "--part": `var(${p.colour})` } as CSSProperties} />)}
      {o.landed_low !== null && o.landed_high !== null && <i className={s.range} style={span(scale, o.landed_low, o.landed_high)} />}
      <i className={s.end} style={{ left: left(scale, end) }} />
    </span>
  );
}

/** One change on a scale that all rows share. More goes to the right of zero, less to the left. */
export const Shift = ({ value, scale }: { value: number; scale: Scale }) => (
  <span className={s.bar} aria-hidden="true">
    {scale.ticks.map((t) => <i key={t} className={cx(s.grid, t === 0 && s.zero)} style={{ left: left(scale, t) }} />)}
    <i className={cx(s.shift, value < 0 && s.fewer)} style={span(scale, 0, value)} />
  </span>
);

/** What the marks in the bars mean. Groups that no option has are left out. */
export function BarKey({ options, price }: { options: readonly Option[]; price: string | null }) {
  const has = new Set(options.flatMap((o) => o.parts.filter((p) => Math.abs(p.value) >= 0.005).map((p) => p.part)));
  const items: LegendItem[] = GROUPS.filter((g) => g.parts.some((p) => has.has(p))).map(({ id, label, colour }) => ({ id, label, colour, mark: "square" }));
  return (
    <div className={s.key}>
      <span>Each bar runs from the price at the origin to the landed cost.</span>
      <Legend items={items} />
      <span className={s.mark}><i className={s.rangeMark} />Range</span>
      {price && <span className={s.mark}><i className={s.hereMark} />{price}</span>}
    </div>
  );
}
