import { spreadLabels } from "./axis";

/**
 * Where ECharts puts the nodes of a Sankey diagram that keeps the order it is given. The chart needs this before
 * it draws: to put a heading over each column, and to move the names of thin nodes apart.
 */
interface Link { from: string; to: string; value: number }
interface Node { id: string; value: number }

/** The distance between the middles of two names, in pixels. */
const LINE = 13;

/** The column of each node, from 0 at the left. A node stands one column after the last of its sources, and all ends stand in the last column. */
export function columnsOf(nodes: { id: string }[], links: Link[]): Map<string, number> {
  const from = new Map(nodes.map((n) => [n.id, [] as string[]])), known = new Map<string, number>(), ends = new Set(from.keys());
  for (const l of links) { from.get(l.to)!.push(l.from); ends.delete(l.from); }
  const column = (id: string): number => {
    let c = known.get(id);
    if (c === undefined) known.set(id, (c = Math.max(-1, ...from.get(id)!.map(column)) + 1));
    return c;
  };
  const last = Math.max(0, ...nodes.map((n) => column(n.id)));
  for (const id of ends) known.set(id, last);
  return known;
}

/** Room between the nodes of the fullest column: a line of text for each name, as long as the flows keep a good part of the height. */
export const gapFor = (count: number, height: number): number => Math.min(16, Math.max(LINE, height / 28), (0.6 * height) / Math.max(1, count - 1));

/**
 * How far to move the name beside each node of one column up or down, so that no two names touch. `columns` has the nodes of
 * every column in their order, because the fullest one sets the scale for all. Names stay between `top` and `bottom`.
 */
export function moveNames(column: Node[], columns: Node[][], gap: number, height: number, [top, bottom]: [number, number]): number[] {
  const scale = Math.min(...columns.map((c) => (height - (c.length - 1) * gap) / c.reduce((sum, n) => sum + n.value, 0)));
  let y = 0;
  const middles = column.map((n) => { const size = n.value * scale, middle = y + size / 2; y += size + gap; return middle; });
  return spreadLabels(middles.map((m) => ({ x: 0, y: m, width: 1 })), top, bottom, Math.min(LINE, (bottom - top) / Math.max(1, column.length - 1))).map((m, i) => m - middles[i]!);
}
