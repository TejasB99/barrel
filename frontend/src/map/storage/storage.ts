import { Group } from "three";
import { day, delta, num, withUnit } from "../../ui/format";
import { appear, GROUP_TEXTS, groupKm, GROUPS_UNTIL, unitKm } from "../engine/detail";
import type { MapEngine } from "../engine/engine";
import { PRIORITY } from "../engine/labels";
import { shared } from "../engine/shading";
import type { Card, Frame, Ground, Hit, Label, Layer, Listed } from "../engine/types";
import type { World } from "../engine/world";
import type { MeasureLayer } from "../flat/measure";
import type { RegionPicker } from "../flat/picking";
import { ASIDE_UNTIL, isRegion, paddOf, REGIONS, type RegionCode } from "../flat/regions";
import type { Inputs } from "../inputs";
import { Batch } from "../miniatures/batch";
import { Tethers } from "../refineries/tethers";
import type { SceneContext } from "../scene";
import { Contents, fromAbove, type Content } from "./contents";
import { changesOf } from "./impact";
import { deviationText, exact, follow, read, textOf, type Form, type Reading, type Readings } from "./levels";
import { liquidOf } from "./liquids";
import { TANK } from "./model";
import { isOnText, ON_TEXT } from "./pointer";
import { MODEL, noteOf, scenarioRows, type ScenarioLayer } from "./scenario";
import { EDGE, seatsFor, type Room, type Seat, type Text } from "./seats";
import { footing, STANDS, type Stand } from "./stands";

/** Most tanks at one time: five regions with the three parts of the East Coast, Cushing and the Reserve. */
const MOST = 12;
/** Seconds in which a level settles after a change of product or scenario. Playback needs none: it moves by itself. */
const SETTLE = 0.28, FADE = 0.12;
/** Steps of the scale, in doublings, at which the footing of a tank is worked out. Between them it glides. */
const STEP = 0.25;

interface Size { wide: number; high: number }
interface Tank extends Content {
  stand: Stand;
  /** Side of the tank on which its text stands now, and how far up the wall, 0 to 1. */
  side: Stand["side"];
  rise: number;
  /** False when the text found no free place. */
  isSeated: boolean;
  /** Pixels that the text takes up at each step of `cut`. */
  rooms: Size[];
  reading: Reading;
  /** Where the liquid, the average and the baseline are heading. */
  goal: { level: number | null; average: number | null; baseline: number | null };
  footings: Map<number, Ground>;
}

/**
 * Stocks of each reporting region as the level in one large tank. The bottom of the glass is the lowest week of the last
 * ten years and the top is the highest, so all tanks share one size and one reading rule: the level carries the message.
 */
export class StorageLayer implements Layer {
  readonly id = "storage";
  readonly object = new Group();
  private readonly engine: MapEngine;
  private readonly world: World;
  private readonly inputs: Inputs;
  private readonly shells = new Batch("stockGroup", MOST);
  private readonly contents = new Contents(MOST);
  private readonly tethers = new Tethers(8, 2);
  private readonly unhook: (() => void)[] = [];
  private tanks: Tank[] = [];
  private readings: Readings | null = null;
  private withScenario = true;
  private hovered: string | null = null;
  private isStale = true;
  private seen = "";
  /** Region with the largest loss in the scenario. It alone carries the beacon. */
  private worst: string | null = null;
  /** Grows whenever the figures change, so the texts are written once and then only moved. */
  private version = 0;
  private written: { key: string; list: Label[] } = { key: "", list: [] };
  /** The figures for which the texts were measured last, and the view for which they found their places. */
  private measured = "";
  private seated = "";
  /** How much shorter the texts of a scenario are, where a small map has no room for all their lines. The card still says everything. */
  private cut: Cut = 0;

