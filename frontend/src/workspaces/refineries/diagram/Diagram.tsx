import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { cx, Delta, delta, num, Num, useSize } from "@/ui";
import type { Result } from "../data";
import { layOut, smallest, volumeOf, type Volumes } from "./layout";
import { nameOf, productName, SHORT } from "./names";
import { numbersOf, Painter, type Load, type Widths } from "./painter";
import { CUTS, FEED, INLETS, JUNCTIONS, LAST, LINKS, PIPES, POOL, PRODUCTS, UNITS, type Pipe } from "./plan";
import s from "./diagram.module.css";

interface DiagramProps {
  result: Result;
  /** The unit, tank or product whose details are open. */
  selected: string | null;
  onSelect: (place: string) => void;
  /** Stop a unit, or start it again. */
  onSwitch: (unit: string, on: boolean) => void;
}

/** Room for the crude line at the largest run that the model allows, 120% of capacity, as a share of the height. */
const CRUDE_SHARE = 0.15, MOST_RUN = 1.2;
const HEAD = 24, SUM = 26;
const WIDE = 372, SLIM = 236;
const BOXES = [...UNITS, POOL, ...JUNCTIONS], FEEDS = [FEED];
/** The order in which the arrow keys walk through the boxes: with the oil. */
const WALK: string[] = ["CDU", "VDU", "COKER", POOL, "HDT_GASOIL", "FCC", "HCU", "ISOM", "HDT_NAPHTHA", "HDT_KERO", "HDT_DIESEL", "REFORMER", "ALKY", "GAS"];
/** The colour of each product's mark. Gasoline, jet fuel, diesel and fuel oil have the colour that they have on every screen. */
const MARK: Record<string, string> = { GASOLINE: "gasoline", LPG: "light", PETCHEM_NAPHTHA: "naphtha", JET: "jet", DISTILLATE: "distillate", GASOIL_SALES: "gasoil", RESID: "residue", ASPHALT: "residue", COKE: "coke", OTHER: "coke" };

/**
 * How crude becomes products. Pipes are as wide as the volume that runs through them, boxes show how full each unit is,
 * and the pipes end in the rows of the product table. What the usual run would send through a pipe stays visible behind it.
 */
