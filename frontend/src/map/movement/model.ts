import type { Schema } from "../../api/client";
import { appear, FROM } from "../engine/detail";
import type { MapEngine } from "../engine/engine";
import type { Evidence, Frame } from "../engine/types";
import { evidenceOf, type Inputs, type MapInputs } from "../inputs";
import { corridorOf, isTrade, nameOf, type Way } from "./corridors";
import { arrange, type Strand } from "./layout";
import { WIDTH, perPixelOf, pixelsPerKbd, shipAmount } from "./width";

export type Edge = Schema<"FlowEdge">;
type Network = Schema<"FlowNetwork">;
type Playback = Schema<"Playback">;
type Past = Schema<"PlaybackMovement">;

/** Two volumes in kb/d: without and with the scenario. Null means no such movement. `word` stands beside the difference. `isAlone`: the map shows nothing but changes. `during`: the days that both are averages of. */
export interface Change { base: number | null; scenario: number | null; word?: string; isAlone?: boolean; during?: readonly [start: string, end: string] }

/** One ribbon: a movement between two regions by one way of transport, in one direction. */
export interface Lane extends Strand {
  /** Unique on the map. */
  id: string;
  /** Id of the movement in the answers of the API. Tooltips and selection use this one. */
  edge: string;
  layer: "flows" | "trade";
  origin: string;
  destination: string;
  originName: string;
  destinationName: string;
  way: Way;
  wayName: string;
  evidence: Evidence;
  /** kb/d in the month on the map. Null when EIA reports nothing: that is not zero. */
  volume: number | null;
  /** Place by volume among all movements; 0 is the largest. */
  rank: number;
  /** Set for the second ribbon that shows what a scenario changes. */
  change: Change | null;
  facts: Edge | null;
  past: Past | null;

  // As drawn at this moment. These follow the figures above with a short ease.
  /** kb/d */
  width: number;
  /** 0 hidden, 1 shown. */
  shown: number;
  /** 0.2 dimmed, 1 normal, 1.4 part of the region the reader chose, 2 the very movement the reader chose, here or in a list. */
  tone: number;
  /** 1 under the pointer: as bright as a chosen one. Only the light changes. The tooltip has the facts, so names stay where they are. */
  lit: number;
  /** 1 = drawn as an empty outline, which means "no data". */
  blank: number;
}

/** What enters or leaves a region: the sum of the parts that are reported, and the names of those that are not. */
export interface Total { known: number | null; missing: string[] }

/** The home view shows this many movements. The rest join as the reader comes closer. */
export const FIRST = 10;
/** The layers whose things carry the id of a movement. */
const OWN = new Set(["flows", "trade", "tankers"]);
/** kb/d. A smaller volume reads "0.0", so a line for it would only mislead. */
const LEAST = 0.05;
/** Width of a "no data" outline, in pixels at the reference scale. It stands for no volume at all. */
const OUTLINE = 3.4;
/** Countries that a ship from the Gulf reaches through the Panama Canal. Traders treat them as a market of its own. */
const WEST = ["CHL", "PER", "ECU"];
const SOUTH_AMERICA = "TR:South America";

/** What every layer of moving product reads: the lanes, their widths now, and how they lie side by side. */
export class Movements {
  lanes: Lane[] = [];
  /** Goes up whenever a lane comes, goes or takes another path, so the ribbons know when to build new strips. */
  version = 0;
  /** Goes up whenever a ribbon looks different. */
  drawn = 0;
  /** Goes up whenever a width, a fade or a figure changes, so labels know when to move. */
  placed = 0;
  product: string;
  /** Pixels of width for one kb/d in this picture. */
  perKbd = 0;
  /** kb/d for one pixel of width at the reference scale. */
  unit = 1;
  /** kb/d that one ship stands for. */
  perShip = 50;
  /** Last day of the month that is drawn, or null when there is none. */
  period: string | null = null;
  source = "";
  /** True while the weekly history plays. */
  isPlaying = false;
  /** True while a width or a fade is on its way, so another picture follows. */
  isMoving = false;
  private stale = true;
  private seen = -1;
  /** The movement under the pointer. A ship lights up its lane, so it is plain which volume it belongs to. */
  private hovered = "";
  private readonly stops: (() => void)[];

