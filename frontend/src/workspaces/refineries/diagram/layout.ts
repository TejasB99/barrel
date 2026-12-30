import { CUTS, FEED, INLETS, LAST, LINKS, ORDER, PIPES, POOL, PRODUCTS, TOWERS, type Pipe } from "./plan";

/** Volumes of one run by stream id, in thousand barrels a day. */
export type Volumes = ReadonlyMap<string, number>;
export const volumeOf = (pipe: Pick<Pipe, "streams">, volumes: Volumes) => pipe.streams.reduce((sum, id) => sum + (volumes.get(id) ?? 0), 0);

export interface Frame {
  width: number;
  height: number;
  /** Middle of each product's row, from the top of the drawing. */
  rows: readonly number[];
  /** Pixels for 1,000 barrels a day. The same for all runs of a plant, so widths can be compared. */
  scale: number;
}

export interface Box { id: string; x: number; y: number; width: number; height: number }
/** One change of level between two columns: from the left edge at `from` to the right edge at `to`, turning at `turn`. */
export interface Leap { x0: number; x1: number; from: number; to: number; turn: number }
export interface Route { id: string; /** Width in pixels of the larger of the usual run and this one. */ room: number; leaps: Leap[] }
export interface Straight { id: string; x: number; y0: number; y1: number; room: number }
export interface Label { id: string; x: number; y: number; name: string }
export interface Drawing { boxes: Box[]; routes: Route[]; links: Straight[]; inlets: { id: string; x: number; y: number }[]; cuts: Label[]; feed: { x0: number; x1: number; y: number } }

/** Widths of the columns, and the share of the spare room that the gap after each one gets. Gaps with many turns get more. */
const COLUMNS = { least: [86, 90, 9, 90, 92, 90, 90], most: [108, 100, 11, 112, 116, 100, 100] }, FEED_ROOM = 48;
const GAPS = { least: [26, 26, 38, 56, 18, 32, 38], share: [1, 1, 1.1, 1.7, 0.7, 1, 1.3] };
/** A box has its name, its load and a bar. A tower has them above and below its cuts. The gas plant has a name only. */
export const BOX = { height: 38, plain: 24, head: 19, foot: 23 };
/** Space between things in a column. Two boxes with a pipe between them need more. */
const SPACE = { lanes: 3.5, box: 9, boxes: 15, cuts: 8, towers: 14 };
/** Distance over which a pipe turns. Its inner edge must not close, so wide pipes turn wider. */
const TURN = 11;

export const smallest = { width: FEED_ROOM + [...COLUMNS.least, ...GAPS.least].reduce((a, b) => a + b, 0), height: 350 };

interface Item { id: string; size: number; before: number }
/** Rounds of the relaxation, how far each one steps, and the distance in pixels from which a pull gets weaker. Weak pulls from afar give a few clear turns instead of many small ones. */
const ROUNDS = 70, EAGER = 1.35, NEAR = 5;

/**
 * Put things in a column as close as possible to where they want to be. They keep their order and their distances.
 * This is a least-squares fit under order constraints, solved exactly by pooling neighbours that push each other.
 */
export function settle(items: readonly Item[], wanted: readonly number[], weight: readonly number[], low: number, high: number): number[] {
  if (!items.length) return [];
  const solid = items.reduce((sum, i) => sum + i.size, 0), air = items.reduce((sum, i, k) => sum + (k ? i.before : 0), 0), room = high - low;
  // Too much for the height: the distances shrink together, and the things themselves stay whole.
  const tight = air > 0 ? Math.max(0, Math.min(1, (room - solid) / air)) : 1, offset: number[] = [];
  items.forEach((i, k) => offset.push(k ? offset[k - 1]! + items[k - 1]!.size / 2 + i.before * tight + i.size / 2 : i.size / 2));
  const blocks: { sum: number; weight: number; count: number }[] = [];
  items.forEach((_, k) => {
    blocks.push({ sum: (wanted[k]! - offset[k]!) * weight[k]!, weight: weight[k]!, count: 1 });
    while (blocks.length > 1 && blocks.at(-2)!.sum / blocks.at(-2)!.weight > blocks.at(-1)!.sum / blocks.at(-1)!.weight) {
      const b = blocks.pop()!, a = blocks.at(-1)!;
      a.sum += b.sum; a.weight += b.weight; a.count += b.count;
    }
  });
  const slack = Math.max(0, room - solid - air * tight), out: number[] = [];
  for (const b of blocks) for (let i = 0; i < b.count; i++) out.push(low + Math.max(0, Math.min(slack, b.sum / b.weight - low)) + offset[out.length]!);
  return out;
}

