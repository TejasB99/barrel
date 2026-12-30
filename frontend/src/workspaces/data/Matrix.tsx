import { useEffect, useMemo, useRef, type KeyboardEvent } from "react";
import type { Schema } from "@/api/client";
import { useVocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { cx, num, useSize } from "@/ui";
import { axisStart, bar, cellId, extent, inWords, MANY, span, type Axis, type Cell } from "./facts";
import s from "./coverage.module.css";

/** Room on each side of the bar inside a cell. It has to match the padding in the style sheet. */
const PAD = 8, HIGH = 4;
/** On a phone the names are shorter, and the cells keep the width that their words need. The table then scrolls sideways under the names. */
const PHONE = 700, CELL = 80;

/** Measures down, regions across. Each cell is a small time line, and all of them share one axis, so a late start or a hole shows at a glance. */
export function Matrix({ data, selected, isChosen, onSelect }: { data: Schema<"Coverage">; selected: string | null; /** The reader chose the cell, or a link did. */ isChosen: boolean; onSelect: (c: Cell) => void }) {
  const vocab = useVocab(), region = useApp((a) => a.region), pointed = useApp((a) => a.hoverRegion), [box, { width }] = useSize<HTMLDivElement>(), body = useRef<HTMLDivElement>(null);
  const { cells, regions, products, freq } = data;
  const lines = useMemo(() => {
    const found = new Map<string, { product: string; component: string; name: string; of: Map<string, Cell> }>();
    for (const c of cells) {
      const key = `${c.product}.${c.component}`;
      if (!found.has(key)) found.set(key, { product: c.product, component: c.component, name: c.component_name, of: new Map() });
      found.get(key)!.of.set(c.region, c);
    }
    return [...found.values()];
  }, [cells]);
  const axis = useMemo((): Axis => ({ from: Date.UTC(axisStart(cells), 0, 1), to: extent(data.latest, freq)[1] }), [cells, data.latest, freq]);
  const isPhone = width > 0 && width < PHONE, NAME = isPhone ? 136 : 212, whole = isPhone ? NAME + CELL * regions.length : width;
  // Regions with next to nothing to show get less room.
  const share = regions.map((r) => (cells.filter((c) => c.region === r && c.status !== "none").length > lines.length / 4 ? 1 : 0.8)), sum = share.reduce((a, b) => a + b, 0);
  const track = share.map((x) => Math.max(0, ((whole - NAME) * x) / sum - 2 * PAD - 1));
  // Beside the open side panel there is no room for the names of the regions, and their numbers say the same to a trader.
  const isTight = Math.min(...track) < 72, called = (r: string) => (isTight && r !== "US" ? `PADD ${r.slice(1)}` : (vocab.region(r)?.short ?? r));
  // A long table can hold the chosen cell below its lower edge. Before anybody has chosen one, the table starts at its top.
  useEffect(() => { if (isChosen) body.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }); }, [selected, isChosen]);

  const move = (e: KeyboardEvent) => {
    const step = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] }[e.key], at = (e.target as HTMLElement).closest<HTMLElement>("[data-line]");
    if (!step || !at) return;
    e.preventDefault();
    const line = Math.min(lines.length - 1, Math.max(0, Number(at.dataset.line) + step[0]!)), col = Math.min(regions.length - 1, Math.max(0, Number(at.dataset.at) + step[1]!)), c = lines[line]?.of.get(regions[col]!);
    if (!c) return;
    onSelect(c);
    body.current?.querySelector<HTMLElement>(`[data-line="${line}"][data-at="${col}"]`)?.focus();
  };
  return (
    <div ref={box} className={s.room}>
      <div ref={body} role="grid" aria-label="Coverage by measure and region" className={s.matrix} style={{ width: isPhone ? whole : undefined, gridTemplateColumns: `${NAME}px ${share.map((x) => `minmax(0, ${x}fr)`).join(" ")}` }} onKeyDown={move} onPointerLeave={() => useApp.getState().hover(null)}>
        <div role="row" className={s.row}>
          <div role="columnheader" className={cx(s.head, s.corner)}>Line</div>
          {regions.map((r, i) => (
            <button key={r} type="button" role="columnheader" className={cx(s.head, r === region && s.here, r === pointed && s.pointed)} aria-label={`Open ${vocab.region(r)?.name ?? r}`} data-tip={`Open ${vocab.region(r)?.name ?? r}`} onClick={() => useApp.getState().selectRegion(r)} onPointerEnter={() => useApp.getState().hover(r)}>
              <span>{called(r)}</span>
              <small>{track[i]! > 70 ? <><i>{axisStart(cells)}</i><i>{data.latest.slice(0, 4)}</i></> : null}</small>
            </button>
          ))}
        </div>
        {lines.map((l, line) => (
          <div key={`${l.product}.${l.component}`} role="row" className={s.row}>
            {products.length > 1 && lines[line - 1]?.product !== l.product && <div role="rowheader" className={s.product}>{vocab.product(l.product)?.name ?? l.product}</div>}
            <div role="rowheader" className={s.name} data-tip-cut={l.name}>{l.name}</div>
            {regions.map((r, at) => {
              const c = l.of.get(r), chosen = !!c && cellId(c) === selected;
              if (!c) return <div key={r} role="gridcell" className={s.cell} />;
              return (
                <button key={r} type="button" role="gridcell" aria-selected={chosen} tabIndex={chosen ? 0 : -1} data-line={line} data-at={at} data-tip={inWords(c, freq)} className={cx(s.cell, c.status === "none" && s.empty, r === pointed && s.pointed)}
                  aria-label={`${l.name}, ${vocab.region(r)?.short ?? r}: ${inWords(c, freq)}`} onClick={() => onSelect(c)} onPointerEnter={() => useApp.getState().hover(r)}>
                  <span className={s.when}><span>{span(c)}</span>{c.missing > 0 && track[at]! > (c.status === "ended" ? 92 : 60) && <small className={cx(c.missing >= MANY && s.many)}>{num(c.missing, "", 0)}{track[at]! > 104 && " blank"}</small>}</span>
                  {c.status !== "none" && <Bar cell={c} freq={freq} axis={axis} width={track[at]!} />}
                </button>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

function Bar({ cell, freq, axis, width }: { cell: Cell; freq: string; axis: Axis; width: number }) {
  const { start, end, holes, changes } = bar(cell, freq, axis, width), box = (x: number, w: number, h = HIGH) => `M${x.toFixed(1)} 0h${w.toFixed(1)}v${h}h${(-w).toFixed(1)}z`;
  return (
    <svg className={s.bar} width={width} height={HIGH} aria-hidden="true">
      <path className={s.track} d={box(0, width)} /><path className={s.has} d={box(start, Math.max(1, end - start))} />{holes.length > 0 && <path className={s.hole} d={holes.map(([x, w]) => box(x, w)).join("")} />}
      {changes.length > 0 && <path className={s.tick} d={changes.map((x) => box(x - 0.75, 1.5, HIGH + 2)).join("")} />}
    </svg>
  );
}
