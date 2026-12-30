import { Group } from "three";
import { groupKm } from "../engine/detail";
import { project, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import type { LayerId } from "../engine/layers";
import { Symbols } from "../engine/symbols";
import type { Card, Frame, Hit, HitKind, Label, Layer, Listed } from "../engine/types";
import { REGIONS } from "../flat/regions";
import type { Inputs, MapInputs } from "../inputs";
import type { SceneContext } from "../scene";
import { TANK } from "../storage/model";
import { STANDS } from "../storage/stands";
import type { Sign } from "./model";

/** Dark edge of a sign, which lifts it off busy ground. The gap between two signs in a row, and between a sign and the thing under it. In pixels. */
const EDGE = "#0b0f12", GAP = 4, CLEAR = 9;
/** Where a region has no tank, its sign keeps this far from the middle of the region, where names and figures stand. */
const APART = 30;
/** The East Coast as a whole has no tank where its three parts have theirs. Its events stand between those and the sea. */
const COAST = project(-76.5, 36.9);
/** Signs lie on top of everything else. A pointer on one means the sign, also where a plant stands behind it. */
const ON_TOP = -1000;
/** How firmly a row of signs without words keeps its room: more than the name of a plant, less than the name or the figure of a region. */
const SPACE = PRIORITY.region - 50;

interface Placed { at: XY; shift: readonly [right: number, up: number] }

/** One kind of sign on the map. The three kinds differ only in what they read and in their signs. */
export class SignLayer implements Layer {
  readonly object = new Group();
  private readonly world: SceneContext["world"];
  private readonly inputs: Inputs;
  private readonly unhook: (() => void)[];
  private signs: Sign[] = [];
  private marks: Symbols | null = null;
  private written: Label[] = [];
  private hovered: string | null = null;
  private isStale = true;
  /** What the places of the signs were worked out for. */
  private seen = "";

  constructor({ engine, world, inputs }: SceneContext, readonly id: LayerId, private readonly kind: HitKind, from: readonly (keyof MapInputs)[], private readonly read: (inputs: Inputs) => Sign[]) {
    this.world = world;
    this.inputs = inputs;
    const again = () => { this.isStale = true; engine.invalidate(); }, mark = () => { this.seen = ""; engine.invalidate(); };
    this.unhook = [
      ...from.map((key) => inputs.on(key, again)), inputs.on("gauges", mark), inputs.on("selected", mark), inputs.on("pointed", mark),
      engine.on("hover", (hit) => { this.hovered = hit?.layer === id ? hit.id : null; mark(); }),
    ];
  }

  private build() {
    this.isStale = false;
    this.marks?.object.removeFromParent();
    this.marks?.dispose();
    this.signs = this.read(this.inputs);
    this.marks = new Symbols(this.signs.length, { casing: 3, order: 30 });
    this.object.add(this.marks.object);
    this.seen = "";
  }

  update(frame: Frame) {
    const shown = frame.shown(this.id);
    this.object.visible = shown > 0;
    if (!shown) return false;
    if (this.isStale) this.build();
    const { scale, view, mix } = frame, look = [scale.toPrecision(4), Math.round(view.pitch), mix.hex >= 0.5, frame.shown("storage") > 0.5].join();
    if (look !== this.seen) {
      this.seen = look;
      this.signs.forEach((sign, i) => {
        const { at: [x, y], shift } = this.placeOf(sign, frame);
        this.marks!.set(i, { shape: sign.shape, x, y, ground: this.world.ground(x, y), size: sign.size, fill: sign.fill, outline: sign.shape === "storm" ? null : EDGE, width: 1.4, shift, turn: sign.isDown ? Math.PI : 0, highlight: this.lightOf(sign.id) });
      });
      this.write(frame);
    }
    return this.marks!.update(frame, shown);
  }

  private lightOf(id: string) {
    const isThis = (hit: Pick<Hit, "kind" | "id"> | null) => hit?.kind === this.kind && hit.id === id;
    return isThis(this.inputs.get("selected")) ? 1 : this.hovered === id || isThis(this.inputs.get("pointed")) ? 0.6 : 0;
  }

  /** A sign with a place of its own stands there. One that belongs to a region stands above its tank or below it, or beside its name. */
  private placeOf({ at, seat: [index, count], size }: Sign, { mix, scale, view, shown }: Frame): Placed {
    const across = (index - (count - 1) / 2) * (size + GAP);
    if (Array.isArray(at)) return { at, shift: [across, 0] };
    const { region, side } = at, hasTank = mix.hex >= 0.5 && shown("storage") > 0.5 && !!this.inputs.get("gauges")?.gauges.some((g) => g.id === region), stand = STANDS[region];
    if (!hasTank && region === "P1" && side === "below" && mix.hex >= 0.5) return { at: COAST, shift: [across, 0] };
    if (!hasTank || !stand) return { at: mix.hex >= 0.5 && stand ? stand.at : REGIONS[region].at, shift: [across, side === "above" ? APART : -APART] };
    const px = (groupKm(scale) / 2) * scale, tilt = (view.pitch * Math.PI) / 180;
    return { at: stand.at, shift: [across, side === "above" ? px * (Math.sin(tilt) * TANK.rim + Math.cos(tilt) * TANK.outer) + CLEAR : -(px * Math.cos(tilt) + CLEAR)] };
  }

  // Words

  private write(frame: Frame) {
    this.written = this.signs.flatMap((sign): Label[] => {
      const { at: [x, y], shift: [, up] } = this.placeOf(sign, frame), room = sign.size / 2 + 2, isLit = this.lightOf(sign.id) > 0, [index, count] = sign.seat;
      // A row of signs without words has no name to write, but no other name may lie on it. The first sign stands for the row.
      if (!sign.label) return index ? [] : [{ id: sign.id, kind: "asset", text: "", x, y, lift: up, covers: [(count * (sign.size + GAP)) / 2, up + room, room - up], priority: SPACE }];
      return [{ id: sign.id, kind: "asset", text: sign.label.text, detail: sign.label.detail, x, y, covers: [room, up + room, room - up], priority: sign.label.priority, strong: isLit || undefined }];
    });
  }

  labels() { return this.written; }

  // Reader

  /** The sign with an id, also while the layer is off. */
  hit(id: string): Hit | null {
    if (this.isStale) this.build();
    const sign = this.signs.find((s) => s.id === id);
    return sign ? this.hitOf(sign, 0) : null;
  }

  private hitOf(sign: Sign, distance: number): Hit {
    const [x, y] = Array.isArray(sign.at) ? sign.at : STANDS[sign.at.region]?.at ?? REGIONS[sign.at.region].at;
    return { kind: this.kind, layer: this.id, id: sign.id, x, y, distance };
  }

  pick(px: number, py: number, frame: Frame): Hit | null {
    const hit = this.marks?.pick(px, py, frame), sign = hit && this.signs[hit.index];
    return sign ? this.hitOf(sign, hit.distance > 0 ? hit.distance : ON_TOP) : null;
  }

  card({ id }: Pick<Hit, "id">): Card | null { return this.signs.find((s) => s.id === id)?.card ?? null; }

  list({ bounds: [x0, y0, x1, y1] }: Frame): readonly Listed[] {
    return this.signs.map((sign) => ({ hit: this.hitOf(sign, 0), name: sign.name, size: sign.extent, weight: sign.weight })).filter(({ hit: { x, y } }) => x > x0 && x < x1 && y > y0 && y < y1);
  }

  dispose() {
    for (const stop of this.unhook) stop();
    this.marks?.dispose();
  }
}
