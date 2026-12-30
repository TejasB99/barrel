import { useMemo } from "react";
import { useSize, type PanelData } from "@/ui";
import { paint, type Token } from "@/ui/colour";
import { some } from "@/ui/format";
import { fit, textWidth, type Size } from "./axis";
import { Chart, type ChartFrame } from "./Chart";
import type { ChartOption } from "./echarts";
import { columnsOf, gapFor, moveNames } from "./sankeyLayout";
import { tip, type TipRow } from "./tip";
import s from "./Chart.module.css";

/** `note` is a sentence for the tooltip, for example what a group holds. */
export interface SankeyNode { id: string; name: string; colour?: Token; note?: string }
/**
 * `estimated` flows are drawn lighter and named as estimates in the tooltip. `basis` says how the figure was made, for the table: "Derived".
 * `share` is a percentage that the caller worked out: the first and last places print it after their figure, and the table lists it. Leave it
 * empty for what is no part of the whole, such as a stock change. `details` are the lines of the tooltip under the volume. Without them it
 * gives the share of both places. `quiet` flows step back, for large ones that are the background of what the diagram is about.
 */
export interface SankeyLink { id: string; from: string; to: string; value: number; colour?: Token; estimated?: boolean; quiet?: boolean; basis?: string; note?: string; share?: number | null; details?: TipRow[] }
export interface SankeyPick { kind: "node" | "link"; id: string }

interface SankeyProps extends ChartFrame {
  nodes: SankeyNode[];
  links: SankeyLink[];
  unit: string;
  /** The link or node on screen. The others step back. */
  selected?: string | null;
  /** Outline the selected link and leave the others as they are, so that colour keeps its meaning. For screens where one is always selected. */
  mark?: boolean;
  /** Links to bring forward, such as those of the region under the pointer in another panel. */
  highlight?: ReadonlySet<string> | null;
  /** A heading for each column of nodes, or a function of how many columns there are. */
  headings?: string[] | ((columns: number) => string[]);
  onPick?: (pick: SankeyPick) => void;
  onHover?: (pick: SankeyPick | null) => void;
  empty?: string;
}

const NODE = 8;