  constructor(private readonly engine: Pick<MapEngine, "stats" | "on" | "invalidate">, private readonly inputs: Inputs) {
    this.product = inputs.get("product");
    const mark = () => { this.stale = true; };
    this.stops = [
      ...(["product", "network", "scenario", "playback"] as const).map((key) => inputs.on(key, mark)),
      engine.on("hover", (hit) => {
        const id = hit && OWN.has(hit.layer) ? hit.id : "";
        if (id === this.hovered) return;
        this.hovered = id;
        engine.invalidate();
      }),
    ];
  }

  /** Bring everything up to date, once for each picture. Returns true while a width or a fade is still on its way. */
  step(frame: Frame): boolean {
    if (this.engine.stats.frames === this.seen) return this.isMoving;
    this.seen = this.engine.stats.frames;
    if (this.stale) { this.read(); this.stale = false; }
    const { mix, scale, camera } = frame, usual = perPixelOf(this.product), isAlone = this.inputs.get("scenario")?.alone ?? false, widest = Math.max(...this.lanes.map((l) => (l.change ? l.volume ?? 0 : 0)), LEAST);
    const unit = isAlone ? widest / WIDTH.change : usual, gap = WIDTH.gap * unit;
    this.unit = unit;
    this.perKbd = (pixelsPerKbd(this.product, scale, mix) * usual) / unit;
    // A large screen opens closer to the land. There, too, the first picture holds only the largest movements.
    const from = Math.max(FROM.largePorts, camera.home().scale * 1.2), rest = appear(scale, from), flat = Math.min(mix.flows + mix.terminal, 1);
    const isInFocus = this.focus(), pointed = this.inputs.get("pointed"), chosen = this.inputs.get("selected")?.kind === "flow" ? 2 : 1.4, hasScenario = frame.shown("scenario") > 0;
    let changed = false, moved = false;
    const ease = (lane: Lane, key: "width" | "shown" | "tone" | "lit" | "blank", goal: number, seconds: number, least: number) => {
      const gap = goal - lane[key];
      if (gap === 0) return;
      lane[key] = !frame.animate || Math.abs(gap) <= least ? goal : lane[key] + gap * (1 - Math.exp(-frame.dt / seconds));
      changed = true;
      moved ||= key !== "lit";
    };
    for (const lane of this.lanes) {
      const isChosen = isInFocus?.(lane) ?? false, isPointed = pointed?.kind === "flow" && matches(lane, pointed.id);
      // The history holds many movements that are hairlines at most. A missing month must not blow them all up to outlines.
      const isSlight = this.isPlaying && lane.volume === null;
      const wanted = (lane.volume !== null && lane.volume < LEAST) || frame.shown(lane.layer) === 0 || (lane.change ? !hasScenario : isAlone) ? 0
        : lane.rank < FIRST || lane.change || (isChosen && !isSlight) ? 1 : isSlight ? 0 : flat + (1 - flat) * rest;
      ease(lane, "width", lane.volume ?? OUTLINE * unit, 0.28, 0.002 * unit);
      ease(lane, "shown", wanted, 0.12, 0.004);
      ease(lane, "blank", lane.volume === null ? 1 : 0, 0.2, 0.01);
      ease(lane, "tone", isPointed ? 2 : isInFocus ? (isChosen ? chosen : 0.2) : 1, 0.1, 0.01);
      ease(lane, "lit", lane.edge === this.hovered ? 1 : 0, 0.07, 0.01);
      lane.room = (Math.max(lane.width, unit) + gap) * lane.shown;
    }
    // Lanes that are new, or took another path, have no places yet. Without any lane nothing goes up, or the map would never come to rest.
    const isNew = this.lanes.some(({ knots, corridor }) => knots.length !== corridor.legs.length);
    if (moved || isNew) { arrange(this.lanes); this.placed++; }
    if (changed || isNew) this.drawn++;
    return (this.isMoving = changed && frame.animate);
  }