interface End { item: string; offset: number }
/** A pipe as the relaxation sees it: where it starts, its lanes, and where it ends. */
interface Course { pipe: Pipe; room: number; stops: End[] }

const cutOf = new Map(CUTS.flatMap((c) => c.pipes.map((p) => [p, c])));
const rank = ORDER.map((column) => new Map(column.map((id, i) => [id, i])));
/** The place of a pipe in a column: its lane, or the box it ends in. */
const placeIn = (p: Pipe, column: number) => rank[column]!.get(column === p.end ? p.to : column === p.start ? p.from : p.id) ?? 0;

/** The last drawings. While a slider lowers the run, no pipe grows beyond its usual width, and then nothing has to move. */
const kept = new Map<string, Drawing>(), KEPT = 8;

/** The place of everything for one run, in room for the larger of the usual run and this one. */
export function layOut(usual: Volumes, now: Volumes, frame: Frame): Drawing {
  const room = (p: Pipe) => { const v = Math.max(volumeOf(p, usual), volumeOf(p, now)); return v > 0.04 ? Math.max(v * frame.scale, 0.6) : 0; };
  // Tenths of a pixel are fine enough to see no difference.
  const rooms = new Map([...PIPES, ...LINKS, ...INLETS, FEED].map((p) => [p.id, Math.round(room(p) * 10) / 10])), name = [frame.width, frame.height, ...frame.rows.slice(0, 2), ...rooms.values()].join(" "), held = kept.get(name);
  if (held) return held;
  const drawing = arrange(rooms, frame);
  kept.set(name, drawing);
  if (kept.size > KEPT) kept.delete(kept.keys().next().value!);
  return drawing;
}

/**
 * Give every box, lane and turn its place. The columns and the order inside them are fixed, so a plant always looks like
 * itself and like every other one. Heights follow the volumes: a relaxation moves each thing towards the things it is
 * joined to, which makes the long pipes straight.
 */
