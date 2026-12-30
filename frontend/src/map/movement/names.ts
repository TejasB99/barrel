import { projectMain, SEA_Z } from "../engine/geo";
import { leaves, PRIORITY } from "../engine/labels";
import { shared } from "../engine/shading";
import type { Frame, Label } from "../engine/types";
import { delta, num, withUnit } from "../../ui/format";
import { REGIONS } from "../flat/regions";
import { isTrade } from "./corridors";
import { colorOf, UNIT, type Sea } from "./layer";
import { FIRST, type Lane } from "./model";
import type { Box, Seen, Sight } from "./sight";

/** Names and figures that belong to moving product: the exits of the sea lanes, the largest volumes, the totals of each region. */

const volumeText = (volume: number | null) => (volume === null ? "no data" : withUnit(volume, UNIT));

/** Pixels between the edge of a ribbon and the figure on it. */
const AWAY = 3;

const meets = (a: Box, b: Box) => a.x0 < b.x1 + 8 && a.x1 + 8 > b.x0 && a.y0 < b.y1 + 4 && a.y1 + 4 > b.y0;

/** A figure that runs along a ribbon, near the middle of its way, where the ribbon is calm and has no neighbour. In a bundle nobody could tell whose it is. */
function onLane(lane: Lane, { movements: { perKbd } }: Sea, { seen, ribbons, names, area }: Sight, label: Pick<Label, "id" | "text" | "detail" | "priority" | "strong">): Label[] {
  const places = seen.get(lane) ?? [], half = (lane.width * perKbd) / 2, wide = Math.max(label.text.length, label.detail?.length ?? 0) * 6.7, high = label.detail ? 25 : 11;
  let best: Label | null = null, least = lane.tone > 1.5 || lane.change ? Infinity : 110;
  for (let i = 2; i < places.length - 2; i++) {
    const at = places[i]!, a = places[i - 2]!, b = places[i + 2]!, turn = Math.atan((b.sy - a.sy) / (b.sx - a.sx || 1e-6)), c = Math.cos(turn), s = Math.sin(turn);
    const bend = Math.abs(Math.sin(Math.atan2(at.sy - a.sy, at.sx - a.sx) - Math.atan2(b.sy - at.sy, b.sx - at.sx))), calm = (Math.abs(i - places.length / 2) / places.length) * 90 + 160 * bend + 34 * Math.max(Math.abs(s) - 0.7, 0);
    for (const side of [1, -1]) {
      // The middle of the text, above the ribbon or below it.
      const away = side * (half + AWAY + high / 2), x = at.sx + s * away, y = at.sy - c * away, reach = (Math.abs(c) * wide + Math.abs(s) * high) / 2, rise = (Math.abs(s) * wide + Math.abs(c) * high) / 2;
      if (x - reach < area.x0 + 10 || x + reach > area.x1 - 10 || y - rise < area.y0 + 10 || y + rise > area.y1 - 10) continue;
      const box = { x0: x - reach, x1: x + reach, y0: y - rise, y1: y + rise };
      if (names.some((name) => meets(name, box))) continue;
      let touched = 0;
      for (const k of [-0.5, -0.25, 0, 0.25, 0.5]) {
        const px = x + c * wide * k + s * side * 5, py = y + s * wide * k - c * side * 5;
        touched += ribbons.under({ x0: px - 6, x1: px + 6, y0: py - 6, y1: py + 6 });
      }
      const cost = calm + 14 * touched + (side < 0 ? 6 : 0);
      if (cost >= least) continue;
      least = cost;
      best = { ...label, kind: "flow", x: at.x, y: at.y, along: (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI, lift: side > 0 ? half + AWAY : -half - AWAY - high };
    }
  }
  return best ? [best] : [];
}

/** "+120 kb/d" and "Scenario", beside the ribbon that shows the change. Where the map shows nothing but changes, the market stands there instead: no other name says where a lane at sea comes from. */
const changeLabels = (layer: Lane["layer"], sea: Sea, sight: Sight) => [...sight.seen.keys()].filter((lane) => lane.change && lane.layer === layer).flatMap((lane) => {
  const { base, scenario, word = "Scenario", isAlone } = lane.change!, market = isTrade(lane.origin) ? lane.originName : isTrade(lane.destination) ? lane.destinationName : undefined;
  return onLane(lane, sea, sight, { id: `${lane.id} label`, text: `${delta((scenario ?? 0) - (base ?? 0), UNIT)} ${UNIT}`, detail: isAlone ? market : word, priority: PRIORITY.value - 20, strong: lane.tone > 1.5 });
});

/** Figures on movements between regions. In Flows they are the picture; elsewhere only what the reader points at or chose gets one. */
export function flowLabels(frame: Frame, sea: Sea, sight: Sight): Label[] {
  const isFlows = frame.mix.flows > 0.5, own = [...sight.seen.keys()].filter((lane) => lane.layer === "flows" && !lane.change && (lane.tone > 1.2 || (isFlows && lane.rank < FIRST && lane.tone > 0.9)));
  return [
    ...own.flatMap((lane) => onLane(lane, sea, sight, { id: lane.id, text: volumeText(lane.volume), detail: lane.tone > 1.5 ? lane.wayName : undefined, priority: PRIORITY.asset + 95 - Math.min(lane.rank, 90), strong: lane.tone > 1.5 })),
    ...changeLabels("flows", sea, sight),
    ...(isFlows && !sight.isAlone ? totalLabels(sea) : []),
  ];
}

/** The total of the East Coast stands in the mountains, off the ribbon along the coast. The others stand at the names of their regions. */
const EAST = projectMain(-82.1, 36.8);

/** What enters and leaves each region, at its name. */
function totalLabels({ movements }: Sea): Label[] {
  return (["P1", "P2", "P3", "P4", "P5"] as const).flatMap((code): Label[] => {
    const { name, at } = REGIONS[code], [x, y] = code === "P1" ? EAST : at, total = movements.totals(code);
    if (total.in.known === null && total.out.known === null) return [];
    const isSource = (total.out.known ?? 0) > (total.in.known ?? 0), [main, rest] = isSource ? [total.out, total.in] : [total.in, total.out], other = isSource ? "in" : "out";
    // The figure is the sum of what is reported. The line below names what it leaves out.
    const gaps = [...main.missing, ...rest.missing], detail = `${UNIT} ${isSource ? "out" : "in"}, ${rest.known === null ? `no data ${other}` : `${num(rest.known, UNIT)} ${other}`}${gaps.length ? `\n${gaps.join(" and ")} not reported` : ""}`;
    return [{ id: `total ${code}`, kind: "value", text: `${name}\n${num(main.known, UNIT)}`, detail, x, y, priority: PRIORITY.value, to: 1.3 }];
  });
}

// Exits

/** Lanes to and from one market along one path. They leave the picture side by side, so they share a name. */
interface Exit { id: string; name: string; /** False for a movement along the coast between two regions. */ isTrade: boolean; out?: Lane; in?: Lane; volume: number; tone: number; /** From the far end inwards. */ seen: Seen[] }

/** Exits closer than this, in pixels, stand on one board. */
const NEAR = 84;
const MOST_ROWS = 5, ROW = 15;
/** Share of the largest movement below which an exit has no name at the home view. Closer in, the share falls. */
const LEAST = 0.02;

/**
 * Where each trade lane leaves the picture: the name of the market and the volume. Where several leave side by side, the
 * names stand on one board, in clear water next to the lanes.
 */
export function exitLabels(frame: Frame, sea: Sea, sight: Sight): Label[] {
  const { camera, scale } = frame, { movements } = sea, mark = colorOf(movements.product), exits = new Map<string, Exit>(), taken = [...sight.names], labels: Label[] = [];
  const largest = Math.max(...movements.lanes.map((l) => (l.change ? 0 : l.volume ?? 0)), 0), least = Math.max(LEAST * largest * Math.min(1, (camera.home().scale / scale) ** 1.5), 0.5);
  for (const [lane, places] of sight.seen) {
    const isAbroad = lane.layer === "trade";
    // Of a region that the reader chose, the lesser markets have a name too. All others are dimmed, so there is room.
    if (lane.change || (lane.tone < 1.5 && lane.volume !== null && lane.volume < least * (lane.tone > 1.2 ? 0.2 : 1))) continue;
    if (!isAbroad && lane.corridor.bed !== "sea") continue;
    const isOut = isAbroad ? isTrade(lane.destination) : lane.origin === "P3" || lane.destination === "P5", seen = isOut ? [...places].reverse() : places;
    // A movement along the coast needs a name only where it leaves the picture. Its end is a region that has its own name.
    if (!isAbroad) {
      const { points } = lane.corridor.legs[isOut ? lane.corridor.legs.length - 1 : 0]!, end = isOut ? points.at(-1)! : points[0]!;
      if (Math.hypot(seen[0]!.x - end[0], seen[0]!.y - end[1]) * scale < 60) continue;
    }
    const name = isOut ? lane.destinationName : lane.originName, id = `${lane.corridor.key} ${name}`;
    const exit: Exit = exits.get(id) ?? { id, name, isTrade: isAbroad, volume: 0, tone: 0, seen };
    exits.set(id, Object.assign(exit, { [isOut ? "out" : "in"]: lane, volume: Math.max(exit.volume, lane.volume ?? 0), tone: Math.max(exit.tone, lane.tone) }));
  }

  const boards: Exit[][] = [], isNear = (a: Exit, b: Exit) => Math.hypot(a.seen[0]!.sx - b.seen[0]!.sx, a.seen[0]!.sy - b.seen[0]!.sy) < NEAR;
  for (const exit of [...exits.values()].filter(({ tone }) => tone > 0.6)) {
    // A new exit may close the gap between two boards. Then the three become one.
    const near = boards.filter((board) => board.some((other) => isNear(exit, other)));
    for (const board of near) boards.splice(boards.indexOf(board), 1);
    boards.push([...near.flat(), exit]);
  }
  // Two regions may trade with one market. Then each name says which is which.
  const names = boards.flat().flatMap((exit) => (exit.isTrade ? [exit.name] : [])), twice = new Set(names.filter((name, i) => names.indexOf(name) !== i));
  for (const board of boards) board.sort((a, b) => b.volume - a.volume);
  boards.sort((a, b) => b[0]!.volume - a[0]!.volume);
  boards.forEach((board, order) => {
    const first = board[0]!, isSingle = board.length === 1 && first.isTrade, rows = isSingle ? single(first, mark, twice) : table(board, twice), wide = Math.max(...rows.map(({ width }) => width)), high = isSingle ? 28 : rows.length * ROW;
    const box = clearSpot(board, wide, high, sight, taken);
    if (!box) return;
    taken.push(box, ...box.line);
    // Text beside a lane keeps to it: a name at its left ends there, a name at its right begins there.
    const align = isSingle && box.side === "left" ? "right" : "left", x0 = align === "right" ? box.x1 : box.x0;
    // Where a name must stand farther off, a hairline ties it to its lane.
    const leader = box.line.length ? [box.tip.x, box.tip.y] as const : undefined;
    const at = camera.groundAt(x0, box.y0 + (isSingle ? high : ROW) / 2, SEA_Z * shared.uRelief.value) ?? [first.seen[0]!.x, first.seen[0]!.y];
    rows.forEach(({ width: _, isStrong, ...row }, i) => labels.push({
      ...row, x: at[0], y: at[1], align, leader: i ? undefined : leader, lift: isSingle ? 0 : -i * ROW, priority: PRIORITY.asset + 98 - Math.min(order * 6, 60) - i, strong: isStrong,
    }));
  });
  return [...labels, ...changeLabels("trade", sea, sight)];
}

type Row = Pick<Label, "id" | "kind" | "text" | "detail" | "mark"> & { width: number; isStrong?: boolean };
/** The name of a market, with the region that trades with it where the map shows two. */
const wordsFor = (name: string, lane: Lane, twice: ReadonlySet<string>) => (!twice.has(name) ? name : isTrade(lane.destination) ? `${name}, from ${lane.originName}` : `${name}, to ${lane.destinationName}`);

/** One market: its name, and the volume below it. */
function single({ id, name, out, in: into, tone }: Exit, mark: string, twice: ReadonlySet<string>): Row[] {
  const text = wordsFor(name, out ?? into!, twice);
  const known = ([["Exports", out?.volume], ["Imports", into?.volume]] as const).filter((way): way is [typeof way[0], number] => typeof way[1] === "number"), most = Math.max(...known.map(([, volume]) => volume), 0);
  // A trickle the other way does not belong on the map. The card gives it.
  const detail = known.filter(([, volume]) => volume >= 0.1 * most).map(([word, volume], i) => `${i ? word.toLowerCase() : word} ${volumeText(volume)}`).join(", ") || `${out && into ? "Trade" : out ? "Exports" : "Imports"}: no data`;
  return [{ id, kind: "asset", text, detail, mark, width: Math.max(text.length * 5.6 + 13, detail.length * 6.05) + 7, isStrong: tone > 1.5 }];
}

/** Several markets: a small table for each direction, largest first. */
function table(board: readonly Exit[], twice: ReadonlySet<string>): Row[] {
  const rows: Row[] = [], key = board[0]!.id, all = Math.max(...board.map(({ volume }) => volume));
  const list = (title: string, way: string, lanes: { exit: Exit; lane: Lane; name: string }[]) => {
    lanes.sort((a, b) => (b.lane.volume ?? 0) - (a.lane.volume ?? 0));
    // A month without figures needs one line, not one for each market.
    const empty = lanes.filter(({ exit, lane }) => lane.volume === null && exit.tone <= 1.5), isEmpty = empty.length > 2;
    const own = lanes.filter((l, i) => l.exit.tone > 1.5 || (l.lane.volume === null ? !isEmpty : i < MOST_ROWS && l.lane.volume > 0.03 * all)), rest = lanes.filter((l) => !own.includes(l) && l.lane.volume !== null), sum = rest.reduce((s, { lane }) => s + lane.volume!, 0);
    if (!own.length && !isEmpty) return;
    const code = (volume: number | null) => (volume === null ? "no data" : num(volume, UNIT)).padStart(5, "\u00a0");
    rows.push({ id: `${key} ${way}`, kind: "note", text: `${title}, ${UNIT}`, width: title.length * 5.2 + 40 });
    for (const { exit, lane, name } of own) {
      const words = wordsFor(name, lane, twice);
      rows.push({ id: `${exit.id} ${way}`, kind: "asset", text: `${code(lane.volume)}  ${words}`, width: words.length * 5.4 + 50, isStrong: exit.tone > 1.5 });
    }
    if (isEmpty) rows.push({ id: `${key} ${way} empty`, kind: "note", text: `no data  ${new Set(empty.map(({ name }) => name)).size} markets`, width: 110 });
    if (sum > 0.05 * all) rows.push({ id: `${key} ${way} rest`, kind: "note", text: `${code(sum)}  ${rest.length} smaller`, width: 100 });
  };
  const pick = (way: "out" | "in") => board.flatMap((exit) => (exit.isTrade && exit[way] ? [{ exit, lane: exit[way]!, name: exit.name }] : []));
  list("Exports", "out", pick("out"));
  list("Imports", "in", pick("in"));
  list("Along the coast", "coast", board.filter((exit) => !exit.isTrade).flatMap((exit) => {
    const { out, in: into, name } = exit, isEmpty = out?.volume === null && into?.volume === null;
    return [...(out ? [{ exit, lane: out, name: `${isEmpty ? "to and from" : "to"} ${name}` }] : []), ...(into && !isEmpty ? [{ exit, lane: into, name: `from ${name}` }] : [])];
  }));
  return rows;
}

/** A box for a name, the place on a lane that it stands for, and the hairline between the two as small boxes. A name right beside its lane needs no line. */
interface Spot extends Box { side: "left" | "right"; tip: Seen; line: Box[] }

/** Pixels between a name and its lane from which a hairline ties the two. */
const APART = 13;
/** Pixels before the end of a lane from which it is too faint for a hairline to end there. */
const FAINT = 50;
/** Pixels from a box to a place. 0 inside it. */
const gapTo = ({ x0, y0, x1, y1 }: Box, { sx, sy }: Seen) => Math.hypot(Math.max(x0 - sx, 0, sx - x1), Math.max(y0 - sy, 0, sy - y1));
function nearest(box: Box, seen: readonly Seen[]): Seen {
  let best = seen[0]!, least = Infinity;
  for (const at of seen) { const gap = gapTo(box, at); if (gap < least) { least = gap; best = at; } }
  return best;
}
/** The hairline from a box to a place, as the board of names draws it. */
function lineTo(box: Box, { sx, sy }: Seen): Box[] {
  const [x, y] = leaves(box, [sx, sy]) ?? [sx, sy], n = Math.ceil(Math.hypot(sx - x, sy - y) / 8);
  return Array.from({ length: n }, (_, i) => { const px = x + ((sx - x) * (i + 1)) / n, py = y + ((sy - y) * (i + 1)) / n; return { x0: px, y0: py, x1: px, y1: py }; });
}

/**
 * The best spot beside the main lane of a board: close to where it leaves the picture, off every ribbon and every other
 * name, and rather on water than on land. A table may go further along its bundle than a single name: it needs more room.
 */
function clearSpot(board: readonly Exit[], wide: number, high: number, { ribbons, land, area }: Sight, taken: readonly Box[]): Spot | null {
  const { seen } = board[0]!, further = high > 30 ? 2 : 4, left = area.x0 + 10, right = area.x1 - 10 - wide, top = area.y0 + 10, foot = area.y1 - 10 - high, within = (v: number, from: number, to: number) => Math.min(Math.max(v, from), to);
  const all = board.flatMap((exit) => exit.seen), clear = all.filter(({ rest }) => rest > FAINT);
  let best: Spot | null = null, least = right > left && foot > top ? Infinity : 0;
  for (let i = 0; i < Math.min(seen.length, 100) && i * further < least; i += 2) {
    const { sx, sy } = seen[i]!;
    for (let away = 9; away < 170 && i * further + 0.8 * away < least; away += 8) {
      // Beside the lane, or above and below it. A name slides along the border of the picture rather than leave it.
      const level = within(sy - high / 2, top, foot), over = sy - away - high, under = sy + away;
      const spots = [
        [sx + away, level, "right"], [sx - away - wide, level, "left"],
        ...[over, under].flatMap((y) => [[within(sx - wide / 2, left, right), y, sx > right + wide / 2 ? "left" : "right"], [within(sx - wide, left, right), y, "left"], [within(sx, left, right), y, "right"]] as const),
      ] as const;
      for (const [x0, y0, side] of spots) {
        if (x0 < left || x0 > right || y0 < top || y0 > foot) continue;
        const box = { x0, y0, x1: x0 + wide, y1: y0 + high };
        const cost = i * further + 0.8 * away + 9 * ribbons.under({ ...box, x0: x0 - 3, x1: box.x1 + 3 }) + 0.7 * land.under(box);
        if (cost >= least || taken.some((other) => meets(box, other))) continue;
        const tip = nearest(box, clear.length ? clear : all), line = gapTo(box, nearest(box, all)) > APART ? lineTo(box, tip) : [];
        if (line.some((part) => taken.some((other) => meets(part, other)))) continue;
        least = cost;
        best = { ...box, side, tip, line };
      }
    }
  }
  return best;
}