  constructor({ engine, world, inputs }: SceneContext) {
    this.engine = engine;
    this.world = world;
    this.inputs = inputs;
    this.contents.object.renderOrder = 1;
    this.object.add(this.shells.object, this.contents.object, this.tethers.object);
    for (const key of ["gauges", "scenario"] as const) this.unhook.push(inputs.on(key, () => this.refresh()));
    this.unhook.push(
      inputs.on("playback", (playback) => { if (!playback || !this.readings?.isPlaying || !follow(playback, this.readings)) this.refresh(); else this.aim(); }),
      inputs.on("selected", () => engine.invalidate()),
      inputs.on("pointed", () => engine.invalidate()),
      // The scenario layer writes the figures of regions too, for the same kind of thing.
      engine.on("hover", (hit) => this.hover(hit?.kind === "storage" ? hit.id : null)),
    );
  }

  /** Light up the tank under the pointer and the border of its region: it speaks for all of it. */
  private hover(id: string | null) {
    if (id === this.hovered) return;
    this.hovered = id;
    const pointed = this.inputs.get("pointed");
    this.engine.get<RegionPicker>("regions")?.point(id ?? (pointed?.kind === "region" ? pointed.id : null));
    this.engine.invalidate();
  }

  /** Read the inputs again, and give every reading its tank. */
  private refresh() {
    const { inputs } = this, before = new Map(this.tanks.map((t) => [t.reading.id, t])), isFirst = !this.readings;
    this.readings = read({ gauges: inputs.get("gauges"), playback: inputs.get("playback"), scenario: this.withScenario ? inputs.get("scenario") : null });
    this.tanks = (this.readings?.items ?? []).filter(({ id }) => id in STANDS).map((reading): Tank => {
      const old = before.get(reading.id), stand = STANDS[reading.id]!;
      return old ? Object.assign(old, { reading }) : {
        stand, side: stand.side, rise: MIDDLE, isSeated: true, rooms: [], reading, x: stand.at[0], y: stand.at[1], ground: { z0: 0, z1: 0 }, highlight: 0, grow: 0, footings: new Map(),
        // A new tank fills up from the bottom, except in the very first picture.
        level: reading.level === null ? null : isFirst ? reading.level : 0, average: reading.average, baseline: null, goal: { level: null, average: null, baseline: null },
      };
    });
    if (this.readings) this.contents.tint = liquidOf(this.readings.product);
    const [first] = this.withScenario ? changesOf(inputs.get("scenario")) : [];
    this.worst = first?.isWarned ? first.id : null;
    this.version++;
    this.aim();
    this.seen = "";
  }

  private aim() {
    for (const { goal, reading } of this.tanks) {
      goal.level = reading.level;
      // A scenario shows its two levels. A third mark beside them would only be taken for one of the two.
      goal.average = reading.scenario ? null : reading.average;
      goal.baseline = reading.scenario?.baseLevel ?? null;
    }
    this.isStale = true;
    this.engine.invalidate();
  }

  update(frame: Frame): boolean {
    const { scale, view, mix } = frame, shown = frame.shown(this.id) * mix.hex, withScenario = frame.shown("scenario") > 0.5;
    if (withScenario !== this.withScenario) { this.withScenario = withScenario; this.refresh(); }
    const isBusy = this.settle(frame), turn = (-view.bearing * Math.PI) / 180, km = groupKm(scale) / 2, away = 1 - appear(scale, GROUPS_UNTIL);
    const look = [scale, view.bearing, shown, this.tanks.length].join();
    if (look !== this.seen || this.isStale) {
      this.seen = look;
      this.isStale = false;
      const size = groupKm(scale) / unitKm(scale);
      this.tanks.forEach((tank, i) => {
        const { stand, reading, highlight, x, y } = tank, isBlank = tank.level === null;
        this.stand(tank, scale);
        tank.grow = shown * (stand.isRegion ? away : 1);
        this.contents.set(i, tank);
        // A tank without data has no steel either: only its outline is drawn.
        this.shells.set(i, { x, y, ground: tank.ground, size, turn, highlight, lamps: isBlank ? 0 : 1, to: isBlank ? 1e-9 : stand.isRegion ? GROUPS_UNTIL : 1e9, alarm: reading.scenario && this.worst === reading.id ? 1 : 0 });
      });
      this.shells.count = this.contents.count = this.tanks.length;
      this.tie(km);
    }
    this.contents.object.visible = shown > 0.004 && this.tanks.length > 0;
    this.contents.update(frame, km, turn);
    this.tethers.update(frame, shown);
    return this.shells.update(frame, shown) || isBusy;
  }