function arrange(rooms: ReadonlyMap<string, number>, { width, height, rows }: Frame): Drawing {
  const of = (id: string) => rooms.get(id) ?? 0, air = (px: number, gap: number) => gap * Math.min(1, px / 0.6);
  const alive = PIPES.filter((p) => of(p.id) > 0);

  // Ends at a box stand side by side in the order of where they go, so pipes of one box never cross.
  const ends = new Map<string, number>(), sizes = new Map<string, number>();
  const stack = (key: string, list: Pipe[], gap: number) => {
    const total = list.reduce((sum, p, i) => sum + of(p.id) + (i ? gap : 0), 0);
    let at = -total / 2;
    for (const p of list) { ends.set(`${key}/${p.id}`, at + of(p.id) / 2); at += of(p.id) + gap; }
    return total;
  };
  const by = (column: (p: Pipe) => number) => (a: Pipe, b: Pipe) => placeIn(a, column(a)) - placeIn(b, column(b));
  for (const id of new Set(alive.flatMap((p) => [p.from, p.to]))) {
    if ((TOWERS as readonly string[]).includes(id)) continue;
    const out = stack(`${id}/out`, alive.filter((p) => p.from === id).sort(by((p) => p.start + 1)), 1.5), inside = stack(`${id}/in`, alive.filter((p) => p.to === id).sort(by((p) => p.end - 1)), (PRODUCTS as readonly string[]).includes(id) ? 0.75 : 1.5);
    sizes.set(id, Math.max(out, inside));
  }
  const cuts = CUTS.map((c) => ({ ...c, size: stack(`${c.id}/out`, alive.filter((p) => cutOf.get(p.id) === c).sort(by(() => 1)), 1) })).filter((c) => c.size > 0);

  // Everything in the columns, with its size and its distance from the thing above it.
  const isBox = (id: string) => !id.includes(">"), poolHeight = Math.max(20, (sizes.get(POOL) ?? 0) + 8);
  const columns: Item[][] = [
    cuts.map((c, i) => ({ id: c.id, size: Math.max(c.size, 12), before: i && cuts[i - 1]!.tower !== c.tower ? BOX.foot + SPACE.towers + BOX.head : SPACE.cuts })),
    ...ORDER.slice(1, LAST).map((column) => {
      const shown = column.filter((id) => isBox(id) || of(id) > 0);
      return shown.map((id, i): Item => {
        const above = shown[i - 1], size = id === POOL ? poolHeight : isBox(id) ? Math.max(id === "GAS" ? BOX.plain : BOX.height, (sizes.get(id) ?? 0) + 10) : of(id);
        return { id, size, before: !above ? 0 : isBox(id) && isBox(above) ? SPACE.boxes : isBox(id) || isBox(above) ? air(isBox(id) ? of(above) || 1 : of(id), SPACE.box) : air(Math.min(of(id), of(above)), SPACE.lanes) };
      });
    }),
  ];

  const courses: Course[] = alive.map((p) => ({
    pipe: p, room: of(p.id),
    stops: Array.from({ length: p.end - p.start + 1 }, (_, i): End => {
      const cut = i === 0 ? cutOf.get(p.id) : undefined, item = i === 0 ? (cut?.id ?? p.from) : i === p.end - p.start ? p.to : p.id;
      return { item, offset: i === 0 ? ends.get(`${item}/out/${p.id}`)! : i === p.end - p.start ? ends.get(`${item}/in/${p.id}`)! : 0 };
    }),
  }));

  // Every thing gets a number. Links join things of neighbouring columns and say how far apart their middles should be.
  const top = 3, bottom = height - 3, hasVacuum = cuts.some((c) => c.tower === "VDU"), at = new Map<string, number>(), key = (column: number, id: string) => `${column}/${id}`;
  const spot: number[] = [], number = (name: string, start: number) => { at.set(name, spot.length); spot.push(start); };
  columns.forEach((items, c) => items.forEach((i, k) => number(key(c, i.id), top + ((k + 0.5) / items.length) * (bottom - top))));
  const free = spot.length;
  PRODUCTS.forEach((id, i) => number(key(LAST, id), rows[i] ?? 0));
  const ties: { a: number; b: number; by: number; weight: number }[] = [], nth = (column: number, id: string) => at.get(key(column, id))!;
  for (const { pipe, room: px, stops } of courses) {
    for (let i = 0; i + 1 < stops.length; i++) {
      const a = stops[i]!, b = stops[i + 1]!, lanes = Number(i > 0) + Number(i + 2 < stops.length);
      // A bend in the middle of a long pipe looks worse than one at a box.
      ties.push({ a: nth(pipe.start + i, a.item), b: nth(pipe.start + i + 1, b.item), by: a.offset - b.offset, weight: (px + 1.5) * [1, 1.6, 2.4][lanes]! });
    }
  }
  // The low tower stands at the foot of the drawing, so the oil has the whole height to spread.
  const last = cuts.at(-1);
  if (hasVacuum && last) { number("floor", bottom - BOX.foot - Math.max(last.size, 12) / 2); ties.push({ a: nth(0, last.id), b: at.get("floor")!, by: 0, weight: 14 }); }
  const joined: number[][] = Array.from({ length: free }, () => []);
  ties.forEach((l, i) => { joined[l.a]?.push(i); joined[l.b]?.push(i); });

  const bounds = (c: number): [number, number] => (c ? [top, bottom] : [top + BOX.head, bottom - BOX.foot - (hasVacuum ? 0 : BOX.head + BOX.foot + 26)]);
  let start = 0;
  const parts = columns.map((items, c) => { const first = start; start += items.length; return { items, first, low: bounds(c)[0], high: bounds(c)[1] }; });
  for (let round = 0; round < ROUNDS; round++) {
    const power = 1 + 1.1 * Math.min(1, round / (ROUNDS * 0.6));
    for (let k = 0; k < parts.length; k++) {
      const { items, first, low, high } = parts[round % 2 ? k : parts.length - 1 - k]!, wanted: number[] = [], weights: number[] = [];
      for (let i = first; i < first + items.length; i++) {
        let sum = 0, all = 0;
        for (const n of joined[i]!) {
          const l = ties[n]!, want = l.a === i ? spot[l.b]! - l.by : spot[l.a]! + l.by, pull = l.weight / (NEAR + Math.abs(want - spot[i]!)) ** power;
          sum += want * pull;
          all += pull;
        }
        // A step beyond the goal gets a chain of lanes there sooner.
        wanted.push(all ? spot[i]! + (sum / all - spot[i]!) * EAGER : spot[i]!);
        weights.push(all || 0.01);
      }
      settle(items, wanted, weights, low, high).forEach((v, i) => { spot[first + i] = v; });
    }
  }
  const y = { get: (name: string) => { const i = at.get(name); return i === undefined ? undefined : spot[i]; } };

  // Columns from left to right.
  const spare = Math.max(0, width - smallest.width), grow = COLUMNS.most.map((m, i) => m - COLUMNS.least[i]!), wide = grow.reduce((a, b) => a + b, 0), boxShare = Math.min(1, (spare * 0.3) / wide), left = spare - boxShare * wide;
  const shares = GAPS.share.reduce((a, b) => a + b, 0), xs: { x0: number; x1: number }[] = [];
  let x = FEED_ROOM;
  COLUMNS.least.forEach((least, i) => { const w = least + grow[i]! * boxShare; xs.push({ x0: x, x1: x + w }); x += w + GAPS.least[i]! + (left * GAPS.share[i]!) / shares; });
  xs.push({ x0: width, x1: width });

  const routes: Route[] = courses.map(({ pipe, room: px, stops }) => ({
    id: pipe.id, room: px,
    leaps: stops.slice(1).map((b, i) => {
      const a = stops[i]!, c = pipe.start + i, x0 = xs[c]!.x1, x1 = xs[c + 1]!.x0;
      return { x0, x1, from: y.get(key(c, a.item))! + a.offset, to: y.get(key(c + 1, b.item))! + b.offset, turn: (x0 + x1) / 2 };
    }),
  }));
  for (let c = 0; c < LAST; c++) spreadTurns(routes.flatMap((r, i) => { const leap = r.leaps[c - alive[i]!.start]; return leap && c >= alive[i]!.start ? [{ leap, room: r.room }] : []; }));

  const boxes: Box[] = [];
  for (const tower of TOWERS) {
    const own = cuts.filter((c) => c.tower === tower), at = own.map((c) => ({ y: y.get(key(0, c.id))!, size: Math.max(c.size, 12) }));
    const first = at[0], last = at.at(-1);
    // A tower without a cut at this plant still has a place, or the reader could not see that it is missing.
    const from = tower === TOWERS[0] ? top : first ? first.y - first.size / 2 - BOX.head : bottom - BOX.height, to = last ? last.y + last.size / 2 + BOX.foot : bottom;
    boxes.push({ id: tower, x: xs[0]!.x0, y: from, width: xs[0]!.x1 - xs[0]!.x0, height: Math.max(BOX.height, to - from) });
  }
  columns.forEach((items, c) => { if (c) for (const i of items) if (isBox(i.id)) boxes.push({ id: i.id, x: xs[c]!.x0, y: y.get(key(c, i.id))! - i.size / 2, width: xs[c]!.x1 - xs[c]!.x0, height: i.size }); });

  const box = new Map(boxes.map((b) => [b.id, b]));
  const links = LINKS.filter((l) => of(l.id) > 0).map((l): Straight => {
    const a = box.get(l.from)!, b = box.get(l.to)!, down = b.y > a.y, half = of(l.id) / 2;
    return { id: l.id, room: of(l.id), x: l.from === "CDU" ? a.x + Math.max(16, half + 5) : a.x + a.width / 2, y0: down ? a.y + a.height : a.y, y1: down ? b.y : b.y + b.height };
  });
  const inlets = INLETS.filter((i) => of(i.id) > 0).map((i) => {
    const b = box.get(i.to), row = PRODUCTS.indexOf(i.to as (typeof PRODUCTS)[number]);
    return b ? { id: i.id, x: b.x, y: b.y + b.height - Math.max(6, of(i.id) / 2 + 3) } : { id: i.id, x: width, y: (rows[row] ?? 0) + (sizes.get(i.to) ?? 0) / 2 + of(i.id) / 2 + 2 };
  });
  const cdu = box.get("CDU")!;
  return {
    boxes, routes, links, inlets, cuts: cuts.map((c) => ({ id: c.id, name: c.name, x: xs[0]!.x1 - 6, y: y.get(key(0, c.id))! })),
    feed: { x0: 0, x1: cdu.x, y: cdu.y + cdu.height * 0.6 },
  };
}