export const Diagram = memo(function Diagram({ result, selected, onSelect, onSwitch }: DiagramProps) {
  const [measure, size] = useSize<HTMLDivElement>(), svg = useRef<SVGSVGElement>(null), painter = useRef<Painter | null>(null), [over, setOver] = useState<{ pipe: Pipe; x: number; y: number } | null>(null);
  const usual = useMemo<Volumes>(() => new Map(result.streams.map((x) => [x.id, x.base_kbd])), [result]), now = useMemo<Volumes>(() => new Map(result.streams.map((x) => [x.id, x.kbd])), [result]);
  const isWide = size.width >= smallest.width + WIDE, table = isWide ? WIDE : SLIM, width = Math.max(smallest.width, size.width - table), height = Math.max(smallest.height, size.height), row = (height - HEAD - SUM) / PRODUCTS.length;
  const scale = (height * CRUDE_SHARE) / (result.plant.capacity.value! * MOST_RUN);

  const numbers = useMemo(() => {
    const widths = new Map([...PIPES, ...LINKS, ...INLETS, FEED].map((p): [string, Widths] => [p.id, { usual: volumeOf(p, usual) * scale, now: volumeOf(p, now) * scale }]));
    const load = (id: string): Load | null => { const u = result.units.find((x) => x.id === id); return u?.exists ? { now: (u.load_pct ?? 0) / 100, usual: (u.base_load_pct ?? 0) / 100, open: u.running_pct / 100 } : null; };
    const drawing = layOut(usual, now, { width, height, scale, rows: PRODUCTS.map((_, i) => HEAD + (i + 0.5) * row) });
    return numbersOf(drawing, (id) => widths.get(id)!, load);
  }, [result, usual, now, width, height, scale, row]);

  // Another plant or another size is another picture. Only a change of settings moves the one on screen.
  const frame = `${result.plant.id} ${width} ${height}`, drawn = useRef("");
  useLayoutEffect(() => {
    if (!svg.current || !size.width) return;
    painter.current ??= new Painter(svg.current);
    painter.current.show(numbers, drawn.current !== frame);
    drawn.current = frame;
  }, [numbers, frame, size.width]);
  useEffect(() => () => painter.current?.stop(), []);

  const [walker, setWalker] = useState("CDU"), isKept = selected !== null && WALK.includes(selected), units = useMemo(() => new Map(result.units.map((u) => [u.id, u])), [result]);
  const walk = useCallback((id: string, step: number) => { const next = WALK[(WALK.indexOf(id) + step + WALK.length) % WALK.length]!; setWalker(next); svg.current?.querySelector<SVGGElement>(`[data-key="box/${next}"]`)?.focus(); }, []);
  const point = useCallback((pipe: Pipe | null, e: PointerEvent) => { if (!pipe) return setOver(null); const box = e.currentTarget.closest("[data-flow]")!.getBoundingClientRect(); setOver({ pipe, x: e.clientX - box.left, y: e.clientY - box.top }); }, []);
  const changed = result.data_class === "SCENARIO", lines = { over: over?.pipe ?? null, selected, onPoint: point, onSelect };
  return (
    <div ref={measure} className={s.flow} data-flow>
      <div className={s.canvas} style={{ width: width + table, height }}>
        <svg ref={svg} width={width} height={height} className={cx(s.svg, over && s.focus)} role="group" aria-label={`Flow through ${result.plant.name}. The arrow keys walk from unit to unit, Enter opens a unit, Space stops it or starts it again.`}>
          <Pipes kind="feed" list={FEEDS} {...lines} />
          <text data-key="feed-label" className={s.small} x={5}>Crude</text><text data-key="feed-size" className={s.value} x={5}>{num(result.crude_kbd, "kb/d")}</text>
          <Pipes kind="pipe" list={PIPES} {...lines} /><Pipes kind="link" list={LINKS} {...lines} /><Pipes kind="inlet" list={INLETS} {...lines} />
          {BOXES.map((id) => {
            const u = units.get(id), exists = id === POOL || (JUNCTIONS as readonly string[]).includes(id) || !!u?.exists, on = !u || u.running_pct > 0;
            return <Box key={id} id={id} name={nameOf(result, id)} load={!u ? "" : !u.exists ? "not here" : !on ? "stopped" : u.bottleneck ? `${num(u.load_pct, "%", 0)}%` : `${num(u.load_pct, "%")}%`} isUnit={!!u?.exists} exists={exists} on={on} full={!!u && u.bottleneck && on}
              chosen={selected === id} isStop={(isKept ? selected : walker) === id} onSelect={onSelect} onSwitch={onSwitch} onWalk={walk} onReach={setWalker} />;
          })}
          {CUTS.map((c) => <g key={c.id} data-key={`cut/${c.id}`}><text className={s.cut} dy={4}>{c.name}</text></g>)}
        </svg>
        <table className={s.products} style={{ width: table }} aria-label="Products in the usual run and now">
          <thead><tr style={{ height: HEAD }}><th scope="col">Product</th>{isWide && <th scope="col">Usual</th>}<th scope="col">Now</th><th scope="col">Change</th>{isWide && <th scope="col" data-tip="Now, in percent of the crude that the plant runs">Yield, %</th>}</tr></thead>
          <tbody>
            {PRODUCTS.map((id) => {
              const p = result.products.find((x) => x.id === id);
              return p && (
                <tr key={id} style={{ height: row }} className={cx(selected === id && s.picked)} onClick={() => onSelect(id)}>
                  <th scope="row"><button type="button" aria-pressed={selected === id} data-tip={id === "LPG" ? p.name : undefined} data-tip-cut={p.name}><i className={cx(s.mark, s[MARK[id]!])} />{productName(id, p.name)}</button></th>
                  {isWide && <td>{num(p.base_kbd, "kb/d")}</td>}<td className={s.now}>{num(p.kbd, "kb/d")}</td><td>{changed ? <Delta value={p.change_kbd} unit="kb/d" tip={p.change_pct === null ? undefined : `${delta(p.change_pct, "%")}%`} /> : <span className={s.none}>{"\u2013"}</span>}</td>{isWide && <td className={s.quiet}>{num(p.pct_of_crude, "%")}</td>}
                </tr>
              );
            })}
          </tbody>
          <tfoot><tr style={{ height: SUM }}><th scope="row">All products</th>{isWide && <td>{num(result.total.base_kbd, "kb/d")}</td>}<td className={s.now}><Num value={result.total.kbd} unit="kb/d" /></td><td>{changed ? <Delta value={result.total.change_kbd} unit="kb/d" /> : <span className={s.none}>{"\u2013"}</span>}</td>{isWide && <td className={s.quiet}>{num(result.total.pct_of_crude, "%")}</td>}</tr></tfoot>
        </table>
        {over && <PipeCard result={result} pipe={over.pipe} x={over.x} y={over.y} width={width + table} height={height} />}
      </div>
    </div>
  );
});

interface PipesProps { kind: string; list: readonly Pipe[]; /** The pipe under the pointer. */ over: Pipe | null; selected: string | null; onPoint: (pipe: Pipe | null, e: PointerEvent) => void; onSelect: (place: string) => void }
/** Pipes without their widths and places, which belong to the painter. So nothing here is drawn again while a slider moves. */
const Pipes = memo(function Pipes({ kind, list, over, selected, onPoint, onSelect }: PipesProps) {
  return list.map((p) => (
    <g key={p.id} data-key={`${kind}/${p.id}`} className={cx(s.pipe, s[p.colour], over === p && s.over, selected !== null && (p.from === selected || p.to === selected) && s.near)}
      onPointerMove={(e) => onPoint(p, e)} onPointerLeave={(e) => onPoint(null, e)} onClick={() => onSelect(p.end === LAST || p.from === "MARKET" ? p.to : p.from === "CRUDE" ? "CDU" : p.from)}>
      <path className={s.casing} /><path className={s.ghost} /><path className={s.more} /><path className={s.body} /><path className={s.hit} />{kind === "inlet" && <circle className={s.source} r={2.5} />}
    </g>
  ));
});