  /** Let levels, marks and light glide to where they belong. Returns true while one still moves. */
  private settle(frame: Frame): boolean {
    const isPlaying = this.readings?.isPlaying ?? false, ease = frame.animate && !isPlaying ? 1 - Math.exp(-frame.dt / SETTLE) : 1, step = frame.animate ? frame.dt / FADE : 1;
    const selected = this.inputs.get("selected"), pointed = this.inputs.get("pointed");
    let isBusy = false;
    const glide = (now: number | null, goal: number | null) => {
      if (now === goal) return goal;
      this.isStale = true;
      if (now === null || goal === null || Math.abs(goal - now) < 5e-4) return goal;
      isBusy = true;
      return now + (goal - now) * ease;
    };
    for (const tank of this.tanks) {
      const { goal, reading: { id } } = tank;
      tank.level = glide(tank.level, goal.level);
      tank.average = glide(tank.average, goal.average);
      tank.baseline = glide(tank.baseline, goal.baseline);
      const light = selected?.kind === "storage" && selected.id === id ? 1 : this.hovered === id || (pointed?.kind === "storage" && pointed.id === id) ? 0.6 : 0;
      if (light === tank.highlight) continue;
      this.isStale = true;
      tank.highlight = Math.abs(light - tank.highlight) <= step ? light : tank.highlight + Math.sign(light - tank.highlight) * step;
      isBusy ||= tank.highlight !== light;
    }
    return isBusy;
  }

  /** Put a tank on its footing. The heights at two neighbouring steps of the scale are blended, so nothing jumps while zooming. */
  private stand({ stand, ground, footings }: Tank, scale: number) {
    const at = Math.log2(scale) / STEP, low = Math.floor(at), t = at - low;
    const of = (step: number) => {
      let found = footings.get(step);
      if (!found) footings.set(step, (found = footing(this.world, stand.at, 2 ** (step * STEP))));
      return found;
    };
    const a = of(low), b = of(low + 1);
    ground.z0 = a.z0 + (b.z0 - a.z0) * t;
    ground.z1 = a.z1 + (b.z1 - a.z1) * t;
  }

  /**
   * Lines from a tank to the real places that it speaks for. They begin at the edge of its base, and stay quiet among the
   * pipelines until the reader points at the tank.
   */
  private tie(km: number) {
    this.tethers.start();
    for (const { stand, x, y, ground, level, highlight } of this.tanks) {
      const strength = level === null ? 0.5 : 1 + highlight;
      for (const [sx, sy] of stand.sites ?? []) this.tethers.add(x, y, ground, sx, sy, this.world.ground(sx, sy), strength, Math.min(1, (km * 0.92) / Math.hypot(sx - x, sy - y)));
    }
  }

  // Words

  /**
   * True while this layer writes the names and figures of the regions, so that the plain names step back: beside the tanks,
   * and in Fundamentals as large quiet figures where no measure is on the plates.
   */
  isWritten(frame: Frame) {
    const { mix, shown } = frame;
    return this.tanks.length > 0 && shown(this.id) * (mix.hex + mix.fundamentals) > 0.35 && (mix.hex >= 0.5 || !this.engine.get<MeasureLayer>("measure")?.isWritten(frame));
  }

  /** True when a region tells its part of the scenario here, so nobody else has to. */
  tells(id: string, frame: Frame) { return this.isWritten(frame) && this.tanks.some((t) => t.reading.id === id && t.reading.scenario !== null && (frame.mix.hex < 0.5 || t.grow > 0.5)); }