/** Below this change of level a pipe bends softly on its way and needs no place of its own to turn. */
const SOFT = 13;

/**
 * Pipes that change level in the same gap turn one after the other. Rising ones turn from the top one to the lowest,
 * falling ones the other way round. Then no pipe crosses another one of its group.
 */
function spreadTurns(all: { leap: Leap; room: number }[]): void {
  const steep = all.filter(({ leap }) => Math.abs(leap.to - leap.from) > SOFT), rising = steep.filter(({ leap }) => leap.to < leap.from).sort((a, b) => a.leap.from - b.leap.from), falling = steep.filter(({ leap }) => leap.to > leap.from).sort((a, b) => b.leap.from - a.leap.from);
  const line = [...rising, ...falling], first = line[0]?.leap;
  if (!first) return;
  const edge = (r: number) => Math.min((first.x1 - first.x0) / 2, TURN + r / 2), low = first.x0 + edge(line[0]!.room), high = first.x1 - edge(line.at(-1)!.room);
  const need = line.slice(1).reduce((sum, l, i) => sum + (l.room + line[i]!.room) / 2 + 4, 0), stretch = Math.min(1, Math.max(0, high - low) / Math.max(need, 1)), wide = Math.min(need * Math.min(stretch, 1), Math.max(0, high - low));
  let at = (low + high) / 2 - wide / 2;
  line.forEach((l, i) => { if (i) at += ((l.room + line[i - 1]!.room) / 2 + 4) * stretch; l.leap.turn = at; });
}