  dispose() { this.stops.forEach((stop) => stop()); }

  /** Sum of what enters and leaves a region in the month on the map, in kb/d. A part that is not reported is named and never counts as zero. */
  totals(region: string): { in: Total; out: Total } {
    const node = this.isPlaying ? null : this.inputs.get("network")?.nodes.find(({ id }) => id === region);
    // A part that is null altogether does not exist for the product. One without a value is missing.
    const add = (parts: Record<string, { value?: number | null } | null | undefined>): Total => {
      const all = Object.entries(parts).filter(([, q]) => q), known = all.flatMap(([, q]) => (typeof q!.value === "number" ? [q!.value] : []));
      return { known: known.length ? known.reduce((sum, value) => sum + value, 0) : null, missing: known.length ? all.filter(([, q]) => typeof q!.value !== "number").map(([name]) => name) : [] };
    };
    if (node) return { in: add({ receipts: node.receipts, imports: node.imports }), out: add({ shipments: node.shipments, exports: node.exports }) };
    const sum = (key: "origin" | "destination") => add(Object.fromEntries(this.lanes.filter((lane) => !lane.change && lane[key] === region).map((lane) => [lane.id, { value: lane.volume }])));
    const own = { in: sum("destination"), out: sum("origin") };
    // While time plays the parts are single lanes, and their list would be too long for the map.
    for (const total of [own.in, own.out]) if (total.missing.length) total.missing = ["some markets"];
    return own;
  }

  /** Lanes that belong to the edge or region the reader chose. Null when nothing is chosen: then all count the same. */
  private focus(): ((lane: Lane) => boolean) | null {
    const selected = this.inputs.get("selected"), chosen = selected?.kind === "region" ? selected.id : this.inputs.get("region");
    if (selected?.kind === "flow") return (lane) => matches(lane, selected.id);
    // The answer of a model for the whole country stays whole.
    if (!chosen || chosen === "US" || this.inputs.get("scenario")?.alone) return null;
    // Stocks have finer regions than movements: "P1B" belongs to "P1".
    const region = /^P\d/.test(chosen) ? chosen.slice(0, 2) : chosen;
    return (lane) => lane.origin === region || lane.destination === region;
  }

  /** Read the lanes from the inputs. A lane that stays keeps its present width, so it eases to the new one. */
  private read() {
    const { inputs } = this, network = inputs.get("network"), playback = inputs.get("playback"), product = inputs.get("product");
    const before = this.lanes, old = new Map(product === this.product ? before.map((lane) => [lane.id, lane]) : []);
    this.product = product;
    this.isPlaying = playback !== null;
    const lanes = playback ? playedLanes(playback.data, network) : network ? networkLanes(network) : [];
    if (playback) {
      const { data, week } = playback;
      for (const lane of lanes) lane.volume = volumeAt(lane.past!.values, data.month_of_week, week);
      this.period = data.months[data.month_of_week[Math.min(Math.round(week), data.month_of_week.length - 1)] ?? -1] ?? null;
      this.source = "U.S. Energy Information Administration, Petroleum Supply Monthly";
    } else {
      this.period = network?.period ?? null;
      this.source = network?.source ?? "";
    }
    lanes.push(...changedLanes(lanes, inputs.get("scenario"), network));
    this.perShip = playback ? busiest(playback.data, lanes) : shipAmount(atSea(lanes).map(({ volume }) => volume ?? 0));
    let isSame = lanes.length === before.length;
    // A lane that stays is the same object with new figures, so whoever holds it, such as a ship, stays up to date.
    this.lanes = lanes.map((lane, i) => {
      const was = old.get(lane.id);
      isSame &&= was !== undefined && was === before[i] && was.corridor === lane.corridor;
      if (!was) return Object.assign(lane, { width: lane.volume ?? OUTLINE * perPixelOf(product), blank: lane.volume === null ? 1 : 0 });
      const { width, shown, tone, lit, blank, room, knots } = was;
      return Object.assign(was, lane, { width, shown, tone, lit, blank, room, knots: was.corridor === lane.corridor ? knots : [] });
    });
    this.placed++;
    if (!isSame) this.version++;
  }
}