interface BoxProps {
  id: string; name: string;
  /** The load in words. */
  load: string;
  /** It has a load and a switch. The tanks and the gas plant have none. */
  isUnit: boolean;
  exists: boolean; on: boolean; full: boolean; chosen: boolean;
  /** The Tab key stops here. */
  isStop: boolean;
  onSelect: (id: string) => void; onSwitch: (id: string, on: boolean) => void; onWalk: (id: string, step: number) => void; onReach: (id: string) => void;
}
/** One box of the picture. The painter puts it in its place and draws its bar. */
const Box = memo(function Box({ id, name, load, isUnit, exists, on, full, chosen, isStop, onSelect, onSwitch, onWalk, onReach }: BoxProps) {
  const key = (e: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (step) onWalk(id, step); else if (e.key === "Enter") onSelect(id); else if (e.key === " " && isUnit) onSwitch(id, !on); else return;
    e.preventDefault();
  };
  return (
    <g data-key={`box/${id}`} className={cx(s.box, id === POOL && s.pool, !exists && s.missing, !on && exists && s.stopped, chosen && s.chosen)} role="button" tabIndex={isStop ? 0 : -1} aria-pressed={chosen}
      aria-label={`${name}${load && `, ${full ? "full at " : ""}${load}${isUnit && on ? " of capacity" : ""}`}`} onFocus={() => onReach(id)} onClick={() => onSelect(id)} onKeyDown={key}>
      <rect data-part="frame" className={s.frame} rx={2} />
      {id === POOL ? <text data-part="tank" className={s.tank} x={5}>{SHORT[id]}</text> : <text className={s.name} x={7} y={id === "GAS" ? 16 : 14}>{SHORT[id]}</text>}
      {load && <text data-part="load" className={s.load}>{full && <tspan className={s.full}>Full at </tspan>}{load}</text>}
      {isUnit && (
        <>
          <g data-part="bar" className={s.bar}><rect data-part="track" className={s.track} x={7} height={3} /><rect data-part="fill" className={cx(s.fill, full && s.brim)} x={7} height={3} /><rect data-part="shut" className={s.shut} height={3} /><rect data-part="mark" className={s.usual} y={-1.5} width={1} height={6} /></g>
          <g data-part="switch" className={cx(s.switch, !on && s.off)} data-tip={on ? "Stop this unit (Space)" : "Start it again (Space)"} onClick={(e) => { e.stopPropagation(); onSwitch(id, !on); }}><rect className={s.reach} x={-5} y={-5} width={30} height={20} /><rect className={s.slot} width={19} height={10} rx={2} /><rect className={s.knob} x={on ? 10.5 : 1.5} y={1.5} width={7} height={7} rx={1} /></g>
        </>
      )}
      <rect data-part="ring" className={s.ring} rx={2} />
    </g>
  );
});

/** What runs through the pipe under the pointer. */
function PipeCard({ result, pipe, x, y, width, height }: { result: Result; pipe: Pipe; x: number; y: number; width: number; height: number }) {
  const found = pipe.streams.flatMap((id) => result.streams.find((v) => v.id === id) ?? []).filter((v) => v.kbd > 0.04 || v.base_kbd > 0.04), sum = (k: "kbd" | "base_kbd") => found.reduce((a, v) => a + v[k], 0), now = sum("kbd"), usual = sum("base_kbd");
  // The gasoil tank takes the same oil from three places. One line for each material is enough there.
  const names = new Map<string, number>();
  for (const v of found) names.set(v.name, (names.get(v.name) ?? 0) + v.kbd);
  const moved = Math.abs(now - usual) >= 0.05;
  return (
    <div className={s.card} style={{ left: Math.min(x + 14, width - 236), ...(y > height / 2 ? { bottom: height - y + 12 } : { top: y + 16 }) }} aria-hidden="true">
      <b>{[...names.keys()].join(" and ")}</b>
      <p>{nameOf(result, pipe.from)} to {nameOf(result, pipe.to).toLowerCase()}</p>
      <dl><dt>Now</dt><dd>{num(now, "kb/d")} kb/d</dd>{moved && <><dt>Usual run</dt><dd>{num(usual, "kb/d")} kb/d</dd><dt>Change</dt><dd>{delta(now - usual, "kb/d")} kb/d</dd></>}{names.size > 1 && [...names].map(([name, v]) => [<dt key={name}>{name}</dt>, <dd key={`${name} v`}>{num(v, "kb/d")} kb/d</dd>])}<dt>Share of the crude run</dt><dd>{num((100 * now) / result.crude_kbd, "%")}%</dd></dl>
    </div>
  );
}

/** The mark of a product, for the other tabs of this screen. */
export const ProductMark = ({ id }: { id: string }) => <i className={cx(s.mark, s[MARK[id] ?? "coke"])} />;