  /** Pixels that a tank covers around a point on its axis, `rise` of the way up the wall: to each side, up and down. */
  private coverOf({ scale, view }: Frame, rise: number): [side: number, up: number, down: number] {
    const px = (groupKm(scale) / 2) * scale, tilt = (view.pitch * Math.PI) / 180;
    return [px * 0.74, px * (Math.sin(tilt) * TANK.rim * (1 - rise) + Math.cos(tilt) * TANK.outer), px * (Math.sin(tilt) * TANK.rim * rise + Math.cos(tilt) * 0.8)];
  }

  /** Find a free place for every text beside its tank. This is done while the map rests, so no text changes its place on the way. */
  private seat(frame: Frame, unit: string) {
    const { camera, scale, detail, view } = frame, { left, right, top, bottom } = camera.padding, relief = shared.uRelief.value;
    const shown = this.tanks.filter(({ grow }) => grow > 0.5), plate = this.engine.get<ScenarioLayer>("scenario")?.plateAtSea(frame) ?? null, form = formAt(scale);
    if (this.measured !== `${this.version} ${form}`) {
      this.measured = `${this.version} ${form}`;
      for (const tank of this.tanks) tank.rooms = CUTS.map((cut) => sizeOf(tank.stand, tank.reading, unit, form, cut));
    }
    const key = [view.x, view.y, scale, view.bearing, view.pitch, camera.groundZ, camera.width, camera.height, left, right, top, bottom, detail, relief, ...(plate ? Object.values(plate.box).map(Math.round) : []), ...shown.map(({ reading: { id }, rooms }) => `${id} ${rooms[0]!.wide} ${rooms[0]!.high}`)].join();
    if (key === this.seated) return;
    this.seated = key;
    const km = groupKm(scale) / 2, start = km * scale * BESIDE + APART, wall = km * scale * TANK.rim * Math.sin((view.pitch * Math.PI) / 180), [side, up, down] = this.coverOf(frame, 0);
    const at = shown.map(({ x, y, ground: { z0, z1 } }) => (rise: number) => camera.screenOf(x, y, (z0 + (z1 - z0) * detail + km * TANK.rim * rise) * relief));
    const texts = (cut: Cut) => shown.map(({ stand, rooms }, i): Text => ({
      usual: stand.side,
      boxAt: (way, step) => {
        // Seen from above a tank has no wall along which a text could move. It would drift away over the map.
        if (Math.abs(step) > 1.5 * wall) return null;
        const room = rooms[cut]!;
        const { x, y } = at[i]!(step ? MIDDLE + step / wall : MIDDLE), x0 = way === "right" ? x + start : x - start - room.wide;
        return { x0, y0: y - room.high / 2, x1: x0 + room.wide, y1: y + room.high / 2 };
      },
    }));
    const tanks = at.map((place): Room => { const { x, y } = place(0); return { x0: x - side, y0: y - up, x1: x + side, y1: y + down }; });
    const map = { x0: left + EDGE, y0: top + EDGE, x1: camera.width - right - EDGE, y1: camera.height - bottom - EDGE };
    let seats: Seat[] = [], most = -1;
    // Shorter texts only on a small map, and only as far as more of them then find a place: one at the edge of the screen never does.
    for (const cut of form === "whole" ? [0] as const : CUTS) {
      const found = seatsFor(texts(cut), tanks, map, plate ? [plate.box] : []), count = found.filter(({ isFree }) => isFree).length;
      if (count > most) { seats = found; most = count; this.cut = cut; }
      if (most === shown.length) break;
    }
    seats.forEach(({ side, up, isFree }, i) => Object.assign(shown[i]!, { side, rise: up ? MIDDLE + up / wall : MIDDLE, isSeated: isFree }));
    this.written.key = "";
  }