/** True when an id names this lane. An id without a way of transport names every lane of that pair of regions. */
function matches({ edge }: Lane, id: string): boolean {
  if (edge === id) return true;
  const [pair, way] = splitId(id), [ownPair, ownWay] = splitId(edge);
  return pair === ownPair && (!way || !ownWay);
}

export const atSea = (lanes: readonly Lane[]) => lanes.filter((lane) => lane.corridor.bed === "sea" && !lane.change);

function laneOf(product: string, way: Way, from: { id: string; origin: string; destination: string; origin_name: string; destination_name: string }): Lane {
  return {
    id: from.id, edge: from.id, layer: isTrade(from.origin) || isTrade(from.destination) ? "trade" : "flows",
    origin: from.origin, destination: from.destination, originName: from.origin_name, destinationName: from.destination_name,
    way, wayName: "", evidence: "observed", volume: null, rank: Infinity, change: null, facts: null, past: null,
    corridor: corridorOf(from.origin, from.destination, way, product), order: ORDER_OF_WAYS.indexOf(way), room: 0, knots: [],
    width: 0, shown: 0, tone: 1, lit: 0, blank: 0,
  };
}
const ORDER_OF_WAYS: Way[] = ["pipeline", "marine", "trade", "rail", "other"];
const ALL_WAYS = "All ways of transport together";

function rankBy(lanes: Lane[], size: (lane: Lane) => number) {
  // The two parts of one movement share its place.
  const edges = new Map<string, number>();
  for (const lane of lanes) edges.set(lane.edge, (edges.get(lane.edge) ?? 0) + size(lane));
  const order = [...edges].filter(([, volume]) => volume > 0).sort((a, b) => b[1] - a[1]).map(([id]) => id);
  for (const lane of lanes) { const at = order.indexOf(lane.edge); lane.rank = at < 0 ? Infinity : at; }
}

/** One lane for each edge of one month. */
export function networkLanes(network: Network): Lane[] {
  const lanes = network.edges.flatMap((edge): Lane[] => {
    const lane: Lane = {
      ...laneOf(network.product, (edge.mode === "all" ? "pipeline" : edge.mode) as Way, edge),
      // Without a figure there is nothing that could be an estimate: the source reports this pair, and left the month empty.
      wayName: edge.mode_name, evidence: edge.volume.value === null ? "observed" : evidenceOf(edge.volume.data_class), volume: edge.volume.value, facts: edge,
    };
    return edge.destination === SOUTH_AMERICA && edge.origin === "P3" ? coasts(lane, edge) : [lane];
  });
  rankBy(lanes, ({ volume }) => volume ?? 0);
  return lanes;
}

/** EIA names every country. So the way through Panama and the way to Brazil can have a ribbon each. */
function coasts(lane: Lane, { members, volume: { value } }: Edge): Lane[] {
  const west = members.filter(({ id }) => WEST.includes(id)).reduce((sum, m) => sum + (m.value ?? 0), 0);
  if (!value || west <= 0 || west >= value * 0.995) return [value && west > 0 ? { ...lane, destinationName: "West Coast of South America" } : lane];
  return [
    { ...lane, id: `${lane.id} east`, volume: value - west, destinationName: "South America, east and north", order: lane.order },
    { ...lane, id: `${lane.id} west`, volume: west, destinationName: "West Coast of South America", order: lane.order + 0.4 },
  ];
}

