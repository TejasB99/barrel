import { Color, DataTexture, FloatType, Group, RGBAFormat, type BufferGeometry, type Mesh, type ShaderMaterial } from "three";
import type { MapEngine } from "../engine/engine";
import { INSETS, insetAt, type Inset, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import { LAYERS } from "../engine/layers";
import { LineSet } from "../engine/lines";
import type { Card, Frame, Hit, Label, Layer } from "../engine/types";
import { fill, sheet } from "../flat/fill";
import { INK } from "../flat/ink";
import { holds, seams, type Ring } from "../flat/shapes";
import type { AreaMap, Inputs, LegalArea } from "../inputs";
import type { LayerFactory } from "../scene";
import { loadCounties, outlineOf, roomiest, type Counties, type County } from "./shapes";

/** The picture that holds the colour of every county has this many places on each side. */
const SIDE = 64;
const EASE = 0.2;
/** Farther than any real thing, nearer than the reporting region below it. */
const LAST = 8e3;
/** From this scale on there is room for the name of an area beside its figure. */
const NAMED = 0.4;
/** How far an area steps back while others are lit. */
const BACK = 0.78;

const PAINT = /* glsl */ `
uniform sampler2D uLooks;
void main() {
  int i = int(vTag + 0.5);
  // The last figure is 1 for a colour and 0 for the hatch, whose lines then take the colour.
  vec4 look = texelFetch(uLooks, ivec2(i % ${SIDE}, i / ${SIDE}), 0);
  float each = 7.0 / exp2(floor(log2(uScale) + 0.5)), at = (vWorld.x + vWorld.y) * 0.70711 / each;
  float width = max(fwidth(at), 1e-5), line = 1.0 - smoothstep(0.2, 1.1, abs(fract(at) - 0.5) / width);
  gl_FragColor = vec4(look.rgb * (1.0 + hill() * 0.35), mix(line, 1.0, look.a) * uShown);
  #include <colorspace_fragment>
}`;

/** Open sea over an inset that the frame cuts. Half of Alaska at the edge of the picture would look like a mistake. */
const SEA = /* glsl */ `
uniform vec3 uSea;
void main() {
  gl_FragColor = vec4(uSea, uShown);
  #include <colorspace_fragment>
}`;
/** From this share of the picture on, an inset is what the reader looks at. Then it stays, although the frame cuts it. */
const CLOSE = 0.4;
interface Cover { inset: Inset; sheet: Mesh<BufferGeometry, ShaderMaterial>; now: number }

/** What only the shape of an area decides. Most areas keep their shape from year to year. */
interface Place { edge: Ring[]; at: XY; reach: number }
interface Outline { id: string; set: LineSet }

const land = new Color(INK.land), hatch = new Color(INK.hatch), paint = new Color();
const keyOf = ({ counties }: LegalArea) => counties.join();

/**
 * Areas of a law, by county: one colour for each, its figure, and an outline for the one that the reader chose. The
 * counties load when a screen first asks for areas. Without areas in the inputs this layer draws nothing.
 */
export class AreaLayer implements Layer {
  readonly id = "areas";
  readonly object = new Group();
  private readonly now = new Float32Array(SIDE * SIDE * 4);
  private readonly goal = new Float32Array(SIDE * SIDE * 4);
  private readonly looks = new DataTexture(this.now, SIDE, SIDE, RGBAFormat, FloatType);
  /** The fill lies under the lakes, coasts and borders of the flat map. */
  private readonly below = new Group();
  private sheet: Mesh<BufferGeometry, ShaderMaterial> | null = null;
  private borders: LineSet | null = null;
  private chosen: Outline | null = null;
  private pointed: Outline | null = null;
  private counties: Counties | null = null;
  private isAsked = false;
  private isEasing = false;
  private map: AreaMap | null = null;
  private strength = 0;
  /** For each county the place of its area in the list, or -1. */
  private owner = new Int16Array(0);
  private shape = "";
  private readonly places = new Map<string, Place>();
  private written: Label[] = [];
  private lit: string | null = null;
  private readonly covers = INSETS.map((inset): Cover => {
    const [x0, y0, x1, y1] = inset.rect, edge = 30;
    return { inset, sheet: fill(sheet(x0 - edge, y0 - edge, x1 + edge, y1 + edge), SEA, { uSea: { value: new Color(INK.water) } }), now: 0 };
  });
  private readonly unhook: (() => void)[];

  constructor(private readonly engine: MapEngine, inputs: Inputs) {
    for (let i = 0; i < SIDE * SIDE; i++) for (const list of [this.now, this.goal]) list.set([land.r, land.g, land.b, 1], i * 4);
    this.below.renderOrder = Object.keys(LAYERS).indexOf("flatland");
    const above = new Group();
    above.renderOrder = Object.keys(LAYERS).indexOf("borders") + 0.5;
    above.add(...this.covers.map((c) => c.sheet));
    this.object.add(this.below, above);
    let listed: string | null = null, hovered: string | null = null;
    const light = () => { this.lit = listed ?? hovered; this.outline(); };
    this.unhook = [
      inputs.on("areas", (map) => this.set(map)),
      inputs.on("pointed", (hit) => { listed = hit?.kind === "area" ? hit.id : null; light(); }),
      engine.on("hover", (hit) => { hovered = hit?.kind === "area" ? hit.id : null; light(); }),
    ];
  }

  /** The insets under open sea, as one text, so that their captions step back with them. */
  covered() { return this.covers.flatMap(({ inset, now }) => (now > 0.5 ? [`inset ${inset.id}`] : [])).join(); }

  private isCut({ id, rect: [x0, y0, x1, y1] }: Inset, { camera }: Frame) {
    const { width, height, view: { scale } } = camera, corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => camera.screenOf(x!, y!, 0));
    return this.map?.chosen !== id && (x1 - x0) * scale < CLOSE * width && !corners.every(({ x, y }) => x >= 0 && x <= width && y >= 0 && y <= height);
  }

  /** True while the areas are the picture, so the names of the reporting regions step back. */
  isWritten({ shown }: Frame) { return this.map !== null && shown(this.id) > 0.35; }

  private set(map: AreaMap | null) {
    this.map = map;
    if (map && !this.isAsked) {
      this.isAsked = true;
      void loadCounties().then((counties) => {
        this.counties = counties;
        this.sheet = fill(counties.area, PAINT, { uLooks: { value: this.looks } }, 3.6);
        this.below.add(this.sheet);
        this.refresh();
      });
    }
    this.refresh();
  }

  private refresh() {
    const { counties, map } = this;
    if (counties && map) {
      const shape = map.areas.map((a) => `${a.id} ${keyOf(a)}`).join("|");
      if (shape !== this.shape) {
        this.shape = shape;
        this.owner = new Int16Array(counties.list.length).fill(-1);
        map.areas.forEach((area, k) => { for (const fips of area.counties) { const i = counties.at.get(fips); if (i !== undefined) this.owner[i] = k; } });
        void this.survey(map.areas, shape);
      }
      this.color(map);
      this.write();
      this.outline();
    }
    this.engine.invalidate();
  }

  private color({ areas, lit }: AreaMap) {
    const looks = areas.map(({ id, color }) => {
      paint.set(color ?? hatch);
      if (lit && !lit.has(id)) paint.lerp(land, BACK);
      return [paint.r, paint.g, paint.b, color ? 1 : 0] as const;
    });
    this.owner.forEach((k, i) => this.goal.set(looks[k] ?? [land.r, land.g, land.b, 1], i * 4));
    this.isEasing = true;
  }

  private groupOf(area: LegalArea): County[] {
    const { list, at } = this.counties!;
    return area.counties.flatMap((fips) => list[at.get(fips) ?? -1] ?? []);
  }

  private placeOf(area: LegalArea): Place {
    const key = keyOf(area), known = this.places.get(key);
    if (known) return known;
    const group = this.groupOf(area), edge = outlineOf(group), place = { edge, ...roomiest(group, edge) };
    this.places.set(key, place);
    return place;
  }

  /** Find the borders between areas of one state, and a place for each figure, a little at a time: the colours are up already. */
  private async survey(areas: readonly LegalArea[], shape: string) {
    const { list } = this.counties!, isCurrent = () => this.shape === shape, breath = () => new Promise<void>((done) => setTimeout(done));
    const { owner } = this, byState = new Map<string, number[]>(), lines: Ring[] = [];
    list.forEach(({ state }, i) => byState.set(state, [...(byState.get(state) ?? []), i]));
    for (const own of byState.values()) {
      if (new Set(own.map((i) => owner[i])).size < 2) continue;
      lines.push(...(seams(own.map((i) => list[i]!), (a, b) => (b !== null && owner[own[a]!] !== owner[own[b]!] ? "area" : null)).get("area") ?? []));
      await breath();
      if (!isCurrent()) return;
    }
    this.borders?.dispose();
    this.borders?.object.removeFromParent();
    this.borders = new LineSet(lines.map((points, i) => ({ id: String(i), points, color: INK.water, width: 1, opacity: 0.6 })), { order: 1 });
    this.object.add(this.borders.object);
    this.engine.invalidate();
    // The largest markets get their figures first.
    let began = performance.now();
    for (const area of [...areas].sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0))) {
      if (this.places.has(keyOf(area))) continue;
      this.placeOf(area);
      if (performance.now() - began < 12) continue;
      this.write();
      this.engine.invalidate();
      await breath();
      if (!isCurrent()) return;
      began = performance.now();
    }
    this.write();
    this.engine.invalidate();
  }

  private write() {
    const { areas, chosen, lit } = this.map ?? { areas: [] }, order = [...areas].sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0));
    this.written = order.flatMap((area, i): Label[] => {
      const { id, name, text } = area, place = this.places.get(keyOf(area)), isChosen = id === chosen;
      // The figures step back with their areas.
      if (!place || (lit && !lit.has(id) && !isChosen)) return [];
      const [x, y] = place.at, common = { x, y, reach: place.reach, priority: PRIORITY.region - 1 - Math.min(i, 150) };
      const named: Label = text ? { ...common, id: `${id} near`, kind: "asset", text: name, detail: text, from: NAMED } : { ...common, id: `${id} near`, kind: "note", text: name, from: NAMED };
      if (isChosen) return [{ ...common, id: `${id} chosen`, kind: "asset", text: text ? `${name} ${text}` : name, priority: PRIORITY.selected, strong: true }];
      return [...(text ? [{ ...common, id: `${id} far`, kind: "asset" as const, text, to: NAMED }] : []), named];
    });
  }

  private outline() {
    const { map, counties } = this, find = (id: string | null | undefined) => (counties && id ? map?.areas.find((a) => a.id === id) : undefined);
    const chosen = find(map?.chosen), pointed = find(this.lit);
    this.chosen = this.traced(this.chosen, chosen, INK.chosen, 2, 4);
    this.pointed = this.traced(this.pointed, pointed === chosen ? undefined : pointed, INK.lit, 1.6, 3);
    this.engine.invalidate();
  }

  private traced(old: Outline | null, area: LegalArea | undefined, color: string, width: number, order: number): Outline | null {
    const id = area ? `${area.id} ${keyOf(area)}` : "";
    if (old && old.id === id) return old;
    old?.set.dispose();
    old?.set.object.removeFromParent();
    if (!area) return null;
    const set = new LineSet(this.placeOf(area).edge.map((points, i) => ({ id: String(i), points, color, width, casing: 1.5 })), { order, coarse: 4 });
    this.object.add(set.object);
    return { id, set };
  }

  update(frame: Frame): boolean {
    const goal = this.map && this.counties ? 1 : 0, step = frame.animate ? frame.dt / EASE : 1, shown = frame.shown(this.id);
    this.strength = Math.abs(goal - this.strength) <= step ? goal : this.strength + Math.sign(goal - this.strength) * step;
    if (this.isEasing) {
      const { now, goal: to } = this, part = Math.min(1, step * 1.7);
      let gap = 0;
      for (let i = 0; i < now.length; i++) {
        const by = to[i]! - now[i]!;
        now[i] = Math.abs(by) < 0.004 || part === 1 ? to[i]! : now[i]! + by * part;
        gap = Math.max(gap, Math.abs(to[i]! - now[i]!));
      }
      this.looks.needsUpdate = true;
      this.isEasing = gap > 0;
    }
    if (this.sheet) {
      this.sheet.visible = this.strength > 0;
      this.sheet.material.uniforms.uShown!.value = shown * this.strength;
    }
    this.borders?.update(frame, shown * this.strength);
    this.chosen?.set.update(frame, shown * this.strength);
    this.pointed?.set.update(frame, shown * this.strength);
    let isTurning = false;
    for (const cover of this.covers) {
      const to = goal && this.isCut(cover.inset, frame) ? 1 : 0;
      cover.now = Math.abs(to - cover.now) <= step ? to : cover.now + Math.sign(to - cover.now) * step;
      cover.sheet.visible = cover.now > 0;
      cover.sheet.material.uniforms.uShown!.value = shown * cover.now;
      isTurning ||= cover.now !== to;
    }
    return this.isEasing || isTurning || this.strength !== goal;
  }

  labels(frame: Frame): readonly Label[] { return this.isWritten(frame) ? this.written : []; }

  pick(px: number, py: number, frame: Frame): Hit | null {
    if (!this.map || !this.counties) return null;
    const at = frame.camera.groundAt(px, py, 0), inset = at && insetAt(...at);
    if (inset && this.covers.some((c) => c.inset === inset && c.now > 0.5)) return null;
    const i = at ? this.counties.list.findIndex((county) => holds(county, ...at)) : -1, area = this.map.areas[this.owner[i] ?? -1];
    return at && area ? { kind: "area", layer: this.id, id: area.id, x: at[0], y: at[1], distance: LAST } : null;
  }

  card({ id }: Pick<Hit, "id">): Card | null { return this.map?.areas.find((a) => a.id === id)?.card ?? null; }

  dispose() {
    this.unhook.forEach((stop) => stop());
    this.sheet?.geometry.dispose();
    this.sheet?.material.dispose();
    this.looks.dispose();
    for (const { sheet: { geometry, material } } of this.covers) { geometry.dispose(); material.dispose(); }
    for (const set of [this.borders, this.chosen?.set, this.pointed?.set]) set?.dispose();
  }
}

/** The areas of a law that a screen gives to the map. */
export const createAreas: LayerFactory = ({ engine, inputs }) => [new AreaLayer(engine, inputs)];