  labels(frame: Frame): readonly Label[] {
    const { readings } = this, { mix, scale, moving } = frame, isHex = mix.hex >= 0.5;
    if (!readings || !this.isWritten(frame)) return NOTHING;
    if (isHex && !moving) this.seat(frame, readings.unit);
    const form = formAt(scale), isLarge = !isHex && scale >= GROUP_TEXTS.large, selected = this.inputs.get("selected"), chosen = selected?.kind === "storage" ? selected.id : this.hovered;
    const key = [this.version, isHex, form, isLarge, !isHex && scale < ASIDE_UNTIL, chosen].join();
    if (key !== this.written.key) {
      this.written = {
        key,
        list: this.tanks.filter(({ reading: { id } }) => isHex || isRegion(id)).map(({ stand, side, isSeated, reading }): Label => {
          const { id, value, scenario } = reading, beside: Partial<Label> = { align: side === "right" ? "left" : "right", to: stand.isRegion ? GROUPS_UNTIL : undefined };
          return {
            id, kind: value === null && !scenario ? "note" : isLarge ? "figure" : "value", ...wordsOf(stand, reading, readings.unit, form, isHex ? this.cut : 0), strong: id === chosen || undefined,
            priority: PRIORITY.value + (stand.isRegion ? 40 : 20) - (isSeated ? 0 : 15), ...(isHex ? { x: stand.at[0], y: stand.at[1], ...beside } : plateOf(id as RegionCode, scale)),
          };
        }),
      };
    }
    if (isHex) {
      // The text stands beside the tank. No other name may be written over the tank.
      const km = groupKm(scale) / 2, rises = new Map(this.tanks.map(({ reading: { id }, rise }) => [id, rise]));
      for (const label of this.written.list) { const rise = rises.get(label.id)!; Object.assign(label, { z: km * TANK.rim * rise, away: km * scale * BESIDE, covers: this.coverOf(frame, rise) }); }
    }
    return this.written.list;
  }

  card({ id }: Pick<Hit, "id">): Card | null {
    const tank = this.tanks.find(({ reading }) => reading.id === id);
    return tank && this.readings ? cardOf(tank.stand, tank.reading, this.readings, fromAbove(this.engine.camera.view.pitch) > 0.5) : null;
  }

  // Pointer and list

  pick(px: number, py: number, frame: Frame): Hit | null {
    const isHex = frame.mix.hex >= 0.5;
    let best: Hit | null = null;
    for (const tank of this.tanks) {
      const { stand, grow, reading: { id } } = tank;
      if (isHex ? grow < 0.5 : !isRegion(id)) continue;
      const gap = isHex ? this.gapTo(tank, px, py, frame) : 0;
      // A plant that stands in front of the tank should win at its own middle.
      const distance = gap < 0 ? gap * 8 : isOnText(this.engine, this.id, id, px, py) ? ON_TEXT : Infinity;
      if (distance >= (best?.distance ?? Infinity)) continue;
      const [x, y] = isHex ? stand.at : REGIONS[id as RegionCode].at;
      best = { kind: "storage", layer: this.id, id, x, y, distance };
    }
    return best;
  }

  /** How far a pixel is from a tank, in its own size: below 0 on the wall or the base. */
  private gapTo({ x, y, ground: { z0, z1 } }: Tank, px: number, py: number, { camera, scale, detail, view }: Frame): number {
    const km = groupKm(scale) / 2, relief = shared.uRelief.value, squash = Math.max(Math.cos((view.pitch * Math.PI) / 180), 0.5), z = (z0 + (z1 - z0) * detail) * relief;
    const foot = camera.screenOf(x, y, z), head = camera.screenOf(x, y, z + TANK.rim * km), size = km * camera.scaleAt(foot.depth);
    const dx = head.x - foot.x, dy = head.y - foot.y, t = Math.min(1, Math.max(0, ((px - foot.x) * dx + (py - foot.y) * dy) / (dx * dx + dy * dy || 1)));
    const wall = Math.hypot(px - foot.x - dx * t, (py - foot.y - dy * t) / squash) / TANK.outer, base = Math.hypot(px - foot.x, (py - foot.y) / squash) / 0.9;
    return Math.min(wall, base) / size - 1;
  }

