import { Fragment, useMemo, useRef, type KeyboardEvent } from "react";
import type { Schema } from "@/api/client";
import type { Vocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { Button, cx, day, delta, inSentence, NOT_AVAILABLE, num, Panel, Sparkline, TextButton, useSize, type PanelData } from "@/ui";
import { inkOn } from "@/ui/colour";
import { Notes, Register, type Request } from "./bits";
import type { Board, Market } from "./data";
import { BAND_COLOUR, bandEdges, PART_NAMES } from "./facts";
import s from "./signals.module.css";

type Cell = Board["cells"][number];
interface Props { board: Board; history: Request & { data: Schema<"TightnessHistory"> | undefined }; vocab: Vocab; selected: Market; stale: boolean; /** The user changed the weights. */ own: boolean }

const NAMES = 118, HEADER = 24;
/** From this size on, a cell also names the part that counts most in its market. */
const ROOM = { width: 120, height: 78 };
/** How many markets at each end of the scale are named. The rest are in the matrix. */
const NAMED = 4;

/**
 * Every market at once. The colour is the band and the figure is the score. The line is the last year on one scale from
 * 0 to 100, and the bar at its end shows where the score could be with other weights.
 */
export function Matrix({ board, history: { data: history, ...lastYear }, vocab, selected, stale, own }: Props) {
  const hovered = useApp((a) => a.hoverRegion), { hover, set } = useApp.getState();
  const [measure, size] = useSize<HTMLDivElement>(), grid = useRef<HTMLDivElement>(null);
  const cells = useMemo(() => new Map(board.cells.map((c) => [`${c.product}|${c.region}`, c])), [board]);
  const lines = useMemo(() => new Map(history?.tracks.map((t) => [`${t.product}|${t.region}`, cutAt(history.dates, t.scores, board.at)])), [history, board.at]);
  const name = (region: string) => vocab.region(region)?.short ?? region, product = (id: string) => vocab.product(id)?.short ?? id;

  const data = useMemo((): PanelData => ({
    name: `Tightness score, week ending ${day(board.at)}`,
    columns: [{ label: "Region" }, { label: "Product" }, { label: "Score", unit: "0 to 100" }, { label: "Band" }, { label: "Change on the week" }, { label: "Change over four weeks" }, { label: "Low with other weights" }, { label: "High with other weights" }, { label: "Tighter than", unit: "% of weeks" }, { label: "Largest part" }, { label: "Points of that part" }, { label: "Weights with data", unit: "%" }],
    rows: () => board.regions.flatMap((r) => board.products.flatMap((p) => { const c = cells.get(`${p}|${r}`); return c ? [[name(r), product(p), c.score, c.band_label, c.change_1w, c.change_4w, c.low, c.high, c.percentile, c.lead_label, c.lead_points, c.coverage]] : []; })),
  }), [board, cells, vocab]);                                      // eslint-disable-line react-hooks/exhaustive-deps

  const width = (size.width - NAMES) / board.products.length, height = (size.height - HEADER) / board.regions.length;
  const roomy = width >= ROOM.width && height >= ROOM.height;
  const covered = board.regions.map((r) => Math.max(0, ...board.products.map((p) => cells.get(`${p}|${r}`)?.coverage ?? 0)));
  /** New England, Central Atlantic and Lower Atlantic. Below PADD level EIA publishes weekly stocks and nothing else. */
  const below = board.regions.map((r) => { const parent = vocab.region(r)?.parent; return !!parent && parent !== "US"; });
  const row = Math.max(0, board.regions.indexOf(selected.region)), column = Math.max(0, board.products.indexOf(selected.product));
  /** The arrow keys move between cells. Enter or a click chooses one. */
  const move = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] }[e.key], from = (e.target as HTMLElement).dataset.cell?.split(",").map(Number);
    if (!step || !from) return;
    e.preventDefault();
    const [r, c] = [Math.min(board.regions.length - 1, Math.max(0, from[0]! + step[0]!)), Math.min(board.products.length - 1, Math.max(0, from[1]! + step[1]!))];
    grid.current?.querySelector<HTMLElement>(`[data-cell="${r},${c}"]`)?.focus();
  };

  return (
    <Panel className={s.long} title="Tightness by region and product" unit="0 is loose, 100 is tight" classes="DERIVED" note={own ? "with your weights" : undefined} stale={stale} source="EIA" date={`Week ending ${day(board.at)}`} footer={<Notes><span>{board.limitations[0]}</span></Notes>}>
      <Register data={data} />
      <p className={s.answer}>
        {[board.bands.at(-1)!, board.bands[0]!].map((band, loose) => {
          const found = board.cells.filter((c) => c.band === band.id), order = loose ? found.reverse() : found, rest = order.length - NAMED;
          if (!order.length) return <Fragment key={band.id}>No market is {band.label.toLowerCase()}. </Fragment>;
          return (
            <Fragment key={band.id}>
              {order.slice(0, NAMED).map((c, i) => <Fragment key={`${c.product}|${c.region}`}>{i > 0 && ", "}<span className={s.market}>{i === 0 && <b>{band.label}: </b>}<TextButton onClick={() => set({ product: c.product, region: c.region })}>{name(c.region)} {inSentence(product(c.product))}</TextButton> {num(c.score, "", 0)}</span></Fragment>)}{rest > 0 && ` and ${num(rest, "", 0)} more`}.{" "}
            </Fragment>
          );
        })}
      </p>
      <ul className={s.bands} aria-label="Bands of the score">
        {bandEdges(board.bands).map((b) => <li key={b.id} style={{ background: `var(${BAND_COLOUR[b.id]})`, color: `var(${inkOn(BAND_COLOUR[b.id]!)})` }}><span>{num(b.lower, "", 0)}</span>{b.label}</li>)}
      </ul>
      <p className={s.key}>Large figure: the score. Small figure: its change on the week. {lastYear.error ? <>The lines of the last year could not be loaded. <Button small quiet onClick={() => void lastYear.refetch()}>Try again</Button></> : `${roomy ? "Below them: the part that counts most, with its points. " : ""}Line: the last year. Bar at its end: the score with 9 in 10 other sets of weights.`}</p>
      <div ref={measure} className={s.matrixRoom}>
        <div ref={grid} role="grid" aria-label={`Tightness score, week ending ${day(board.at)}`} className={s.matrix} onKeyDown={move} onPointerLeave={() => hover(null)}
          style={{ gridTemplateColumns: `${NAMES}px repeat(${board.products.length}, minmax(64px, 1fr))`, gridTemplateRows: `${HEADER}px repeat(${board.regions.length}, minmax(38px, 1fr))` }}>
          <div role="row" className={s.matrixRow}><span role="columnheader" className={s.corner}><span className="sr">Region</span></span>{board.products.map((p) => <span key={p} role="columnheader" className={cx(s.product, p === selected.product && s.here)}>{product(p)}</span>)}</div>
          {board.regions.map((r, y) => (
            <div key={r} role="row" className={s.matrixRow} onPointerEnter={() => hover(r)}>
              <span role="rowheader" className={cx(s.region, below[y] && s.inside, r === selected.region && s.here, r === hovered && s.pointed)}><span>{name(r)}{covered[y]! < 99.5 && <small data-tip={below[y] ? `EIA publishes only stocks here each week. The score rests on inventories and their four-week change, which carry ${num(covered[y], "", 0)}% of the weights.` : "The other parts have no data or too few earlier years to compare with."}>{below[y] ? "Stocks only" : `${num(covered[y], "", 0)}% of weights`}</small>}</span></span>
              {board.products.map((p, x) => {
                // Too few of the weights may have data here. Then there is no score, as in a market that EIA does not cover.
                const known = cells.get(`${p}|${r}`), c = known?.score === null ? undefined : known, chosen = p === selected.product && r === selected.region;
                return (
                  <button key={p} type="button" role="gridcell" data-cell={`${y},${x}`} tabIndex={y === row && x === column ? 0 : -1} aria-selected={chosen} aria-label={c ? sentence(c, name(r), product(p)) : `${name(r)}, ${inSentence(product(p))}: no score`}
                    className={cx(s.cell, chosen && s.chosen, !c && s.blank)} data-tip={c ? tipOf(c, name(r), product(p)) : known ? `Not enough data for a score. The figures that EIA publishes here carry ${num(known.coverage, "", 0)}% of the weights.` : `EIA publishes no weekly ${inSentence(product(p))} stocks for ${name(r)}.`}
                    style={c?.band ? { background: `var(${BAND_COLOUR[c.band]})`, color: `var(${inkOn(BAND_COLOUR[c.band]!)})` } : undefined} onClick={() => set({ product: p, region: r })}>
                    {c ? <Reading cell={c} line={lines.get(`${p}|${r}`)} width={width} height={height} roomy={roomy} /> : NOT_AVAILABLE}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </Panel>
  );
}

function Reading({ cell: c, line, width, height, roomy }: { cell: Cell; line: (number | null)[] | undefined; width: number; height: number; roomy: boolean }) {
  const room = height - (roomy ? 48 : 32), ink = c.band ? inkOn(BAND_COLOUR[c.band]!) : "--ink-1", y = (v: number) => 2 + (1 - v / 100) * (room - 4);
  return (
    <>
      <span className={s.score}><b>{num(c.score, "", 0)}</b><small>{delta(c.change_1w, "", 0)}</small></span>
      {roomy && c.lead && <span className={s.lead}><span>{PART_NAMES[c.lead]}</span><span>{delta(c.lead_points, "", 0)}</span></span>}
      {line && room >= 14 && width > 60 && (
        <span className={s.year} aria-hidden="true">
          <Sparkline label="" values={line} width={width - 26} height={room} colour={ink} scale={[0, 100]} />
          {c.low !== null && c.high !== null && <svg width={7} height={room}><path d={`M3.5 ${y(c.high)}V${y(c.low)}M1 ${y(c.high)}h5M1 ${y(c.low)}h5`} stroke="currentColor" fill="none" /></svg>}
        </span>
      )}
    </>
  );
}

/** The last 52 weeks up to the week on screen. */
function cutAt(dates: string[], scores: (number | null)[], at: string): (number | null)[] {
  const end = dates.findLastIndex((d) => d <= at) + 1;
  return scores.slice(Math.max(0, end - 53), end);
}

const sentence = (c: Cell, region: string, product: string) => `${region}, ${inSentence(product)}: ${num(c.score, "", 0)}, ${c.band_label.toLowerCase()}. ${delta(c.change_1w, "", 0)} on the week.`;
const tipOf = (c: Cell, region: string, product: string) => [
  `${product}, ${region}: ${num(c.score, "", 0)}, ${c.band_label.toLowerCase()}`,
  `${delta(c.change_1w, "", 1)} on the week, ${delta(c.change_4w, "", 1)} over four weeks`,
  c.low !== null && c.high !== null && `${num(c.low, "", 0)} to ${num(c.high, "", 0)} with 9 in 10 other sets of weights`,
  c.percentile !== null && `Tighter than ${num(c.percentile, "", 0)}% of weeks since 2010`,
  c.lead_label && `Largest part: ${inSentence(c.lead_label)}, ${delta(c.lead_points, "", 1)} points`,
  c.coverage !== null && c.coverage < 99.5 && `Rests on ${num(c.coverage, "", 0)}% of the weights. EIA does not publish the other parts here.`,
].filter(Boolean).join("\n");
