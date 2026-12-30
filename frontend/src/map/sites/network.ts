import type { XY } from "../engine/geo";

/** Which way oil runs through a pipeline system, worked out from its origins and destinations. */

/** Origins and destinations on the map plane, in km. */
export interface Leg { from: readonly XY[]; to: readonly XY[] }

interface Node { at: XY; line: number; /** A point of the line itself, not one set in between. */ corner: boolean }
/** `piece` is the node at the far end of a stretch of pipe, or -1 for a joint between two lines. `way` is 1 with the points of the line. */
interface Edge { to: number; km: number; piece: number; way: 1 | -1 }

/** Points are set this close together, so a branch that starts between two far points of the trunk still meets it. */
const STEP = 10;
/** Ends this close to another line are joined to it: EIA drew the routes from different maps. */
const JOIN = 16;
/** A place farther than this from the pipeline is not on it. */
const NEAR = 85;
/** A stretch shorter than this takes the direction of the longer one beside it. */
const SHORT = 25;

/** A stretch of a line with one direction: 1 with its points, -1 against them, 0 when no path uses it. */
export interface Run { points: XY[]; way: 1 | -1 | 0 }

const gap = (a: XY, b: XY) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/**
 * Cut each line where its direction changes. A stretch gets a direction when it lies on a path from an origin to a
 * destination, and none when no path uses it or when two paths use it in opposite ways. `missed` lists places that no
 * line reaches.
 */
export function follow(lines: readonly (readonly XY[])[], legs: readonly Leg[]): { runs: Run[][]; missed: XY[] } {
  const nodes: Node[] = [], edges: Edge[][] = [], ends: number[] = [], missed: XY[] = [];
  /** For each node, how much oil runs from the node before it to this one, forwards and in all. */
  const net: number[] = [], used: number[] = [];
  const join = (a: number, b: number, km: number, piece: number) => {
    edges[a]!.push({ to: b, km, piece, way: 1 });
    edges[b]!.push({ to: a, km, piece, way: -1 });
  };
  const first: number[] = [];
  lines.forEach((points, line) => {
    first.push(nodes.length);
    points.forEach((b, i) => {
      const a = points[i - 1], pieces = a ? Math.max(1, Math.ceil(gap(a, b) / STEP)) : 1;
      for (let k = 1; k <= pieces; k++) {
        const t = k / pieces, at: XY = a ? [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t] : b, me = nodes.length;
        nodes.push({ at, line, corner: k === pieces });
        edges.push([]);
        net.push(0);
        used.push(0);
        if (a) join(me - 1, me, gap(nodes[me - 1]!.at, at), me);
        if (i === 0 || (i === points.length - 1 && k === pieces)) ends.push(me);
      }
    });
  });
  first.push(nodes.length);
  const nearest = (at: XY, most: number, not = -1) => {
    let best = -1, least = most;
    nodes.forEach((node, i) => {
      if (node.line === not) return;
      const d = gap(node.at, at);
      if (d < least) { least = d; best = i; }
    });
    return best;
  };
  for (const end of ends) {
    const other = nearest(nodes[end]!.at, JOIN, nodes[end]!.line);
    if (other >= 0) join(end, other, gap(nodes[end]!.at, nodes[other]!.at) + 0.01, -1);
  }

  for (const { from, to } of legs) {
    const goals = to.map((at) => ({ at, node: nearest(at, NEAR) }));
    missed.push(...goals.filter((g) => g.node < 0).map((g) => g.at));
    for (const at of from) {
      const start = nearest(at, NEAR);
      if (start < 0) { missed.push(at); continue; }
      const km = new Float64Array(nodes.length).fill(Infinity), via: ({ from: number; edge: Edge } | null)[] = nodes.map(() => null), queue = [start];
      km[start] = 0;
      for (let q = 0; q < queue.length; q++) {
        const n = queue[q]!;
        for (const edge of edges[n]!) {
          if (km[n]! + edge.km >= km[edge.to]! - 1e-9) continue;
          km[edge.to] = km[n]! + edge.km;
          via[edge.to] = { from: n, edge };
          queue.push(edge.to);
        }
      }
      for (const { node } of goals) for (let step = node >= 0 ? via[node] : null; step; step = via[step.from]) {
        const { piece, way } = step.edge;
        if (piece >= 0) { net[piece]! += way; used[piece]! += 1; }
      }
    }
  }
  const wayOf = (piece: number) => (used[piece]! > 0 && Math.abs(net[piece]!) === used[piece] ? (Math.sign(net[piece]!) as 1 | -1) : 0);
  return { runs: lines.map((_, line) => cut(nodes, first[line]!, first[line + 1]!, wayOf)), missed };
}

/** Split one line into stretches of one direction, and keep only its real corners and the cuts. */
function cut(nodes: readonly Node[], from: number, to: number, wayOf: (piece: number) => 1 | -1 | 0): Run[] {
  const parts: { from: number; to: number; km: number; way: 1 | -1 | 0 }[] = [];
  for (let i = from + 1; i < to; i++) {
    const way = wayOf(i), last = parts.at(-1), km = gap(nodes[i]!.at, nodes[i - 1]!.at);
    if (last?.way === way) { last.to = i; last.km += km; } else parts.push({ from: i - 1, to: i, km, way });
  }
  while (parts.length > 1) {
    const i = parts.reduce((least, p, k) => (p.km < parts[least]!.km ? k : least), 0), short = parts[i]!;
    if (short.km >= SHORT) break;
    const a = parts[i - 1], b = parts[i + 1], into = a && (!b || a.km >= b.km) ? a : b!;
    into.from = Math.min(into.from, short.from); into.to = Math.max(into.to, short.to); into.km += short.km;
    parts.splice(i, 1);
    // The two neighbours may now touch and agree.
    for (let k = parts.length - 1; k > 0; k--) if (parts[k]!.way === parts[k - 1]!.way) { parts[k - 1]!.to = parts[k]!.to; parts[k - 1]!.km += parts[k]!.km; parts.splice(k, 1); }
  }
  return parts.map(({ from: a, to: b, way }) => ({ way, points: nodes.slice(a, b + 1).filter((n, i, all) => n.corner || i === 0 || i === all.length - 1).map((n) => n.at) }));
}
