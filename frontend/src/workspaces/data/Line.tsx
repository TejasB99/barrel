import { useMemo, useState, type PointerEvent } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { BarChart, LineChart } from "@/charts";
import { Button, ErrorNote, inSentence, Legend, num, Panel, period, Skeleton, useSize } from "@/ui";
import { cellId, inWords, longest, since, tiles, type Cell, type Tile } from "./facts";
import { Out } from "./parts";
import s from "./coverage.module.css";

const LEFT = 28, TOP = 15;
/** Room for the words under the tiles, and the least that the chart of the figures needs. */
const WORDS = 22, CHART = 140;
/** The highest a tile gets, and the lowest at which it gives up room to the chart under it. */
const TILE = { M: [20, 11], W: [5, 3] } as const;
/** So many gaps fit in the words beside the chart. Only a line with more of them needs a calendar. */
const LISTED = 4;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** One line of the matrix. With many gaps, every month or week has its place, so a blank that comes back each summer shows as a stripe. */
export function Line({ cell, data, onSelect }: { cell: Cell; data: Schema<"Coverage">; onSelect: (c: Cell) => void }) {
  const vocab = useVocab(), { freq, latest, cells, products } = data, unit = freq === "M" ? "month" : "week", gone = cell.status === "none";
  const product = products.length > 1 ? `, ${inSentence(vocab.product(cell.product)?.name ?? cell.product)}` : "";
  const gaps = longest(cell, freq, LISTED), more = (cell.gaps?.length ?? 0) - gaps.length;
  return (
    <Panel title={`${cell.component_name}${product}, ${vocab.region(cell.region)?.name ?? cell.region}`} classes={gone ? [] : "REPORTED"} note={gone ? "not published" : inWords(cell, freq)} source="EIA" date={gone ? undefined : `${period(cell.start!, freq)} to ${period(cell.end!, freq)}`} hideFooter
      tools={cell.ref && <Button small onClick={() => useApp.getState().explain(cell.ref!)}>{`Open the figure for ${period(cell.end!, freq)}`}</Button>}>
      {gone ? <Gone cell={cell} cells={cells} onSelect={onSelect} /> : (
        <div className={s.line}>
          <Years cell={cell} freq={freq} latest={latest} />
          <div className={s.story}>
            <dl>
              <dt>Figures</dt><dd>{num(cell.observations, "", 0)} {unit}s{cell.zeros > 0 && `, ${num(cell.zeros, "", 0)} of them zero`}</dd>
              <dt>Blank</dt><dd>{cell.missing ? `${num(cell.missing, "", 0)} ${unit}${cell.missing === 1 ? "" : "s"}` : "none"}</dd>
              {gaps.length > 0 && <><dt>{more > 0 ? "Longest" : "Which"}</dt><dd>{gaps.map((g) => <span key={g}>{g}</span>)}{more > 0 && <span className={s.quiet}>and {num(more, "", 0)} more</span>}</dd></>}
              {cell.silent > 0 && <><dt>Since then</dt><dd>{num(cell.silent, "", 0)} {unit}{cell.silent === 1 ? "" : "s"} without a figure</dd></>}
              {cell.key && <><dt>Series</dt><dd><code>{cell.key}</code></dd></>}
            </dl>
            {cell.reason && <p>{cell.reason}</p>}
            {cell.changes.map((x) => <p key={x.date}><b>{since(x.date, freq)}: {inSentence(x.label)}.</b> {x.what} <span data-tip={x.source}><Out href={x.url}>EIA</Out></span></p>)}
          </div>
        </div>
      )}
    </Panel>
  );
}

/** Why there is no figure, and what EIA publishes instead: the same line for the US, and the lines of a region that has only a few. */
function Gone({ cell, cells, onSelect }: { cell: Cell; cells: Cell[]; onSelect: (c: Cell) => void }) {
  const vocab = useVocab(), us = cells.find((c) => c.product === cell.product && c.component === cell.component && c.region === "US" && c.status !== "none"), here = cells.filter((c) => c.region === cell.region && c.status !== "none");
  return (
    <div className={s.gone}>
      <p>{cell.reason}</p>
      <div>
        {us && cell.region !== "US" && <Button small onClick={() => onSelect(us)}>Show the line for the United States</Button>}
        {here.length < 4 && here.map((c) => <Button key={cellId(c)} small onClick={() => onSelect(c)}>{`Show ${inSentence(c.component_name)} for ${vocab.region(c.region)?.short ?? c.region}`}</Button>)}
      </div>
    </div>
  );
}

