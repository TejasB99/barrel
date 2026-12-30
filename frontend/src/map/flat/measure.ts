import { Color, Group, Vector4 } from "three";
import type { XY } from "../engine/geo";
import { LAYERS } from "../engine/layers";
import { PRIORITY } from "../engine/labels";
import { shared } from "../engine/shading";
import type { Frame, Label, Layer } from "../engine/types";
import type { RegionMeasure } from "../inputs";
import type { Plate, TilesLayer } from "../terrain";
import type { Atlas } from "./atlas";
import { fill } from "./fill";
import { INK } from "./ink";
import { ASIDE_UNTIL, FINEST, REGIONS, SHORT_UNTIL, isRegion, paddOf, partsOf, type FineRegion, type RegionCode } from "./regions";
import { triangles } from "./shapes";

type Reading = RegionMeasure["regions"][string];

const EASE = 0.2;
/** Height of a plate in Fundamentals, in pixels before the tilt, so regions stand out alike at every scale. */
const RISE = 24, LOW = 4;

/**
 * How far the colours step back, 0 to 1. Close to a region one colour would fill the picture, shout at everything that
 * stands on it, and compare nothing. There it becomes a tint, and the bar beside the figure keeps the exact colour.
 */
function recede(scale: number): number {
  const t = Math.min(1, Math.max(0, Math.log2(scale / 1.15) / 1.7));
  return 0.8 * t * t * (3 - 2 * t);
}

const blank = new Color(INK.blank);

const PAINT = /* glsl */ `
uniform vec4 uTint[8]; // Colour of each region, and 1 when it has a reading.
uniform vec3 uHatch, uGround;
uniform float uBack;
void main() {
  vec4 tint = uTint[int(tagOf() + 0.5)];
  // No data: thin slanted lines, fixed to the ground. Their spacing doubles as the map zooms, so they stay even.
  float each = 8.0 / exp2(floor(log2(uScale) + 0.5)), at = (vWorld.x + vWorld.y) * 0.70711 / each;
  float width = max(fwidth(at), 1e-5), line = 1.0 - smoothstep(0.2, 1.1, abs(fract(at) - 0.5) / width);
  gl_FragColor = mix(vec4(uHatch, line), vec4(mix(tint.rgb, uGround, uBack) * (1.0 + hill() * 0.4), 1.0), tint.a);
  gl_FragColor.a *= uShown * handover();
  #include <colorspace_fragment>
}`;

/**
 * One colour for each reporting region: its true shape in Terminal, a plate of hexagons in Fundamentals. A region
 * without a reading is hatched and says "no data". It never takes a colour of the scale.
 */
export class MeasureLayer implements Layer {
  readonly id = "measure";
  readonly object = new Group();
  /** Height in km of each region as Fundamentals draws it now. Lines that cross a region need it. */
  readonly heights = new Map<FineRegion, number>(FINEST.map((code) => [code, 0]));
  private readonly tints = Array.from({ length: 8 }, () => new Vector4(0, 0, 0, 0));
  private readonly goals = Array.from({ length: 8 }, () => new Vector4(0, 0, 0, 0));
  private readonly flat;
  private readonly raised;
  private measure: RegionMeasure | null = null;
  /** The captions in their usual places, and where they stand now. */
  private usual: Label[] = [];
  private written: Label[] = [];
  private room: Room = "far";
  private strength = 0;
  private plated = "";

  constructor(private readonly atlas: Atlas) {
    const area = triangles(atlas.states.map(({ polygons, region }) => ({ polygons, tag: FINEST.indexOf(region as FineRegion) + 1 })));
    const uniforms = { uTint: { value: this.tints }, uHatch: { value: new Color(INK.hatch) }, uGround: { value: new Color(INK.land) }, uBack: { value: 0 } };
    // Under the lakes, coasts and borders of the flat map, so a coloured region keeps its crisp outline.
    this.flat = fill(area, PAINT, uniforms, 3.5);
    const below = new Group();
    below.renderOrder = Object.keys(LAYERS).indexOf("flatland");
    below.add(this.flat);
    atlas.shores.under(this.flat);
    // In Fundamentals the hexagons carry the colour. Only the hatch is drawn here, on the low plates.
    this.raised = fill(area, PAINT.replace("tint.a);", "tint.a); if (tint.a > 0.0) discard;").replace(" * handover()", ""), uniforms);
    this.object.add(below, this.raised);
  }