  /** The tanks in view, and in Fundamentals the regions whose figures stand on their plates. */
  list(frame: Frame): readonly Listed[] {
    const { readings } = this, { mix, bounds: [x0, y0, x1, y1] } = frame, isHex = mix.hex >= 0.5;
    if (!readings || (!isHex && !this.isWritten(frame))) return [];
    return this.tanks.flatMap(({ grow, stand, reading }): Listed[] => {
      const { id, value } = reading, [x, y] = isHex || !isRegion(id) ? stand.at : REGIONS[id].at;
      if ((isHex ? grow <= 0.5 : !isRegion(id)) || x < x0 || x > x1 || y < y0 || y > y1) return [];
      const { main, second, third } = textOf(reading, readings.unit);
      return [{ hit: { kind: "storage", layer: this.id, id, x, y, distance: 0 }, name: `Stocks, ${stand.name.replace("  ", " ")}`, size: [main, second, third].filter(Boolean).join(", "), weight: (value ?? 0) * 1e5 }];
    });
  }

  dispose() {
    for (const stop of this.unhook) stop();
    this.shells.dispose();
    this.contents.dispose();
    this.tethers.dispose();
  }
}

const NOTHING: readonly Label[] = [];
/** Where a text stands beside its tank: near the middle of the wall, as a share of its height, and just outside the base, in half-widths of it. */
const MIDDLE = 0.45, BESIDE = 0.88;
/** Pixels: the height of each line of a text, and the step between a thing and the text beside it. */
const LINES = { name: 16, figure: 15, second: 14, third: 15 }, APART = 7;
/** Steps in which the text of a scenario gets shorter: all of it, the figure and its change, the figure alone. */
const CUTS = [0, 1, 2] as const;
type Cut = (typeof CUTS)[number];

/** Where the figure of a region stands in Fundamentals. From afar the smallest regions cannot hold it, so it stands beside them, as measures do. */
function plateOf(id: RegionCode, scale: number): Pick<Label, "x" | "y" | "leader"> {
  const { at, aside } = REGIONS[id], isBeside = aside !== undefined && scale < ASIDE_UNTIL, [x, y] = isBeside ? aside : at;
  return { x, y, leader: isBeside ? at : undefined };
}

const formAt = (scale: number): Form => (scale >= GROUP_TEXTS.whole ? "whole" : scale >= GROUP_TEXTS.short ? "short" : "tiny");

/** The text beside a tank. On the smallest maps the name stands before the deviation, so two lines are enough. */
function wordsOf({ name, short }: Stand, reading: Reading, unit: string, form: Form, cut: Cut): Pick<Label, "text" | "detail"> {
  const { main, second, third, least } = textOf(reading, unit, form);
  if (cut && least) return { text: `${short}  Scenario\n${main}`, detail: cut === 1 ? least : undefined };
  if (form === "tiny" && second && !third) return { text: main, detail: `${short} ${second}` };
  return { text: `${form === "whole" ? name : short}\n${main}`, detail: third ? `${second}\n${third}` : second };
}

/** Pixels that this text takes up. It gets room for the widest week, so it never looks for another place while history plays. */
function sizeOf(stand: Stand, reading: Reading, unit: string, form: Form, cut: Cut): Size {
  const { text, detail = "" } = wordsOf(stand, reading, unit, form, cut), [main, name = ""] = text.split("\n").reverse() as [string, string?], [second, third = ""] = detail.split("\n") as [string, string?];
  const before = name ? "" : `${stand.short} `, wide = Math.max(name.length * 5.9, Math.max(main.length, withUnit(reading.high, unit).length) * 9, Math.max(second.length, before.length + deviationText(-99.9, form).length) * 6.4, third.length * 5);
  return { wide, high: (name ? LINES.name : 0) + LINES.figure + (detail || !name ? LINES.second : 0) + (third ? LINES.third : 0) };
}

