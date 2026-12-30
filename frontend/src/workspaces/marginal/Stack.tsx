import { useMemo, type ReactNode } from "react";
import { cx, num, Panel, tick, usePanelData, useSize, withUnit } from "@/ui";
import { nameFor, spotOn, widthOf, type Box } from "./curve";
import type { Result } from "./data";
import { allOf, scaleOf } from "./facts";
import s from "./stack.module.css";
import t from "./supply.module.css";

type Step = Result["supply"]["stack"][number] & { volume_kb: number };
/** Room for the costs at the left, and for the volumes below. */
const LEFT = 46, RIGHT = 14, TOP = 20, BOTTOM = 40;
/** The curve goes on to this many times the need at most, so that the need itself stays visible. */
const REACH = 40;

interface StackProps { answer: Result; stale: boolean; picked: string | undefined; tools?: ReactNode; onPick: (id: string) => void; onPoint: (id: string | null) => void }

const known = (r: Result) => r.supply.stack.filter((x): x is Step => x.volume_kb !== null);
/** The published price at the destination, where it is for the same grade. Another grade would make a wrong yardstick. */
const priceOf = ({ local }: Result) => (local?.is_here && local.buying_here_is_cheaper !== null ? local.price.value : null);

/** What a larger volume would cost: the ranked options in a row, each as wide as the volume that history supports. */
export function Stack({ answer: r, stale, picked, tools, onPick, onPoint }: StackProps) {
  const unknown = r.supply.stack.filter((x) => x.volume_kb === null).map((x) => x.source), price = priceOf(r), cheap = price === null ? null : known(r).reduce((sum, x) => (x.landed < price ? sum + x.volume_kb : sum), 0);
  return (
    <Panel title="Cost of a larger volume" unit="$/bbl" classes="SCENARIO" stale={stale} note={`${r.grade.name}, lifted over ${r.window_days} days`} tools={tools} source="public tariffs, freight studies and EIA"
      footer={<div className={t.notes}>
        {cheap !== null && <span>{cheap ? `${num(cheap, "kb")} kb` : "Nothing"} could land below the {r.destination.name} price.</span>}
        <span>Room on each route is history, not an offer. Ships on one route share its room.</span>
        {unknown.length > 0 && <span>Not in the curve, because nobody knows how much they can send: {[...new Set(unknown)].join(", ")}.</span>}
      </div>}>
      <Curve answer={r} picked={picked} onPick={onPick} onPoint={onPoint} />
    </Panel>
  );
}