  /** Show a measure. Null removes it. */
  set(measure: RegionMeasure | null) {
    this.measure = measure;
    this.plated = "";
    FINEST.forEach((code, i) => {
      const reading = readingOf(this.measure, code), goal = this.goals[i + 1]!, tint = this.tints[i + 1]!;
      if (!reading) { goal.w = 0; return; }
      const { r, g, b } = new Color(reading.color);
      goal.set(r, g, b, 1);
      // A region that had no colour fades in from its own colour, not from black.
      if (tint.w === 0) tint.set(r, g, b, 0);
    });
    this.written = this.usual = captions(measure, this.room);
    this.atlas.engine.invalidate();
  }

  /** True while the regions carry their figures, so their plain names step back. */
  isWritten({ mix, shown }: Frame) { return this.measure !== null && shown(this.id) * (mix.terminal + mix.fundamentals) > 0.35; }

  /**
   * Close to a region, its usual place is out of view, and a coloured field without its figure says nothing. Then the
   * figure moves to the middle of the part that is in view, and stays there until that place leaves the screen too. It
   * gets a new id, so the label board fades it over and never lets it jump.
   */
  private follow(frame: Frame) {
    if (frame.moving || !this.written.length) return;
    const { camera } = frame, { padding, width, height } = camera, x0 = padding.left + 90, y0 = padding.top + 40, x1 = width - padding.right - 90, y1 = height - padding.bottom - 40;
    const isSeen = (x: number, y: number) => { const at = camera.screenOf(x, y, 0); return at.depth > 0 && at.x > x0 && at.x < x1 && at.y > y0 && at.y < y1; };
    // A figure that belongs beside its region goes back there as soon as it can. Inside, it would hide the region.
    const isAway = (label: Label, usual: Label) => label !== usual && usual.leader !== undefined && isSeen(usual.x, usual.y);
    const lost = this.written.filter((label, i) => !isSeen(label.x, label.y) || isAway(label, this.usual[i]!));
    if (!lost.length || x1 <= x0 || y1 <= y0) return;
    const seen = new Map<string, XY[]>(), COLUMNS = 12, ROWS = 8;
    for (let i = 0; i <= COLUMNS; i++) for (let j = 0; j <= ROWS; j++) {
      const at = camera.groundAt(x0 + ((x1 - x0) * i) / COLUMNS, y0 + ((y1 - y0) * j) / ROWS, 0), code = at && this.atlas.world.regionAt(...at);
      if (code) seen.set(code, [...(seen.get(code) ?? []), at]);
    }
    let isMoved = false;
    this.written = this.written.map((label, i) => {
      if (!lost.includes(label)) return label;
      const usual = this.usual[i]!, code = usual.id.split(" ")[0] as RegionCode, places = partsOf(code).flatMap((part) => seen.get(part) ?? []);
      const middle = [0, 1].map((k) => places.reduce((sum, p) => sum + p[k]!, 0) / places.length) as XY;
      const isHome = isSeen(usual.x, usual.y) || places.length < 8;
      const [x, y] = isHome ? [usual.x, usual.y] : places.reduce((a, b) => (Math.hypot(b[0] - middle[0], b[1] - middle[1]) < Math.hypot(a[0] - middle[0], a[1] - middle[1]) ? b : a));
      if (x === label.x && y === label.y) return label;
      isMoved = true;
      return isHome ? usual : { ...label, id: `${usual.id} ${Math.round(x)} ${Math.round(y)}`, x, y, leader: undefined };
    });
    if (isMoved) this.atlas.engine.invalidate();
  }

  /** In Fundamentals the hexagons carry the colours. Switched off, this layer still has to take them back. */
  isNeeded({ mix }: Frame) { return mix.fundamentals > 0; }

  update(frame: Frame): boolean {
    const goal = this.measure ? 1 : 0, step = frame.animate ? frame.dt / EASE : 1, { terminal, fundamentals } = frame.mix, shown = frame.shown(this.id) > 0 ? 1 : 0;
    this.strength = Math.abs(goal - this.strength) <= step ? goal : this.strength + Math.sign(goal - this.strength) * step;
    let busy = this.strength !== goal;
    this.tints.forEach((tint, i) => {
      const to = this.goals[i]!, gap = Math.max(Math.abs(to.x - tint.x), Math.abs(to.y - tint.y), Math.abs(to.z - tint.z), Math.abs(to.w - tint.w));
      if (gap === 0) return;
      if (gap < 0.004 || step >= 1) tint.copy(to);
      else { tint.lerp(to, Math.min(1, step * 1.6)); busy = true; }
    });
    this.flat.visible = terminal > 0 && this.strength > 0;
    this.flat.material.uniforms.uShown!.value = terminal * shown * this.strength;
    this.flat.material.uniforms.uBack!.value = recede(frame.scale);
    this.raised.visible = fundamentals > 0 && this.strength > 0;
    this.raised.material.uniforms.uShown!.value = fundamentals * shown * this.strength;
    if (fundamentals > 0) this.raise(frame);
    const room = roomAt(frame.scale, this.room);
    if (room !== this.room) { this.room = room; this.written = this.usual = captions(this.measure, room); }
    if (this.isWritten(frame)) this.follow(frame);
    return busy;
  }