/** What the drawing means: a level behind glass, or, seen from above, an arc round the roof. */
function meaningOf({ isRegion }: Stand, { level, scenario }: Reading, years: number, isAbove: boolean): string {
  if (scenario) return `${noteOf(scenario.day)} ${isAbove ? "The striped arc on the roof is the scenario, and the dashed line across it" : "The striped level is the scenario, and the dashed line across the glass"} is the level without it.`;
  if (level === null) return "No figure is reported for this week, so the tank stays empty.";
  const scale = isAbove ? `The ring on the roof fills clockwise, from the lowest week of ${years} years at the lower left to the highest at the lower right.` : `The bottom of the glass is the lowest week of ${years} years and the top is the highest.`;
  return `${scale} The pale line marks the 5-year average.${isRegion ? " The tank stands for the region, not for one site." : ""}`;
}

/** Facts about one tank. Every figure keeps its unit, its week and its source. `isAbove`: the reader looks straight down on it. */
export function cardOf(stand: Stand, reading: Reading, { unit, years }: Readings, isAbove = false): Card {
  const { value, deviation, stock, low, high, average, scenario, week, evidence, ref } = reading, cover = scenario ? null : reading.cover, rows: Card["rows"] = [];
  // In a scenario the card holds figures for two dates, so each says its own.
  rows.push(scenario ? { name: "Reported stock", value: exact(value, unit), detail: value === null ? undefined : `Week to ${day(week)}` } : { name: "Stock", value: exact(value, unit) });
  if (scenario) rows.push(...scenarioRows(scenario, unit));
  if (stock?.change !== null && stock?.change !== undefined) rows.push({ name: "Change on the week", value: `${delta(stock.change, unit, unit === "MMbbl" ? 3 : undefined)} ${unit}` });
  if (deviation !== null) {
    rows.push({ name: "Against the 5-year average", value: `${delta(deviation, "%")}%`, detail: stock?.avg !== null && stock?.avg !== undefined ? `The average for the same week is ${exact(stock.avg, unit)}.` : undefined });
  }
  if (low !== null && high !== null) {
    const place = placeOf(value, low, high), outside = !scenario && average !== null && (average < 0 || average > 1);
    rows.push({
      name: `${years}-year range`, value: `${num(low, unit, 3)} to ${exact(high, unit)}`,
      detail: `${place === null ? "" : `This week stands ${place} of the way up. `}${outside ? `The 5-year average lies ${average! < 0 ? "below" : "above"} this range, so its mark stops at the end.` : ""}`.trim() || undefined,
    });
  }
  if (cover) {
    // EIA reports flows for the East Coast as a whole. Its parts then show the days of all of it, and say so.
    const { label, region, days } = cover, isWide = region !== reading.id, average = typeof days.avg === "number" ? ` The average for the same week is ${withUnit(days.avg, days.unit)}.` : "";
    rows.push({ name: isWide && isRegion(region) ? `${label}, all of ${paddOf(region).replace(" ", "\u00a0")}` : label, value: withUnit(days.value, days.unit), detail: `${days.note ?? ""}${average}${days.data_class === "ESTIMATED" ? " BARREL estimates it." : ""}`.trim() });
  }
  return {
    title: stand.title, subtitle: stand.isRegion ? `${stand.name.split("  ")[1]}: stocks of the whole region` : stand.subtitle,
    evidence: scenario ? "estimated" : evidence, rows,
    note: meaningOf(stand, reading, years, isAbove),
    period: scenario?.day ? day(scenario.day) : week ? `Week to ${day(week)}` : undefined, source: `EIA, Weekly Petroleum Status Report${cover?.days.data_class === "ESTIMATED" ? " and Petroleum Supply Monthly" : ""}${scenario ? `; ${MODEL}` : ""}`, ref: ref ?? undefined,
  };
}

/** Share of the way from the lowest to the highest week, in words that fit a sentence. */
function placeOf(value: number | null, low: number, high: number): string | null {
  if (value === null || !(high > low)) return null;
  return `${Math.round((100 * (value - low)) / (high - low))}%`;
}