function Curve({ answer: r, picked, onPick, onPoint }: Pick<StackProps, "answer" | "picked" | "onPick" | "onPoint">) {
  const [measure, { width, height }] = useSize<HTMLDivElement>(), to = r.destination.name, need = r.volume_kb, price = priceOf(r), steps = useMemo(() => known(r), [r]), total = steps.reduce((sum, x) => sum + x.volume_kb, 0);
  usePanelData(useMemo(() => (steps.length ? {
    name: `Cost of a larger volume, ${r.grade.name} to ${to}`, columns: [{ label: "Option" }, { label: "From", unit: "kb" }, { label: "Volume", unit: "kb" }, { label: "Landed", unit: "$/bbl" }], rows: () => steps.map((x) => [`${x.source}, ${x.route}`, x.from_kb, x.volume_kb, x.landed]),
  } : null), [steps, r, to]), "chart");
  if (!steps.length) return <div ref={measure} className={s.empty}>No option with a price and a known volume can do the job, so there is no curve. Type a price above to begin one.</div>;

  const most = Math.max(Math.min(total, need * REACH), need * 1.25), shown = steps.filter((x) => x.from_kb < most), plot = { w: Math.max(0, width - LEFT - RIGHT), h: Math.max(0, height - TOP - BOTTOM) };
  const up = scaleOf([...shown.map((x) => x.landed), ...(price === null ? [] : [price])], Math.max(2, Math.min(6, Math.floor(plot.h / 34))))!, along = scaleOf([0, most], Math.max(2, Math.floor(plot.w / 90)))!;
  const x = (kb: number) => LEFT + (Math.min(kb, most) / most) * plot.w, y = (cost: number) => TOP + (1 - up.at(cost)) * plot.h, foot = TOP + plot.h, isEnd = x(need) > width * 0.75, modes = new Map(allOf(r).map((o) => [o.id, o.mode]));
  /** Each step with its words. A name goes behind the line of the need, and the cost only where the step has room for both. */
  const drawn = shown.map((step) => {
    const x0 = x(step.from_kb), x1 = x(step.from_kb + step.volume_kb), at = y(step.landed), start = Math.max(x0, need > step.from_kb && x(need) < x1 - 60 ? x(need) : x0) + 6, text = nameFor({ ...step, mode: modes.get(step.option) ?? "" }, to, x1 - start - 4);
    return { step, x0, x1, at, start, text, line: at + 15 > foot - 2 ? at - 7 : at + 15, cost: text && x1 - start > widthOf(text) + 60 ? num(step.landed, "$/bbl") : "" };
  });
  const asked = `You need ${num(need, "kb")} kb${total < need ? `, history supports ${num(total, "kb")}` : ""}`, here = price === null ? "" : `Price in ${to} ${num(price, "$/bbl")}`;
  const words = drawn.flatMap(({ start, text, line, x1, cost }): Box[] => [...(text ? [{ x0: start, x1: start + widthOf(text), y0: line - 12, y1: line + 3 }] : []), ...(cost ? [{ x0: x1 - 5 - widthOf(cost), x1: x1 - 5, y0: line - 12, y1: line + 3 }] : [])])
    .concat({ x0: x(need) - (isEnd ? 5 + widthOf(asked) : 0), x1: x(need) + (isEnd ? 0 : 5 + widthOf(asked)), y0: TOP - 18, y1: TOP - 4 });
  const lines = drawn.flatMap(({ x0, x1, at }, i): Box[] => [{ x0, x1, y0: at - 2, y1: at + 2 }, ...(drawn[i + 1] ? [{ x0: x1 - 2, x1: x1 + 2, y0: Math.min(at, drawn[i + 1]!.at), y1: Math.max(at, drawn[i + 1]!.at) }] : [])]).concat({ x0: x(need) - 2, x1: x(need) + 2, y0: TOP, y1: foot });
  const spot = price === null ? null : spotOn({ x0: LEFT, x1: LEFT + plot.w, y: y(price) }, widthOf(here), words, lines, { y0: TOP - 12, y1: foot });
  return (
    <div ref={measure} className={s.curve}>
      {width > 0 && plot.h > 40 && (
        <svg width={width} height={height} role="group" aria-label={`Landed cost of a larger volume, ${r.grade.name} to ${to}`}>
          {up.ticks.map((v) => <g key={v}><path className={s.grid} d={`M${LEFT} ${y(v)}h${plot.w}`} /><text className={s.tick} x={LEFT - 7} y={y(v) + 4} textAnchor="end">{tick(v)}</text></g>)}
          {along.ticks.filter((v) => v >= 0 && x(v) < LEFT + plot.w - 90).map((v) => <text key={v} className={s.tick} x={x(v)} y={height - 7} textAnchor="middle">{num(v, "kb")}</text>)}
          <text className={s.tick} x={LEFT + plot.w} y={height - 7} textAnchor="end">thousand barrels</text>
          {price !== null && shown.map((step) => <rect key={step.option} className={step.landed < price ? s.gain : s.loss} x={x(step.from_kb)} y={Math.min(y(price), y(step.landed))} width={x(step.from_kb + step.volume_kb) - x(step.from_kb)} height={Math.abs(y(price) - y(step.landed))} />)}
          {price !== null && <path className={s.local} d={`M${LEFT} ${y(price)}h${plot.w}`} />}
          {drawn.map(({ step, x0, x1, at, start, text, line, cost }, i) => {
            const next = drawn[i + 1];
            return (
              <g key={step.option} className={cx(s.step, step.option === picked && s.on)} role="button" tabIndex={0} aria-pressed={step.option === picked} aria-label={`${step.source}, ${step.route}: ${withUnit(step.volume_kb, "kb")} at ${withUnit(step.landed, "$/bbl")}`}
                data-tip={`${step.source}, ${step.route}\n${withUnit(step.volume_kb, "kb")} at ${withUnit(step.landed, "$/bbl")}`} onClick={() => onPick(step.option)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(step.option); } }} onPointerEnter={() => onPoint(step.option)} onPointerLeave={() => onPoint(null)}>
                <rect className={s.hit} x={x0} y={TOP} width={Math.max(x1 - x0, 3)} height={plot.h} />
                <path d={`M${x0} ${at}H${x1}${next ? `V${next.at}` : ""}`} />
                {text && <text x={start} y={line}>{text}</text>}
                {cost && <text className={s.cost} x={x1 - 5} y={line} textAnchor="end">{cost}</text>}
              </g>
            );
          })}
          {spot && <text className={s.note} x={spot.x} y={spot.y} textAnchor={spot.anchor}>{here}</text>}
          <path className={s.mark} d={`M${x(need)} ${TOP - 4}V${foot}`} /><text className={s.note} x={x(need) + (isEnd ? -5 : 5)} y={TOP - 7} textAnchor={isEnd ? "end" : "start"}>{asked}</text>
        </svg>
      )}
    </div>
  );
}
