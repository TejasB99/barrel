import { Group } from "three";
import { day, delta } from "../../ui/format";
import { GROUP_TEXTS, GROUPS_UNTIL } from "../engine/detail";
import { project, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import { Symbols } from "../engine/symbols";
import type { Card, Frame, Hit, Label, Layer, Listed } from "../engine/types";
import type { World } from "../engine/world";
import type { MeasureLayer } from "../flat/measure";
import type { RegionPicker } from "../flat/picking";
import { ASIDE_UNTIL, isRegion, REGIONS } from "../flat/regions";
import type { Inputs, ScenarioImpact } from "../inputs";
import { ALARM } from "../palette";
import type { SceneContext } from "../scene";
import type { Site, SiteGroup } from "../sites/points";
import { portGroups } from "../sites/ports";
import { terminalGroups } from "../sites/terminals";
import { changesOf, impactText, type Change } from "./impact";
import { exact } from "./levels";
import { boxOf, isOnText, ON_PLATE, ON_TEXT } from "./pointer";
import type { Room } from "./seats";
import { STANDS } from "./stands";
import type { StorageLayer } from "./storage";

/** A port or terminal that the scenario limits, with its place on the map. */
interface Limit { id: string; kind: "port" | "terminal"; share: number; name: string; at: XY }

/** Pixels across the ring round a limited site. */
const RING = 19;
/** Pixels round the middle of a ring that no name may cover. Two limited sites can lie side by side, as at Houston. */
const ROOM = RING / 2 + 1;
/** Pixels between the middle of a region and its text: over the beacon, or over the figure that another layer writes there. */
const LIFT = 12, OVER_FIGURE = 38;
/** Pixels round the middle of the beacon that its own text leaves free. */
const BEACON = 8;
/** Pixels of a plate as the label board measures it: beside its text, and from top to bottom with three lines. */
const PLATE = { sides: 30, high: 68 };
/**
 * The model gives the East Coast as a whole. In Hex World the tanks of its three parts fill the land, and in Fundamentals
 * the region is narrower than its text. So its figures stand at sea, with a line to the middle of the region. On a small
 * map with tanks the open water farther south has more room.
 */
const WHOLE = "P1", OFF_COAST = project(-73.7, 36.9), OFF_GEORGIA = project(-73.9, 30.9);

const offCoast = (scale: number) => (scale < GROUP_TEXTS.whole ? OFF_GEORGIA : OFF_COAST);

const percent = (share: number) => `${Math.round(share * 100)}%`;

/**
 * What a scenario adds to the map apart from the tanks, which show their own two levels: a thin dashed line round every
 * region whose stocks fall, the two figures of a region where no tank tells them, and a ring round each limited port or
 * terminal. The pipeline layer marks limited pipelines itself. All of it is model output and drawn in that style.
 */
export class ScenarioLayer implements Layer {
  readonly id = "scenario";
  readonly object = new Group();
  private readonly world: World;
  private readonly inputs: Inputs;
  private readonly engine: SceneContext["engine"];
  private readonly unhook: (() => void)[];
  private changes: Change[] = [];
  private limits: Limit[] = [];
  /** One beacon for the region that loses most, then two rings for each limit. */
  private symbols: Symbols | null = null;
  /** Regions whose figures no tank tells in this picture, and limits whose site does not say it itself. */
  private told: Change[] = [];
  private lone: Limit[] = [];
  private written: { key: string; list: Label[] } = { key: "", list: [] };

  constructor({ engine, world, inputs }: SceneContext) {
    this.engine = engine;
    this.world = world;
    this.inputs = inputs;
    this.unhook = [inputs.on("scenario", (scenario) => this.read(scenario)), inputs.on("gauges", () => { this.written.key = ""; })];
  }

  private read(scenario: ScenarioImpact | null) {
    this.changes = changesOf(scenario);
    this.limits = [];
    this.build();
    const wanted = scenario?.limits.filter((l) => l.share > 0 && l.kind !== "pipeline") ?? [];
    if (wanted.length) void this.find(wanted, scenario!);
  }

  /** Ports and terminals keep their names and places in their own files. Read them only when a scenario asks for one. */
  private async find(wanted: ScenarioImpact["limits"], scenario: ScenarioImpact) {
    const found = await Promise.all([limitsOf("port", wanted, portGroups(this.world)), limitsOf("terminal", wanted, terminalGroups(this.world))]);
    if (this.inputs.get("scenario") !== scenario) return;
    this.limits = found.flat();
    this.build();
  }

  private build() {
    this.symbols?.dispose();
    this.object.clear();
    this.symbols = null;
    this.written.key = "";
    const { changes: [worst], limits, world } = this;
    if (!worst?.isWarned && !limits.length) return this.engine.invalidate();
    this.symbols = new Symbols(1 + 2 * limits.length);
    this.object.add(this.symbols.object);
    const [x, y] = worst ? placeOf(worst.id) : [0, 0];
    this.symbols.set(0, { shape: "disc", x, y, ground: world.ground(x, y), size: 5, fill: ALARM, alarm: 1, opacity: 0 });
    limits.forEach(({ at: [x, y], share }, i) => {
      const ring = { shape: "ring" as const, x, y, ground: world.ground(x, y), size: RING, fill: null, opacity: 0 };
      this.symbols!.set(1 + 2 * i, { ...ring, outline: "#c3ced3", width: 1.4 });
      this.symbols!.set(2 + 2 * i, { ...ring, outline: ALARM, width: 2.6, gap: 1 - share });
    });
    this.engine.invalidate();
  }

  update(frame: Frame): boolean {
    // A scenario starts from the latest week and says nothing about the past, so it steps back while history plays.
    const { engine, changes, inputs } = this, shown = inputs.get("playback") ? 0 : frame.shown(this.id);
    engine.get<RegionPicker>("regions")?.warn(shown > 0.5 ? changes.filter((c) => c.isWarned).map((c) => c.id) : []);
    if (!shown || (!changes.length && !this.limits.length)) {
      this.object.visible = false;
      this.told = [];
      this.lone = [];
      return false;
    }
    this.object.visible = true;
    const tanks = engine.get<StorageLayer>("storage"), isWritten = inputs.get("measure")?.isScenario && engine.get<MeasureLayer>("measure")?.isWritten(frame);
    // Where the regions wear the effect as their colour, their own figures tell it already.
    this.told = isWritten ? [] : changes.filter(({ id }) => isRegion(id) && !tanks?.tells(id, frame));
    const { symbols } = this;
    if (!symbols) return false;
    symbols.set(0, { opacity: this.told[0] === changes[0] && changes[0]?.isWarned ? 1 : 0 });
    if (this.limits.length) {
      const said = new Set((["ports", "terminals"] as const).flatMap((id) => (frame.shown(id) > 0.5 ? engine.get(id)?.list?.(frame) ?? [] : [])).map(({ hit }) => `${hit.kind} ${hit.id}`));
      this.lone = this.limits.filter(({ kind, id }) => !said.has(`${kind} ${id}`));
      this.limits.forEach((limit, i) => {
        const isLone = this.lone.includes(limit);
        symbols.set(1 + 2 * i, { opacity: isLone ? 0.4 : 0 });
        symbols.set(2 + 2 * i, { opacity: isLone ? 1 : 0 });
      });
    }
    return symbols.update(frame, shown);
  }

  labels(frame: Frame): readonly Label[] {
    // Among forests, borders and moving oil only a plate stays readable. The empty regions of Fundamentals need none.
    const { told, lone } = this, unit = this.inputs.get("gauges")?.unit ?? "MMbbl", isOver = this.isOverFigure(frame), isPlain = this.isPlain(frame), isLarge = isPlain && frame.scale >= GROUP_TEXTS.large, sea = this.plateAtSea(frame)?.at ?? (isPlain && frame.scale < ASIDE_UNTIL ? OFF_COAST : undefined);
    const key = `${isPlain},${isLarge},${isOver},${sea},${unit},${told.map((c) => c.id)},${lone.map((l) => l.id)}`;
    if (key === this.written.key) return this.written.list;
    this.written = {
      key,
      list: [
        ...told.map((change, i): Label => {
          const { main, by, second } = impactText(change, unit), [x, y] = placeOf(change.id), { name } = STANDS[change.id]!, isWarned = change.isWarned || undefined;
          const own = { id: change.id, kind: isLarge ? "figure" as const : "value" as const, mark: isWarned && ALARM, x, y, chip: !isPlain || undefined }, short = { text: `${name.split("  ")[0]}  Scenario\n${main}`, detail: by };
          // Where the figure below or the tanks beside it name the region already, its code is enough. At sea there is a line to it.
          if (sea && change.id === WHOLE) return { ...own, ...short, x: sea[0], y: sea[1], leader: [x, y], priority: PRIORITY.value + 60 };
          // What is reported keeps its place, and the model finds room beside it.
          if (isOver) return { ...own, ...short, lift: OVER_FIGURE, priority: PRIORITY.value - 1 - i };
          return { ...own, text: `${name}\n${main}`, detail: second, lift: LIFT, priority: PRIORITY.value + 60 - i, covers: isWarned && i === 0 ? [BEACON, BEACON, BEACON] : undefined };
        }),
        ...lone.map(({ id, name, share, at: [x, y] }): Label => ({ id: `limit ${id}`, kind: "asset", text: name, detail: `Scenario: ${percent(share)} less capacity`, mark: ALARM, x, y, covers: [ROOM, ROOM, ROOM], priority: PRIORITY.value })),
      ],
    };
    return this.written.list;
  }

  /** In Flows and under a measure, the middle of a region already carries a figure and the name. */
  private isOverFigure(frame: Frame) { return frame.mix.flows >= 0.5 || Boolean(this.engine.get<MeasureLayer>("measure")?.isWritten(frame)); }

  /** The empty plates of Fundamentals are calm enough for a text without a plate of its own. */
  private isPlain(frame: Frame) { return !this.isOverFigure(frame) && frame.mix.fundamentals >= 0.5; }

  /**
   * The plate with the figures of the whole East Coast while the tanks of its parts fill the land: the place where it
   * belongs, and its box on the screen. Else null. The texts of the tanks keep clear of it.
   */
  plateAtSea(frame: Frame): { at: XY; box: Room } | null {
    const change = frame.mix.hex >= 0.5 && frame.scale < GROUPS_UNTIL && this.engine.get<StorageLayer>("storage")?.isWritten(frame) ? this.told.find(({ id }) => id === WHOLE) : undefined;
    if (!change) return null;
    const { main, by } = impactText(change, this.inputs.get("gauges")?.unit ?? "MMbbl"), at = offCoast(frame.scale), { x, y } = frame.camera.screenOf(...at, 0);
    const wide = Math.max(main.length * 9, by.length * 6.35) + PLATE.sides, { high } = PLATE;
    // The label board may have moved it a little, to hide less.
    return { at, box: boxOf(this.engine, this.id, WHOLE) ?? { x0: x - wide / 2, y0: y - high / 2, x1: x + wide / 2, y1: y + high / 2 } };
  }

  /** Regions whose names stand beside their scenario figures, so that the plain names step back. */
  names(frame: Frame) { return frame.shown(this.id) > 0.35 ? this.told.map(({ id }) => id) : []; }

  pick(px: number, py: number, frame: Frame): Hit | null {
    const told = this.told.find(({ id }) => isOnText(this.engine, this.id, id, px, py)), [x, y] = told ? placeOf(told.id) : [0, 0];
    const text: Hit | null = told ? { kind: "storage", layer: this.id, id: told.id, x, y, distance: this.isPlain(frame) ? ON_TEXT : ON_PLATE } : null;
    const found = text?.distance === ON_PLATE ? null : this.symbols?.pick(px, py, frame, 3), limit = found && found.index > 0 ? this.limits[(found.index - 1) >> 1] : undefined;
    return limit && this.lone.includes(limit) ? this.hitOf(limit, found!.distance) : text;
  }

  private hitOf({ kind, id, at: [x, y] }: Limit, distance: number): Hit { return { kind, layer: this.id, id, x, y, distance }; }

  card({ kind, id }: Pick<Hit, "kind" | "id">): Card | null {
    const scenario = this.inputs.get("scenario"), about = { evidence: "estimated" as const, source: MODEL };
    if (!scenario) return null;
    const limit = this.limits.find((l) => l.kind === kind && l.id === id);
    if (limit) return { ...about, title: limit.name, subtitle: kind === "port" ? "Port" : "Terminal", rows: [{ name: "Capacity in the scenario", value: `${percent(limit.share)} less`, detail: scenario.name }], note: "An assumption or result of the scenario, not an observation." };
    const change = this.changes.find((c) => c.id === id), unit = this.inputs.get("gauges")?.unit ?? "MMbbl";
    return change ? { ...about, title: STANDS[id]!.title, subtitle: scenario.name, rows: scenarioRows(change, unit), note: noteOf(scenario.day), period: scenario.day && day(scenario.day) } : null;
  }

  list({ bounds: [x0, y0, x1, y1] }: Frame): readonly Listed[] {
    const unit = this.inputs.get("gauges")?.unit ?? "MMbbl", inView = ([x, y]: XY) => x > x0 && x < x1 && y > y0 && y < y1;
    return [
      ...this.told.filter(({ id }) => inView(placeOf(id))).map((change): Listed => {
        const { main, second } = impactText(change, unit), [x, y] = placeOf(change.id);
        return { hit: { kind: "storage", layer: this.id, id: change.id, x, y, distance: 0 }, name: `Stocks, ${STANDS[change.id]!.name.replace("  ", " ")}`, size: `${main}, ${second}`, weight: change.value * 1e5 };
      }),
      ...this.lone.filter(({ at }) => inView(at)).map((limit): Listed => ({ hit: this.hitOf(limit, 0), name: limit.name, size: `Scenario: ${percent(limit.share)} less capacity`, weight: 1e6 })),
    ];
  }

  dispose() {
    for (const stop of this.unhook) stop();
    this.symbols?.dispose();
  }
}

/** The limited sites of one kind. The lists of small docks and terminals are long and come last, so reading stops once all are found. */
async function limitsOf(kind: Limit["kind"], wanted: ScenarioImpact["limits"], groups: readonly SiteGroup[]): Promise<Limit[]> {
  const missing = new Map(wanted.filter((l) => l.kind === kind).map((l) => [l.id, l.share])), found: Limit[] = [];
  for (const group of groups) {
    if (!missing.size) break;
    let sites: Site[] = [];
    try { sites = await group.read(); } catch (error) { console.error(error); }
    for (const { id, name, x, y, real } of sites) {
      const share = missing.get(id);
      if (share === undefined) continue;
      missing.delete(id);
      found.push({ id, kind, share: Math.min(share, 1), name, at: real ?? [x, y] });
    }
  }
  return found;
}

const placeOf = (id: string): XY => (isRegion(id) ? REGIONS[id].at : STANDS[id]!.at);

/** What the two figures are, for the end of a card. The day is known when the stage gives it. */
export const noteOf = (date: string | undefined) => (date ? `Both model figures stand for ${day(date)}. They are not observations.` : "Model results, not observations. Both figures stand for the same day.");
export const MODEL = "BARREL scenario model";

/** The two figures of a region and the difference between them. Every card about a scenario shows these rows. */
export function scenarioRows({ base, value }: Pick<Change, "base" | "value">, unit: string): Card["rows"] {
  return [
    { name: "Without the scenario", value: exact(base, unit) },
    { name: "With the scenario", value: exact(value, unit), detail: `${delta(value - base, unit, unit === "MMbbl" ? 3 : undefined)} ${unit}, or ${delta(base > 0 ? (value / base - 1) * 100 : null, "%")}%` },
  ];
}