/** The figures themselves. A blank month has no bar, so nothing is drawn across a hole. A month in which nothing moved has a mark on the axis. */
function Values({ cell, freq, all }: { cell: Cell; freq: string; all: Tile[] }) {
  const query = useApi("/api/series", { keys: cell.key ?? "" }, { enabled: !!cell.key }), line = query.isPlaceholderData ? undefined : query.data?.lines[0];
  const { dates, values } = useMemo(() => { const of = new Map(line?.dates.map((d, i) => [d, line.values[i] ?? null])); return { dates: all.map((t) => t.iso), values: all.map((t) => of.get(t.iso) ?? null) }; }, [line, all]);
  const lines = useMemo(() => (line ? [{ id: line.id, name: cell.component_name, unit: line.unit, data_class: line.data_class, dates, values }] : []), [line, cell, dates, values]);
  if (query.error) return <div className={s.values}><ErrorNote inline title="The figures of this line could not be loaded" error={query.error} onRetry={() => void query.refetch()} /></div>;
  if (!line) return <div className={s.values}><Skeleton rows={4} /></div>;
  const asBars = freq === "M" && cell.missing > 0;
  return (
    <div className={s.values}>
      <p>The figures, {line.unit}{asBars && cell.zeros > 0 && ". A thin line on the axis is a reported zero."}</p>
      {asBars ? <BarChart label={cell.component_name} unit={line.unit} freq="M" categories={dates} series={lines} zeros /> : <LineChart label={cell.component_name} lines={lines} events={cell.changes} legend={false} />}
    </div>
  );
}

/** Years across, and the months or weeks of a year down. A line without a gap, or with a few, shows its figures instead. */
function Years({ cell, freq, latest }: { cell: Cell; freq: string; latest: string }) {
  const [box, { width, height }] = useSize<HTMLDivElement>(), [over, setOver] = useState<Tile | null>(null), all = useMemo(() => tiles(cell, freq, latest), [cell, freq, latest]);
  const first = all[0]?.year ?? 0, years = (all.at(-1)?.year ?? 0) - first + 1, places = freq === "M" ? 12 : 53;
  const isPlain = (cell.gaps?.length ?? 0) <= LISTED, room = height - TOP - WORDS, [most, least] = TILE[freq === "M" ? "M" : "W"], beside = Math.floor((room - CHART) / places);
  const w = Math.max(2, Math.min(64, Math.floor((width - LEFT) / years))), h = Math.max(1, Math.min(most, beside >= least ? beside : Math.floor(room / places))), gap = freq === "M" ? 1 : 0;
  const hasRoom = isPlain || room - places * h >= CHART;
  const paths = useMemo(() => {
    const out = { figure: "", none: "" };
    for (const t of all) out[t.state === "figure" ? "figure" : "none"] += `M${LEFT + (t.year - first) * w} ${TOP + t.slot * h}h${w - 1}v${h - gap}h${1 - w}z`;
    return out;
  }, [all, first, w, h, gap]);
  const every = w * 5 >= 32 ? 5 : 10, labels = Array.from({ length: years }, (_, i) => first + i).filter((y) => y % every === 0);
  const point = (e: PointerEvent<SVGSVGElement>) => {
    const edge = e.currentTarget.getBoundingClientRect(), year = first + Math.floor((e.clientX - edge.left - LEFT) / w), slot = Math.floor((e.clientY - edge.top - TOP) / h);
    setOver(all.find((t) => t.year === year && t.slot === slot) ?? null);
  };
  const say = { figure: "a figure", blank: "no figure", silent: "no figure since the line ended" };
  return (
    <div className={s.years} ref={box}>
      {width > 0 && !isPlain && (
        <svg width={LEFT + years * w} height={TOP + places * h} role="img" aria-label={`${cell.component_name}, ${inWords(cell, freq)}`} onPointerMove={point} onPointerLeave={() => setOver(null)}>
          {labels.map((y) => <text key={y} x={LEFT + (y - first) * w} y={10}>{y}</text>)}
          {(freq === "M" ? [0, 3, 6, 9] : [0, 13, 26, 39]).map((slot, i) => <text key={slot} x={0} y={TOP + slot * h + Math.max(8, Math.min(h, 10))}>{MONTHS[i * 3]}</text>)}
          <path className={s.has} d={paths.figure} /><path className={s.no} d={paths.none} />
        </svg>
      )}
      {!isPlain && (
        <div className={s.read}>
          <Legend items={[{ id: "f", label: "Figure", colour: "--mag-4", mark: "square" }, { id: "n", label: "No figure", colour: "--line-2", mark: "square" }]} />
          <span>{over ? `${period(over.iso, freq)}: ${say[over.state]}` : `Point at a ${freq === "M" ? "month" : "week"} to read its date`}</span>
        </div>
      )}
      {hasRoom && <Values cell={cell} freq={freq} all={all} />}
    </div>
  );
}