/** One lane for each pair of regions in the history, on the corridor that carries most of it. */
function playedLanes(data: Playback, network: Network | null): Lane[] {
  const lanes = data.movements.map((past): Lane => {
    const known = network?.product === data.product ? network.edges.filter((e) => e.origin === past.origin && e.destination === past.destination && e.mode !== "other") : [];
    const largest = known.sort((a, b) => (b.volume.value ?? 0) - (a.volume.value ?? 0))[0]?.mode as Way | undefined;
    const way: Way = past.kind === "domestic" ? largest ?? usualWay(data.product) : "trade";
    return { ...laneOf(data.product, way, past), wayName: past.kind === "domestic" ? ALL_WAYS : "Way of transport not published", evidence: evidenceOf(past.data_class), past };
  });
  // By the largest month of ten years, so the same ribbons stay on the map while time runs.
  rankBy(lanes, ({ past }) => past!.peak);
  return lanes;
}
const usualWay = (product: string): Way => (/ETHANOL|BIO|RENEWABLE/.test(product) ? "rail" : product === "RESID" ? "marine" : "pipeline");

/**
 * Volume at a week, which may lie between two weeks. EIA reports movements by month, so the figure holds within a month
 * and glides to the next one during the week in between. Null where the month is missing.
 */
export function volumeAt(values: readonly (number | null)[], monthOfWeek: readonly (number | null)[], week: number): number | null {
  const last = monthOfWeek.length - 1, at = Math.min(Math.max(week, 0), last), before = Math.floor(at), share = at - before;
  const read = (w: number) => { const month = monthOfWeek[Math.min(w, last)]; return month === null || month === undefined ? null : values[month] ?? null; };
  const a = read(before), b = read(before + 1);
  if (share === 0) return a;
  if (a === null || b === null) return share < 0.5 ? a : b;
  return a + (b - a) * share;
}

/** The amount for one ship that fits the busiest month, so ships keep their meaning while time runs. */
function busiest(data: Playback, lanes: Lane[]): number {
  const sea = atSea(lanes);
  return Math.max(shipAmount([]), ...data.months.map((_, m) => shipAmount(sea.map(({ past }) => past!.values[m] ?? 0))));
}

/** A second ribbon for each movement that the scenario changes. */
function changedLanes(lanes: readonly Lane[], scenario: MapInputs["scenario"], network: Network | null): Lane[] {
  const product = network?.product ?? "", nameFor = (id: string) => network?.nodes.find((n) => n.id === id)?.name ?? nameOf(id);
  return Object.entries(scenario?.movements ?? {}).flatMap(([id, { base, scenario: after }]): Lane[] => {
    const change: Change = { base, scenario: after, word: scenario!.word, isAlone: scenario!.alone, during: scenario!.during };
    if (change.base === null && change.scenario === null) return [];
    const by = Math.abs((change.scenario ?? 0) - (change.base ?? 0));
    if (by < 0.05) return [];
    // The scenario may name the pair of regions only. Then the ribbon goes beside the largest one of that pair.
    const beside = lanes.filter((lane) => matches(lane, id)).sort((a, b) => (b.volume ?? 0) - (a.volume ?? 0))[0];
    const [pair, own] = splitId(id), way = own ?? "pipeline", [origin, destination] = pair.split(">") as [string, string], isPair = !own && !isTrade(origin) && !isTrade(destination);
    const lane = beside ?? laneOf(product, isTrade(origin) || isTrade(destination) ? "trade" : (way as Way), { id, origin, destination, origin_name: nameFor(origin), destination_name: nameFor(destination) });
    return [{ ...lane, id: `${id} scenario`, edge: id, wayName: isPair ? ALL_WAYS : lane.wayName, evidence: "estimated", volume: by, change, order: lane.order + 0.5, rank: 0, facts: null, past: null, knots: [], width: 0, shown: 0, tone: 1, lit: 0, blank: 0 }];
  });
}

/** "P3>P1:pipeline" to its pair and its way of transport. Trade regions have a colon of their own: "P3>TR:Mexico". */
function splitId(id: string): [string, string?] {
  const at = id.lastIndexOf(":");
  return at < 0 || id.slice(at - 2, at) === "TR" ? [id] : [id.slice(0, at), id.slice(at + 1)];
}
