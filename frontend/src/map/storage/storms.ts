import { Group } from "three";
import { mapFile } from "@/api/files";
import { day, num, shortDay, withUnit } from "../../ui/format";
import { HOME, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import { LineSet, type LineStyle } from "../engine/lines";
import { Symbols } from "../engine/symbols";
import type { Card, Frame, Hit, Label, Layer, Listed } from "../engine/types";
import type { World } from "../engine/world";
import type { Inputs, StormTrack } from "../inputs";
import type { SceneContext } from "../scene";
import { NearbyMarks } from "./nearby";
import { categoryOf, clock, daysOf, fallsAt, fixesOf, rankName, runsOf, sitesNear, stamp, strongest, type Fix, type StormFacts } from "./tracks";

/**
 * Look of a track from the weakest stage to category 5. Only the strongest storms come close to white, which nothing else
 * on the map does, so a track never takes the colour of a product or of a warning.
 */
const TONES = ["#61737f", "#7b8e9a", "#98a7af", "#b0bbbf", "#c6cac7", "#d9d7ce", "#ebe5d8"], WIDTHS = [0.8, 1, 1.3, 1.6, 1.9, 2.3, 2.7], OPACITY = [0.5, 0.62, 0.75, 0.8, 0.85, 0.9, 0.94];
const DOT = [2.8, 3.1, 3.5, 3.8, 4.2, 4.6, 5];
/** The part of the map that opens first, as a box. A name belongs there, not far out on the ocean where the storm may have been stronger. */
const VIEW = { x0: Math.min(...HOME.map(([x]) => x)), x1: Math.max(...HOME.map(([x]) => x)), y0: Math.min(...HOME.map(([, y]) => y)), y1: Math.max(...HOME.map(([, y]) => y)) };
const isInView = ({ at: [x, y] }: Fix) => x > VIEW.x0 && x < VIEW.x1 && y > VIEW.y0 && y < VIEW.y1;
/** Room of a name in that view, in km across and down. Many storms were strongest in the same part of the Gulf. */
const APART = [380, 170] as const;
/** Refineries closer to the selected track than this get a mark, in km. */
const REACH = 100;
/** Colour of whatever belongs to the present or to the reader's choice: an active system, and the refineries near a track. */
const BRIGHT = "#f7f2e6";
/** Pixels: the mark of an active system, half the room it takes, and the step of a name above or below its line. */
const SYSTEM = 27, ROOM = SYSTEM / 2 + 1, STEP = { name: 16, date: 9 };
/** The eye of that mark against its disc: wide open for a tropical storm, small for a hurricane, as on weather charts. */
const EYE = { storm: 0.72, hurricane: 0.34 };
/** Major hurricanes begin at this category. */
const MAJOR = 3;
/** East of this, in km on the map plane, names stand to the left of their point. To the right they would soon leave the screen. */
const EAST = 1900;
interface Storm { track: StormTrack; fixes: Fix[]; top: Fix; name: string; year: string; /** Report where the name stands. */ mark: Fix; anchor: XY; lines: string[] }

/** Tracks of past storms, and the systems that are active now. The stage chooses which: those of the season on screen. */
export class StormLayer implements Layer {
  readonly id = "storms";
  readonly object = new Group();
  private readonly engine: SceneContext["engine"];
  private readonly world: World;
  private readonly inputs: Inputs;
  private readonly unhook: (() => void)[];
  private storms: Storm[] = [];
  private lines: LineSet | null = null;
  /** Usual look of each line, to go back to after a mark. */
  private readonly looks = new Map<string, LineStyle>();
  private dots: Symbols | null = null;
  /** Number of the first active system among the dots. */
  private firstActive = 0;
  private readonly nearby: NearbyMarks;
  private facts: Map<string, StormFacts> | null = null;
  private isAsked = false;
  private isStale = true;
  private hovered: string | null = null;
  /** What is brought forward now, and the storm among it. An empty text means that new tracks have come and it has to be worked out again. */
  private marked: string | null = "";
  private markedId: string | null = null;
  private written: Label[] = [];
  /** The same with the room of the marks on refineries. */
  private all: { written: Label[]; rooms: readonly Label[]; list: readonly Label[] } = { written: [], rooms: [], list: [] };
  /** Turn of the map for which the names found their side. */
  private bearing = 0;

  constructor({ engine, world, inputs }: SceneContext) {
    this.engine = engine;
    this.world = world;
    this.inputs = inputs;
    this.nearby = new NearbyMarks(engine, BRIGHT);
    this.object.add(this.nearby.object);
    const again = () => { this.isStale = true; engine.invalidate(); }, mark = () => this.mark();
    this.unhook = [
      inputs.on("storms", again), inputs.on("selected", mark), inputs.on("pointed", mark), inputs.on("refineries", mark),
      engine.on("hover", (hit) => { this.hovered = hit?.layer === this.id ? hit.id : null; mark(); }),
    ];
  }

  /** The file with the nature of each report, landfalls and pressure. It is read once, when the reader first turns the layer on. */
  private async ask() {
    this.isAsked = true;
    try {
      const reply = await mapFile("storms.json");
      if (!reply.ok) throw new Error(`The storm tracks did not load (${reply.status}).`);
      const { features } = (await reply.json()) as { features: { properties: StormFacts & { id: string } }[] };
      this.facts = new Map(features.map(({ properties }) => [properties.id, properties]));
      this.isStale = true;
      this.engine.invalidate();
    } catch (error) {
      console.error(error);
      // Ask again, but not with every picture.
      setTimeout(() => { this.isAsked = false; this.engine.invalidate(); }, 10_000);
    }
  }

  private build() {
    this.isStale = false;
    this.clear();
    const { world } = this;
    this.storms = (this.inputs.get("storms") ?? []).filter(({ points }) => points.length).map((track): Storm => {
      const fixes = fixesOf(track, this.facts?.get(track.id)), top = strongest(fixes)!, mark = track.active ? fixes.at(-1)! : top;
      return { track, fixes, top, name: track.name, year: top.time.slice(0, 4), mark, anchor: mark.at, lines: [] };
    });
    // The strongest are drawn last, so they lie on top.
    this.storms.sort((a, b) => a.top.wind - b.top.wind);
    // Their names stand where they were strongest in view, unless an active system or the name of a stronger storm is there.
    const taken = this.storms.filter(({ track }) => track.active).map(({ anchor }) => anchor), isFree = ({ at: [x, y] }: Fix) => taken.every(([tx, ty]) => Math.abs(tx - x) > APART[0] || Math.abs(ty - y) > APART[1]);
    for (const storm of [...this.storms].reverse()) if (!storm.track.active) {
      const inView = storm.fixes.filter(isInView);
      storm.mark = strongest(inView.filter(isFree)) ?? strongest(inView) ?? storm.top;
      taken.push(storm.anchor = storm.mark.at);
    }
    const all = this.storms.flatMap((storm) => runsOf(storm.fixes).map(({ category, points }, i) => {
      const id = `${storm.track.id}#${i}`, k = category + 1, look: LineStyle = { color: TONES[k]!, width: WIDTHS[k]!, opacity: OPACITY[k]!, casing: 1.4 };
      storm.lines.push(id);
      this.looks.set(id, look);
      return { id, points, ...look };
    }));
    this.lines = new LineSet(all, { world, bias: 14, order: 0 });
    const active = this.storms.filter(({ track }) => track.active), days = this.storms.flatMap(({ track, fixes, mark }) => daysOf(fixes).filter((fix) => !track.active || fix !== mark));
    const dots = this.dotsFor(days.length + active.length);
    days.forEach(({ at: [x, y], category }, i) => dots.set(i, { shape: "disc", x, y, ground: world.ground(x, y), size: DOT[category + 1]!, fill: TONES[category + 1]! }));
    // An active system carries the mark of weather charts. It stands where it was last reported.
    this.firstActive = days.length;
    active.forEach(({ anchor: [x, y], fixes }, i) => {
      dots.set(days.length + i, { shape: "storm", x, y, ground: world.ground(x, y), size: SYSTEM, fill: BRIGHT, stretch: fixes.at(-1)!.category > 0 ? EYE.hurricane : EYE.storm });
    });
    this.object.add(this.lines.object);
    this.marked = "";
    this.mark();
  }

  /**
   * An empty set of dots with room for so many. One set serves all seasons: history brings new tracks with every report, and
   * a new set each time would make the graphics chip translate the same shader again, which stops the map for a moment.
   */
  private dotsFor(count: number): Symbols {
    if (!this.dots || this.dots.capacity < count) {
      this.dots?.object.removeFromParent();
      this.dots?.dispose();
      this.dots = new Symbols(Math.max(2 * count, 200), { casing: 1.4, order: 1 });
      this.object.add(this.dots.object);
    }
    this.dots.count = 0;
    return this.dots;
  }

  /** Bring one storm forward: the selected one, or the one under the pointer. Its dots get dates, and refineries close to it a mark. */
  private mark() {
    const { inputs, engine } = this, selected = inputs.get("selected"), pointed = inputs.get("pointed");
    const id = this.hovered ?? (pointed?.kind === "storm" ? pointed.id : selected?.kind === "storm" ? selected.id : null), storm = this.storms.find((s) => s.track.id === id);
    const key = storm ? `${id} ${inputs.get("refineries")?.refineries.length ?? 0}` : null;
    if (key === this.marked) return;
    this.marked = key;
    this.markedId = storm?.track.id ?? null;
    for (const { lines } of this.storms) for (const line of lines) {
      const look = this.looks.get(line)!, isOn = storm?.lines.includes(line);
      this.lines?.style(line, !storm ? { ...look, glow: 0 } : isOn ? { opacity: 1, width: look.width + 0.8, glow: 5 } : { opacity: look.opacity! * 0.4, width: look.width, glow: 0 });
    }
    this.storms.filter(({ track }) => track.active).forEach((s, i) => this.dots?.set(this.firstActive + i, { highlight: s === storm ? 1 : 0 }));
    this.nearby.choose(storm ? sitesNear(storm.track, inputs.get("refineries")?.refineries ?? [], REACH).map(({ site }) => site.id) : []);
    this.write();
    engine.invalidate();
  }

  update(frame: Frame): boolean {
    const shown = frame.shown(this.id);
    this.object.visible = shown > 0;
    if (!shown) return false;
    if (!this.isAsked) void this.ask();
    if (this.isStale) this.build();
    const isMoving = this.lines!.update(frame, shown);
    this.dots!.update(frame, shown);
    this.nearby.update(frame, shown);
    return isMoving;
  }

  // Words

  private write() {
    this.written = this.storms.flatMap((storm): Label[] => {
      const { track: { id, active }, fixes, top, name, year, mark, anchor: [x, y] } = storm, last = fixes.at(-1)!, isMarked = this.markedId === id, rank = Math.max(top.category, -1) + 1;
      const own: Label = {
        id, kind: "asset", text: active ? name : `${name} ${year}`, x, y, strong: isMarked || undefined,
        detail: active ? `${withUnit(last.wind, "kt", 0)}, ${clock(last.time)}` : `${rankName(top.category)}, ${withUnit(top.wind, "kt", 0)}`,
        // The reader turned the layer on to see the great storms, so their names go before those of the industry below. Weaker ones fill the room that is left.
        priority: isMarked ? PRIORITY.selected : active ? PRIORITY.value : (top.category >= MAJOR ? PRIORITY.asset + 100 : PRIORITY.city) + 10 * rank,
        // An active system is the most urgent thing on the map, so its text has a plate and a place before all others.
        ...(active ? { covers: [ROOM, ROOM, ROOM] as const, chip: true, mark: BRIGHT } : this.beside(fixes, mark, STEP.name)),
      };
      const days = isMarked ? daysOf(fixes) : [];
      return [own, ...days.filter((fix) => fix !== mark).map((fix): Label => ({ id: `${id} ${fix.time}`, kind: "note", text: shortDay(fix.time), x: fix.at[0], y: fix.at[1], priority: PRIORITY.asset, ...this.beside(fixes, fix, STEP.date) }))];
    });
  }

  /** The free side of a track: to the right of a point, that is above a line that falls to the right and below one that rises. */
  private beside(fixes: readonly Fix[], fix: Fix, step: number): Pick<Label, "align" | "lift" | "away"> {
    const isLeft = fix.at[0] > EAST, isAbove = fallsAt(fixes, fix, this.bearing) !== isLeft;
    return { align: isLeft ? "right" : "left", lift: isAbove ? step : -step, away: 1 };
  }

  labels({ view }: Frame) {
    const bearing = Math.round(view.bearing);
    if (bearing !== this.bearing) { this.bearing = bearing; this.write(); }
    const { written, nearby: { rooms } } = this;
    if (written !== this.all.written || rooms !== this.all.rooms) this.all = { written, rooms, list: rooms.length ? [...written, ...rooms] : written };
    return this.all.list;
  }

  // Reader

  private hitOf({ track: { id }, anchor: [x, y] }: Storm, distance: number): Hit { return { kind: "storm", layer: this.id, id, x, y, distance }; }

  pick(px: number, py: number, frame: Frame): Hit | null {
    for (const storm of this.storms) if (storm.track.active) {
      const [x, y] = storm.anchor, { z0, z1 } = this.world.ground(x, y), at = frame.camera.screenOf(x, y, (z0 + (z1 - z0) * frame.detail) * frame.mix.hex);
      if (Math.hypot(at.x - px, at.y - py) < ROOM) return this.hitOf(storm, 0);
    }
    const hit = this.lines?.pick(px, py, frame, 6), storm = hit && this.storms.find(({ track }) => hit.id.startsWith(`${track.id}#`));
    // A site under the track is smaller and harder to hit, so it goes first.
    return storm ? { ...this.hitOf(storm, hit.distance + 3), x: hit.x, y: hit.y } : null;
  }

  path(id: string) { return this.storms.filter(({ track }) => track.id === id).map(({ fixes }) => fixes.map(({ at }) => at)); }

  card({ id }: Pick<Hit, "id">): Card | null {
    const storm = this.storms.find(({ track }) => track.id === id);
    if (!storm) return null;
    const plants = this.inputs.get("refineries")?.refineries;
    return stormCard(storm.track, storm.fixes, this.facts?.get(id), plants && sitesNear(storm.track, plants, REACH).map(({ site }) => site));
  }

  list({ bounds: [x0, y0, x1, y1] }: Frame): readonly Listed[] {
    return this.storms.filter(({ fixes }) => fixes.some(({ at: [x, y] }) => x > x0 && x < x1 && y > y0 && y < y1)).map((storm) => {
      const { track, name, year, top } = storm;
      return { hit: this.hitOf(storm, 0), name: track.active ? `${name}, active` : `${name} ${year}`, size: `${rankName(top.category)}, ${withUnit(top.wind, "kt", 0)}`, weight: top.wind * (track.active ? 1e5 : 1e3) };
    });
  }

  private clear() {
    this.lines?.dispose();
    this.lines?.object.removeFromParent();
    this.lines = null;
    this.looks.clear();
  }

  dispose() {
    for (const stop of this.unhook) stop();
    this.clear();
    this.dots?.dispose();
    this.nearby.dispose();
  }
}

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
const WARNING = "The map shows where the centre passed. It does not say whether any site was hit, damaged or shut.";

/** Facts about one storm. `plants` are the refineries near its track; null while they are not loaded. */
export function stormCard({ name, active, points, source }: StormTrack, fixes: readonly Fix[], facts?: StormFacts, plants?: readonly { capacity_bcd: number }[] | null): Card {
  const top = strongest(fixes)!, last = points.at(-1)!, first = points[0]!, rows: Card["rows"] = [];
  if (active) rows.push({ name: "Wind", value: withUnit(last[2], "kt", 0), detail: capital(rankName(categoryOf(last[2]))) }, { name: "Last reported position", value: `${num(Math.abs(last[1]), "", 1)}° ${last[1] < 0 ? "S" : "N"}, ${num(Math.abs(last[0]), "", 1)}° ${last[0] < 0 ? "W" : "E"}` });
  else rows.push({ name: "Highest wind", value: withUnit(top.wind, "kt", 0), detail: clock(top.time) });
  if (facts && typeof facts.min_pressure_mb === "number" && !active) rows.push({ name: "Lowest pressure", value: withUnit(facts.min_pressure_mb, "mb", 0) });
  // Only landfalls up to the date on screen: the track ends there too.
  const landfalls = (facts?.landfalls ?? []).filter(({ time }) => time <= last[3]);
  for (const { time, wind_kt, category, state } of landfalls.slice(-3)) rows.push({ name: `Landfall${state ? `, ${state}` : ""}`, value: withUnit(wind_kt, "kt", 0), detail: `${clock(time)}${category ? `, category ${category}` : ""}` });
  if (plants) {
    const total = plants.reduce((sum, p) => sum + p.capacity_bcd, 0) / 1000;
    rows.push({ name: `Refineries within ${REACH} km`, value: String(plants.length), detail: plants.length ? `${withUnit(total, "kb/d", 0)} of reported crude capacity. An open circle marks each.` : undefined });
  }
  return {
    // Not "now": while the reader replays the past, a storm is active on the date on screen.
    title: name, subtitle: active ? "Active system" : `${capital(rankName(top.category))} at its strongest`, evidence: "observed", rows,
    note: active ? `This is the last report, not a forecast. ${WARNING}` : WARNING,
    period: active ? stamp(last[3]) : `${shortDay(first[3])} to ${day(last[3])}`, source,
  };
}