const n = (v: number) => v.toFixed(1);
/** The middle line of a pipe. Large changes of level get two round corners, small ones a soft bend. */
export function pathOf(leaps: readonly Leap[], room: number, from?: number): string {
  let d = "";
  leaps.forEach(({ x0, x1, from: a, to: b, turn }, i) => {
    if (!i) d = `M${n(from ?? x0)} ${n(a)}`;
    const reach = Math.max(2, Math.min(TURN + room / 2, turn - x0, x1 - turn)), step = b - a, up = step < 0 ? 0 : 1, s = Math.sign(step);
    if (Math.abs(step) < 0.05) d += `H${n(x1)}`;
    else if (Math.abs(step) < 2 * reach) d += `H${n(turn - reach)}C${n(turn)} ${n(a)} ${n(turn)} ${n(b)} ${n(turn + reach)} ${n(b)}H${n(x1)}`;
    else d += `H${n(turn - reach)}A${n(reach)} ${n(reach)} 0 0 ${up} ${n(turn)} ${n(a + s * reach)}V${n(b - s * reach)}A${n(reach)} ${n(reach)} 0 0 ${1 - up} ${n(turn + reach)} ${n(b)}H${n(x1)}`;
  });
  return d;
}

/** Pairs of pipes that change places, with the gap in which they do. A pipe never crosses another one that shares an end with it. */
export function crossings(usual: Volumes): { gap: number; a: string; b: string }[] {
  const alive = PIPES.filter((p) => volumeOf(p, usual) > 0.04), out: { gap: number; a: string; b: string }[] = [];
  // Ends at one box are apart in the drawing, so the order inside the box counts as well.
  const place = (p: Pipe, column: number): [number, number] => [column === 0 ? CUTS.indexOf(cutOf.get(p.id)!) : placeIn(p, column), column === p.start ? placeIn(p, column + 1) : column === p.end ? placeIn(p, column - 1) : 0];
  const compare = (a: [number, number], b: [number, number]) => a[0] - b[0] || a[1] - b[1];
  for (let gap = 0; gap < LAST; gap++) {
    const here = alive.filter((p) => p.start <= gap && p.end > gap);
    here.forEach((a, i) => here.slice(i + 1).forEach((b) => { if (compare(place(a, gap), place(b, gap)) * compare(place(a, gap + 1), place(b, gap + 1)) < 0) out.push({ gap, a: a.id, b: b.id }); }));
  }
  return out;
}
