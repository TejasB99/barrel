import { SEA_Z } from "../engine/geo";
import { PRIORITY, type LabelCanvas } from "../engine/labels";
import { shared } from "../engine/shading";
import type { Frame } from "../engine/types";
import type { Carpet } from "./carpet";
import { groundUnder, spotOn, type Sea } from "./layer";
import type { Lane } from "./model";

/** What the names on moving product need to know about one picture: where each lane runs on screen, and what a label would cover. */
export interface Sight {
  /** For each lane in view, its places on screen in the direction of travel. */
  seen: Map<Lane, Seen[]>;
  ribbons: Cover;
  land: Cover;
  /** Room that the large names and the tank groups take. */
  names: readonly Box[];
  /** The part of the picture that no panel covers. */
  area: Box;
  /** The map shows nothing but what a model changes. */
  isAlone: boolean;
}
export interface Seen { x: number; y: number; sx: number; sy: number; /** Pixels to the end where the lane leaves the map and fades out. */ rest: number }
export interface Box { x0: number; y0: number; x1: number; y1: number }

/** Side of one cell in pixels. */
export const CELL = 6;

/** A coarse picture of what is covered. It keeps running sums, so any box has its answer in four steps. */
export class Cover {
  private readonly cols: number;
  private readonly rows: number;
  private readonly cells: Uint8Array;
  private sums: Uint32Array | null = null;

  constructor(width: number, height: number) {
    this.cols = Math.ceil(width / CELL);
    this.rows = Math.ceil(height / CELL);
    this.cells = new Uint8Array(this.cols * this.rows);
  }

  /** Note something that fills a square of half width `r` around a place. */
  add(x: number, y: number, r: number) {
    const c0 = Math.max(Math.floor((x - r) / CELL), 0), c1 = Math.min(Math.floor((x + r) / CELL), this.cols - 1);
    const r0 = Math.max(Math.floor((y - r) / CELL), 0), r1 = Math.min(Math.floor((y + r) / CELL), this.rows - 1);
    for (let row = r0; row <= r1; row++) this.cells.fill(1, row * this.cols + c0, row * this.cols + Math.max(c1, c0 - 1) + 1);
    this.sums = null;
  }

  /** How many cells of a box are covered. */
  under({ x0, y0, x1, y1 }: Box): number {
    const sums = (this.sums ??= this.count()), wide = this.cols + 1, on = (v: number, most: number) => Math.min(Math.max(Math.round(v / CELL), 0), most);
    const left = on(x0, this.cols), right = on(x1, this.cols), top = on(y0, this.rows) * wide, low = on(y1, this.rows) * wide;
    return sums[low + right]! - sums[top + right]! - sums[low + left]! + sums[top + left]!;
  }

  private count(): Uint32Array {
    const { cols, rows, cells } = this, wide = cols + 1, sums = new Uint32Array(wide * (rows + 1));
    for (let r = 0; r < rows; r++) for (let c = 0, row = 0; c < cols; c++) {
      row += cells[r * cols + c]!;
      sums[(r + 1) * wide + c + 1] = sums[r * wide + c + 1]! + row;
    }
    return sums;
  }
}

/**
 * The names that rank above those of the movements, and the things they stand beside, as the board has placed them. The
 * board places them first, so they never depend on ours, and ours can keep clear of them.
 */
export function namesAbove(board: Pick<LabelCanvas, "written"> | null, { camera, detail }: Frame, carpet: Carpet): Box[] {
  return (board?.written() ?? []).flatMap(({ priority, box, covers, x, y, z = 0 }) => {
    if (priority < PRIORITY.asset + 100) return [];
    if (!covers) return [box];
    const [side, up, down] = covers, at = camera.screenOf(x, y, (carpet.heightAt(x, y, detail) + z) * shared.uRelief.value);
    return [box, { x0: at.x - side, y0: at.y - up, x1: at.x + side, y1: at.y + down }];
  });
}

const last = new WeakMap<Sea, { key: string; sight: Sight }>();

/** The same answer for every layer that asks in one picture. `key` names the view and the state of the lanes. */
export function sightOf(key: string, frame: Frame, sea: Sea, names: readonly Box[] = []): Sight {
  const known = last.get(sea);
  if (known?.key === key) return known.sight;
  const sight = { ...look(frame, sea), names };
  last.set(sea, { key, sight });
  return sight;
}

function look(frame: Frame, { movements: { lanes, perKbd }, carpet }: Sea): Omit<Sight, "names"> {
  const { camera, scale, bounds: [west, south, east, north] } = frame, { padding, width, height } = camera, area = { x0: padding.left, y0: padding.top, x1: width - padding.right, y1: height - padding.bottom };
  const ribbons = new Cover(width, height), land = new Cover(width, height), seen: Sight["seen"] = new Map();
  for (let y = 24; y < height; y += 48) for (let x = 24; x < width; x += 48) {
    const at = camera.groundAt(x, y);
    if (at && carpet.heightAt(at[0], at[1], 0) > SEA_Z + 1.5) land.add(x, y, 23);
  }
  for (const lane of lanes) {
    if (lane.shown < 0.5 || lane.width <= 0) continue;
    const own: Seen[] = [], r = (lane.width * perKbd) / 2 + 1, aside = 120 / scale;
    lane.corridor.legs.forEach((leg, l) => {
      const n = Math.max(2, Math.ceil(leg.length / Math.max(12, 8 / scale)));
      let before: Seen | null = null;
      for (let i = 0; i <= n; i++) {
        // Most of a long lane lies outside a close view. Its middle line tells so at once.
        const [x, y] = leg.points[Math.round((i / n) * (leg.points.length - 1))]!;
        if (x < west - aside || x > east + aside || y < south - aside || y > north + aside) { before = null; continue; }
        const km = (leg.length * i) / n, place = spotOn(lane, l, km, frame, perKbd), s = camera.screenOf(place.x, place.y, groundUnder(lane, place, frame, carpet));
        const rest = Math.min(leg.open[0] ? km : Infinity, leg.open[1] ? leg.length - km : Infinity) * scale, at = { x: place.x, y: place.y, sx: s.x, sy: s.y, rest };
        const isIn = s.depth > 0 && s.x > area.x0 + 4 && s.x < area.x1 - 4 && s.y > area.y0 + 4 && s.y < area.y1 - 4;
        if (isIn) own.push(at);
        // Close in, the places lie far apart on screen. Fill the way between them.
        if (isIn || before) {
          const from: Seen = before ?? at, steps = Math.max(1, Math.ceil(Math.hypot(at.sx - from.sx, at.sy - from.sy) / CELL));
          for (let k = 1; k <= steps; k++) ribbons.add(from.sx + ((at.sx - from.sx) * k) / steps, from.sy + ((at.sy - from.sy) * k) / steps, r);
        }
        before = isIn ? at : null;
      }
    });
    if (own.length) seen.set(lane, own);
  }
  return { seen, ribbons, land, area, isAlone: lanes.some((lane) => lane.change?.isAlone) };
}
