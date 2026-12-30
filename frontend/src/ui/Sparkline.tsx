import { useId } from "react";
import type { Token } from "./colour";

interface SparklineProps {
  values: (number | null | undefined)[];
  /** Read aloud: what the line shows and how it ends. */
  label: string;
  width?: number;
  height?: number;
  colour?: Token;
  /** A level to compare with, such as the five-year average. Drawn as a thin grey line. */
  reference?: number | null;
  /** A second line to compare with, one value for each of `values`, such as an expected path. Drawn thin and dashed. */
  against?: (number | null | undefined)[];
  /** Limits that several sparklines share, such as 0 to 100 for a score. Left out, each line fills its own height. */
  scale?: [low: number, high: number];
}

/** The shape of a series in the space of a word. No axes, so put the figure beside it. Gaps stay gaps. */
export function Sparkline({ values, label, width = 72, height = 16, colour = "--current", reference, against, scale }: SparklineProps) {
  const id = useId();
  const isKnown = (v: number | null | undefined): v is number => typeof v === "number" && Number.isFinite(v), known = values.filter(isKnown);
  if (known.length < 2) return null;
  const range = [...known, ...(against ?? []).filter(isKnown), ...(isKnown(reference) ? [reference] : [])];
  const [lo, hi] = scale ?? [Math.min(...range), Math.max(...range)], pad = 2;
  const x = (i: number) => pad + (i / (values.length - 1)) * (width - pad * 2 - 1), y = (v: number) => (hi === lo ? height / 2 : height - pad - ((v - lo) / (hi - lo)) * (height - pad * 2));
  const draw = (line: (number | null | undefined)[]) => line.map((v, i) => (isKnown(v) ? `${isKnown(line[i - 1]) ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}` : "")).join("");
  const end = values.findLastIndex(isKnown), last = [x(end), y(values[end]!)] as const;
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={id} style={{ display: "inline-block", verticalAlign: "middle" }}>
      <title id={id}>{label}</title>
      {typeof reference === "number" && <path d={`M0 ${y(reference).toFixed(1)}H${width}`} stroke="var(--ink-3)" strokeWidth={1} strokeDasharray="2 2" fill="none" />}
      {against && <path d={draw(against)} stroke="var(--ink-2)" strokeWidth={1} strokeDasharray="2.5 2" fill="none" />}
      <path d={draw(values)} stroke={`var(${colour})`} strokeWidth={1.25} strokeLinejoin="round" fill="none" />
      <circle cx={last[0]} cy={last[1]} r={1.75} fill={`var(${colour})`} />
    </svg>
  );
}