/** Where a volume comes from and where it goes. Widths are to scale, and nodes keep the order given. */
export function Sankey({ nodes, links, unit, selected, mark, highlight, headings, onPick, onHover, empty = "No movements were reported for this choice.", ...rest }: SankeyProps) {
  const drawn = useMemo(() => links.filter((l) => l.value > 0), [links]);
  const view = useMemo(() => {
    const flow = new Map(nodes.map((n) => [n.id, { into: 0, out: 0, links: 0, share: null as number | null }]));
    for (const l of drawn) for (const [end, side] of [[l.from, "out"], [l.to, "into"]] as const) { const n = flow.get(end)!; n[side] += l.value; n.links++; if (typeof l.share === "number") n.share = (n.share ?? 0) + l.share; }
    const used = nodes.map((n) => ({ ...n, ...flow.get(n.id)! })).filter((n) => n.links).map((n) => ({ ...n, value: Math.max(n.into, n.out), first: n.into === 0, last: n.out === 0 }));
    const at = columnsOf(used, drawn), columns = Array.from({ length: Math.max(0, ...at.values()) + 1 }, (_, c) => used.filter((n) => at.get(n.id) === c)), middle = used.filter((n) => !n.first && !n.last);
    const share = (n: (typeof used)[number]) => (n.share === null || (!n.first && !n.last) ? "" : `${some(n.share, "%")}%`);
    // Long names give way before the diagram does.
    const figures = (n: (typeof used)[number]) => textWidth(some(n.value, unit), 13) + (used.some(share) ? textWidth("100.0%", 11) + 8 : 0) + 22;
    const margins = (width: number) => { const most = width * 0.36, wide = (side: "first" | "last") => Math.min(most, Math.max(0, ...used.filter((n) => n[side]).map((n) => textWidth(n.name, 12) + figures(n)))); return { left: wide("first"), right: wide("last"), room: (n: (typeof used)[number]) => most - figures(n) }; };
    return { used, middle, columns, share, margins, by: new Map(used.map((n) => [n.id, n])) };
  }, [nodes, drawn, unit]);

  const build = useMemo(() => (size: Size): ChartOption => {
    const { left, right, room } = view.margins(size.width), chosen = drawn.find((l) => l.id === selected);
    const near = (l: SankeyLink) => l.id === selected || l.from === selected || l.to === selected;
    const strength = (l: SankeyLink) => {
      const plain = l.estimated ? 0.28 : l.quiet ? 0.26 : 0.45;
      if (mark) return near(l) ? 0.8 : highlight?.has(l.id) ? 0.7 : highlight?.size ? 0.22 : plain;
      return highlight?.has(l.id) ? 0.7 : !selected || near(l) ? plain : 0.1;
    };
    const marked = (id: string) => !!mark && (id === selected || ((chosen?.from === id || chosen?.to === id) && view.by.get(id)?.links === 1));
    // Names of the middle nodes stand in the gaps between them. Two columns of them share the way from one to the next, and a single one has it on both sides.
    // Those of the outer ones are moved apart where the nodes are thin.
    const between = ((size.width - left - right - NODE) / Math.max(1, view.columns.length - 1)) * (view.columns.length > 3 ? 1 : 2), name = (n: (typeof view.used)[number]) => fit(n.name, n.first || n.last ? room(n) : between - textWidth(some(n.value, unit), 13) - 12, 12);
    const top = view.middle.length ? 20 : 10, height = size.height - top - 10, gap = view.middle.length > 1 ? 18 : gapFor(Math.max(...view.columns.map((c) => c.length)), height);
    const moved = new Map([view.columns[0]!, view.columns.at(-1)!].flatMap((c) => moveNames(c, view.columns, gap, height, [0, height + 3]).map((by, i) => [c[i]!.id, by] as const)));
    return {
      tooltip: {
        trigger: "item",
        formatter: (p: unknown) => {
          const q = p as { dataType: string; dataIndex: number };
          if (q.dataType === "edge") {
            const l = drawn[q.dataIndex], from = l && view.by.get(l.from), to = l && view.by.get(l.to);
            if (!l || !from || !to) return "";
            // A share says something only if the place has more than one link.
            const shares = [...(from.links > 1 ? [{ name: `Share of ${from.name}`, value: (l.value / from.out) * 100, unit: "%" }] : []), ...(to.links > 1 ? [{ name: `Share of ${to.name}`, value: (l.value / to.into) * 100, unit: "%" }] : [])];
            return tip(`${from.name} to ${to.name}`, [{ name: l.estimated ? "Estimated" : "Volume", value: l.value, unit }, ...(l.details ?? shares)], l.note);
          }
          const n = view.used[q.dataIndex];
          return n ? tip(n.name, [...(n.into ? [{ name: "In", value: n.into, unit }] : []), ...(n.out ? [{ name: "Out", value: n.out, unit }] : [])], n.note) : "";
        },
      },
      series: [{
        type: "sankey", id: "flows", left, right, top, bottom: 10, nodeWidth: NODE, nodeGap: gap, layoutIterations: 0, draggable: false, nodeAlign: "justify",
        // Names stay readable while one flow is pointed at, so that it can be compared with the others.
        emphasis: { focus: "adjacency", lineStyle: { opacity: 0.7 } }, blur: { lineStyle: { opacity: 0.16 }, itemStyle: { opacity: 0.5 }, label: { opacity: 0.6 } },
        data: view.used.map((n) => ({
          name: n.id, itemStyle: { color: paint(marked(n.id) ? "--accent" : (n.colour ?? "--ink-3")), borderWidth: 0 },
          label: {
            position: n.first ? "left" : n.last ? "right" : "top", distance: n.first || n.last ? 6 : 3, offset: [0, moved.get(n.id) ?? 0],
            formatter: `{${marked(n.id) ? "on" : "n"}|${name(n)}}  {v|${some(n.value, unit)}}${view.share(n) && `  {s|${view.share(n)}}`}`,
            // Names in the middle stand on the flows, so they get an edge in the colour of the panel.
            ...(n.first || n.last ? {} : { textBorderColor: paint("--bg-1"), textBorderWidth: 3 }),
            rich: { n: { color: paint("--ink-2"), fontSize: 12 }, on: { color: paint("--ink-1"), fontSize: 12, fontWeight: 600 }, v: { color: paint("--ink-1"), fontSize: 12, fontWeight: 500 }, s: { color: paint("--ink-3"), fontSize: 11 } },
          },
        })),
        links: drawn.map((l) => ({ source: l.from, target: l.to, value: l.value, lineStyle: { color: paint(l.colour ?? view.by.get(l.from)?.colour ?? "--ink-3"), opacity: strength(l), curveness: 0.5, ...(mark && near(l) ? { borderColor: paint("--accent"), borderWidth: 1.5 } : {}) } })),
      }],
    } as ChartOption;
  }, [view, drawn, unit, selected, mark, highlight]);

  const data = useMemo((): PanelData => {
    const name = new Map(nodes.map((n) => [n.id, n.name])), shares = links.some((l) => typeof l.share === "number");
    return {
      name: rest.label, columns: [{ label: "From" }, { label: "To" }, { label: "Volume", unit }, ...(shares ? [{ label: "Share", unit: "%" }] : []), { label: "Basis" }],
      // Undefined leaves a cell empty: a stock change has no share, which is not the same as one that nobody reported.
      rows: () => links.map((l) => [name.get(l.from), name.get(l.to), l.value, ...(shares ? [l.share ?? undefined] : []), l.basis ?? (l.estimated ? "Estimated" : "Reported")]),
    };
  }, [rest.label, unit, links, nodes]);

  const found = (p: { kind?: string; index: number }): SankeyPick | null => { const node = p.kind === "node" ? view.used[p.index] : undefined, link = p.kind === "edge" ? drawn[p.index] : undefined; return node ? { kind: "node", id: node.id } : link ? { kind: "link", id: link.id } : null; };
  return (
    <Chart {...rest} build={build} data={data} empty={!drawn.length && empty} onPick={onPick && ((p) => { const pick = found(p); if (pick) onPick(pick); })} onHover={onHover && ((p) => onHover(p && found(p)))}>
      {headings && drawn.length > 0 && <Headings texts={typeof headings === "function" ? headings(view.columns.length) : headings} margins={view.margins} />}
    </Chart>
  );
}

/** Headings stand over their own column of nodes: the outer ones beside the names, the others in the middle. */
function Headings({ texts, margins }: { texts: string[]; margins: (width: number) => { left: number; right: number } }) {
  const [measure, { width }] = useSize<HTMLDivElement>(), { left, right } = margins(width), last = texts.length - 1;
  return (
    <div ref={measure} className={s.headings}>
      {width > 0 && texts.map((t, i) => <span key={i} style={i === 0 ? { right: width - left - NODE } : i === last ? { left: width - right - NODE } : { left: left + ((width - left - right - NODE) * i) / last + NODE / 2, transform: "translateX(-50%)" }}>{t}</span>)}
    </div>
  );
}
