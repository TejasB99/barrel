import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { ErrorNote, Skeleton, dimmed, period } from "@/ui";
import { cx } from "@/ui/cx";
import { FINEST, REGIONS, paddOf, partsOf, within, type FineRegion } from "../flat/regions";
import { loadStates, type Shape } from "../flat/shapes";
import { MEASURES, aboutOf, edgeTexts, isMeasure, readMeasure, type MeasureId } from "../measures";
import { MeasureSelect } from "./MeasureSelect";
import s from "./PlainMap.module.css";

/** Km of the map plane around the lower 48 states and the two insets. */
const VIEW = { x0: -3120, y0: -330, x1: 2360, y1: 3240 };
/** These need an answer of their own. The plain map shows what comes with the figures of the regions. */
const ELSEWHERE: MeasureId[] = ["tightness", "next", "scenario"];
const OFFERED = (Object.keys(MEASURES) as MeasureId[]).filter((id) => !ELSEWHERE.includes(id));

/** One outline for each region, with north up. Tenths of a km are finer than any screen. */
function outlines(states: readonly Shape[]): Record<FineRegion, string> {
  const at = ([x, y]: readonly [number, number]) => `${x.toFixed(1)} ${(-y).toFixed(1)}`;
  return Object.fromEntries(FINEST.map((code) => [code, states.filter((state) => state.region === code).flatMap(({ polygons }) => polygons.flat()).map((ring) => `M${ring.map(at).join("L")}Z`).join("")])) as Record<FineRegion, string>;
}

/**
 * The reporting regions with one measure, as a plain drawing. It takes the place of the map in a browser that has no
 * WebGL 2, with the same shapes, colours, figures and words. A click selects a region, as on the real map.
 */
export function PlainMap() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), at = useApp((a) => a.at), pointed = useApp((a) => a.hoverRegion), { selectRegion, hover } = useApp.getState();
  const [text, setMeasure] = useParam("measure", "normal"), id: MeasureId = isMeasure(text) && !ELSEWHERE.includes(text) ? text : "normal";
  const query = useApi("/api/regions", { product, at }), states = useQuery({ queryKey: ["geo", "states"], queryFn: loadStates, staleTime: Infinity });
  const shapes = useMemo(() => states.data && outlines(states.data), [states.data]), answer = query.data, shown = useMemo(() => (answer ? readMeasure(id, answer) : null), [answer, id]);
  if (query.error) return <ErrorNote error={query.error} onRetry={() => void query.refetch()} />;
  if (states.error) return <ErrorNote error={states.error} title="The outlines of the states did not load" onRetry={() => void states.refetch()} />;
  if (!shapes || !answer) return <Skeleton rows={8} />;

  const readingOf = (code: FineRegion) => shown?.regions[code] ?? shown?.regions[code.slice(0, 2)], codes = shown?.regions.P1 ? (["P1", "P2", "P3", "P4", "P5"] as const) : FINEST;
  const { scale } = shown ?? {}, title = shown?.title ?? MEASURES[id].name;
  return (
    <figure className={cx(s.plain, dimmed(query.isPlaceholderData))} aria-label={`${title} by region`}>
      <figcaption>
        <MeasureSelect value={id} product={answer.product} regions={answer} more={{}} only={OFFERED} onChange={setMeasure} />
        <span>{aboutOf(id, answer.product)}</span>
      </figcaption>
      <svg viewBox={`${VIEW.x0} ${-VIEW.y1} ${VIEW.x1 - VIEW.x0} ${VIEW.y1 - VIEW.y0}`} role="group">
        <defs><pattern id="plain-none" width={60} height={60} patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0V60" /></pattern></defs>
        {FINEST.map((code) => <path key={code} d={shapes[code]} fill={readingOf(code)?.color ?? "url(#plain-none)"} data-chosen={within(code, region) || undefined} data-lit={(pointed !== null && within(code, pointed)) || undefined} />)}
        {codes.map((code) => {
          const [x, y] = REGIONS[code].at, reading = shown?.regions[code], { name } = REGIONS[code], figure = reading?.text ?? "no data";
          return (
            <g key={code} role="button" tabIndex={0} aria-label={`${name}, ${paddOf(code)}: ${title}, ${figure}${reading?.detail ? `, ${reading.detail}` : ""}`} onClick={() => selectRegion(code)}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectRegion(code); } }} onPointerEnter={() => hover(code)} onPointerLeave={() => hover(null)} onFocus={() => hover(code)} onBlur={() => hover(null)}>
              {partsOf(code).map((part) => <path key={part} d={shapes[part]} />)}
              <text x={x} y={-y}><tspan x={x} dy={-60}>{name}</tspan><tspan x={x} dy={105}>{figure}</tspan>{reading?.detail && <tspan x={x} dy={75}>{reading.detail}</tspan>}</text>
            </g>
          );
        })}
      </svg>
      {scale && (
        <p>
          <span>{title}{scale.unit && `, ${scale.unit}`}</span><span>{scale.ends[0]}</span>
          {scale.colours.map((colour, i) => <i key={colour} style={{ background: colour }}>{i < scale.edges.length && <small>{edgeTexts(scale)[i]}</small>}</i>)}
          <span>{scale.ends[1]}</span>{shown?.period && <span>{period(shown.period, MEASURES[id].freq)}</span>}<span>Source: EIA</span>
        </p>
      )}
    </figure>
  );
}