  /** Tell the hexagons how high to stand, and learn how high they stand now. */
  private raise(frame: Frame) {
    const tiles = this.atlas.engine.get<TilesLayer>("tiles");
    if (!tiles) return;
    // Switched off, the measure takes its colours and its heights with it: a colour without its figure would say nothing.
    const measure = frame.shown(this.id) > 0 ? this.measure : null, step = Math.round(Math.log2(frame.scale) * 24), high = RISE / 2 ** (step / 24), low = LOW / 2 ** (step / 24), key = `${step} ${measure !== null}`;
    if (key !== this.plated) {
      this.plated = key;
      const plates = new Map<string, Plate>(), back = recede(2 ** (step / 24));
      for (const code of FINEST) {
        const reading = readingOf(measure, code);
        plates.set(code, { color: unlit(new Color(reading?.color ?? INK.blank).lerp(blank, back)), height: reading ? high : low });
      }
      tiles.setPlates(plates);
    }
    const settled = frame.mix.hex === 0;
    for (const code of FINEST) {
      const { at: [x, y] } = REGIONS[code];
      this.heights.set(code, settled ? tiles.heightAt(x, y, frame) / Math.max(shared.uRelief.value, 1e-3) : readingOf(measure, code) ? high : low);
    }
    this.raised.material.uniforms.uLift!.value = settled ? Math.min(...this.heights.values()) : low;
  }

  labels(frame: Frame) { return this.isWritten(frame) ? this.written : []; }

  dispose() {
    for (const { geometry, material } of [this.flat, this.raised]) { geometry.dispose(); material.dispose(); }
  }
}

/** The reading that covers a region: its own, or that of the whole East Coast. */
function readingOf(measure: RegionMeasure | null, code: FineRegion): Reading | undefined {
  return measure?.regions[code] ?? (code.length > 2 ? measure?.regions[code.slice(0, 2)] : undefined);
}

/** How much room the regions offer: hardly any in a small frame, too little for the smallest ones from far, or enough. */
export type Room = "tight" | "far" | "near";
/** Close to a limit the answer stays what it was. */
export function roomAt(scale: number, now: Room): Room {
  return scale < SHORT_UNTIL * (now === "tight" ? 1.04 : 0.96) ? "tight" : scale < ASIDE_UNTIL * (now === "near" ? 0.96 : 1.04) ? "far" : "near";
}

/** One block of text for each reading: region, figure, second line. */
export function captions(measure: RegionMeasure | null, room: Room): Label[] {
  if (!measure) return [];
  const { regions } = measure, block = (code: RegionCode, text: string, reading?: Reading): Label => {
    const { name, at, aside } = REGIONS[code], isBeside = aside !== undefined && room !== "near", [x, y] = isBeside ? aside : at, isShort = room === "tight";
    return {
      id: `${code} ${room}`, kind: reading ? "value" : "note", text: `${paddOf(code)}  ${isShort ? "" : name}\n${text}`, detail: isShort ? undefined : reading?.detail,
      mark: reading?.color, chip: true, x, y, leader: isBeside ? at : undefined, priority: PRIORITY.value,
    };
  };
  const known = Object.keys(regions).filter(isRegion), missing = FINEST.filter((code) => !readingOf(measure, code));
  // When the whole East Coast has no figure, one note says so, not three.
  const east = partsOf("P1"), blank: RegionCode[] = east.every((code) => missing.includes(code)) ? ["P1", ...missing.filter((code) => !east.includes(code))] : missing;
  return [...known.map((code) => block(code, regions[code]!.text, regions[code])), ...blank.map((code) => block(code, "no data"))];
}

/** The paint that looks like `color` on level ground in the evening light, so a plate matches its legend. */
function unlit(paint: Color): string {
  const { uSun, uSunColor, uSkyColor } = shared, up = uSun.value.z;
  paint.r /= uSunColor.value.r * up + uSkyColor.value.r;
  paint.g /= uSunColor.value.g * up + uSkyColor.value.g;
  paint.b /= uSunColor.value.b * up + uSkyColor.value.b;
  return `#${paint.getHexString()}`;
}
