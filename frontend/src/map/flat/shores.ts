import { Group, Mesh, type BufferGeometry, type ShaderMaterial } from "three";
import { mapFile } from "@/api/files";
import type { MapEngine } from "../engine/engine";
import { EXTENT } from "../engine/geo";
import { LAYERS } from "../engine/layers";
import { LineSet, type Line } from "../engine/lines";
import type { Frame } from "../engine/types";
import { SEA } from "../palette";
import { Edges, type Course } from "./edges";
import { shapeOf } from "./fill";
import { INK } from "./ink";
import type { Marks } from "./marks";
import { FINEST } from "./regions";
import { triangles, type Ring } from "./shapes";
import { COLUMNS, FINE, ROWS, SQUARE, shares, takeover } from "./squares";

/**
 * Fine shores for close views. The shapes of the whole country have one point every two or three kilometres along a coast.
 * Close to a harbour finer ones take over, square by square, and only the squares in view are prepared.
 * `tools/geo_shores.py` builds the file and describes its form.
 */
const FILE = "base/shores.bin", MARK = 0x524f4853, VERSION = 4;
/** From this scale on the fine shapes take over. The coarse ones are then wrong by two pixels. They stay until the map is clearly further away. */
const FROM = 3.6, STAY = 3.3;
/** From this scale on the file is fetched, so that it is there in time. */
const FETCH = 1.8;
const FADE = 0.25;
/** So many squares stay ready. A square has up to some ten thousand points. */
const KEPT = 40;
/** Fine rivers have the place and the switch of the layer with all rivers, which lies above a coloured region. */
const RIVERS = "rivers", OVER = Object.keys(LAYERS).indexOf(RIVERS);

/** A river without banks of its own in the file. Rank 1 is the Mississippi, 9 the smallest. */
export interface River { rank: number; points: Ring }

export class ShoreFile {
  private readonly places = new Map<number, number>();
  private readonly steps: number;
  private readonly data: Uint16Array;

  constructor(file: ArrayBuffer) {
    const [mark, version, size, steps, count] = new Uint32Array(file, 0, 5) as unknown as [number, number, number, number, number];
    if (mark !== MARK || version !== VERSION || size !== SQUARE) throw new Error("The file with the fine shores has another form than this map expects.");
    const index = new Uint32Array(file, 20, count * 4);
    this.steps = steps;
    this.data = new Uint16Array(file, 20 + count * 16);
    for (let i = 0; i < index.length; i += 4) this.places.set(index[i + 1]! * COLUMNS + index[i]!, index[i + 2]!);
  }

  has(place: number) { return this.places.has(place); }

  /** The land of one square with its regions, the shores in it, and the rivers that are not cut out of the land. */
  read(place: number): { land: { tag: number; polygons: Ring[][] }[]; shores: Course[]; rivers: River[] } {
    const { data, steps } = this, x0 = EXTENT.x0 + (place % COLUMNS) * SQUARE, y0 = EXTENT.y0 + Math.floor(place / COLUMNS) * SQUARE;
    const land: { tag: number; polygons: Ring[][] }[] = [], shores: Course[] = [], rivers: River[] = [];
    let at = this.places.get(place)!;
    const line = () => {
      const points: Ring = [], isCoast: boolean[] = [], isBank: boolean[] = [];
      // Each point is a step from the one before, and the first from the middle of the square.
      let x = (SQUARE * steps) / 2, y = x;
      for (let n = data[at++]!; n > 0; n--) {
        const dx = data[at++]!, dy = data[at++]!;
        x += signed(dx >> 1);
        y += signed(dy >> 1);
        points.push([x0 + x / steps, y0 + y / steps]);
        isCoast.push((dx & 1) === 1 && (dy & 1) === 0);
        isBank.push((dy & 1) === 1);
      }
      return { points, isCoast, isBank };
    };
    for (let polygons = data[at++]!; polygons > 0; polygons--) {
      const tag = data[at++]!, rings: Ring[] = [];
      for (let n = data[at++]!; n > 0; n--) {
        const { points: ring, isCoast, isBank } = line();
        ring.push(ring[0]!);
        rings.push(ring);
        // The coast is part of the outline of its region. The bank of a river inside it is not, so it never lights up.
        for (const points of runs(ring, isCoast)) shores.push({ points, sides: [FINEST[tag - 1]!, null] });
        for (const points of runs(ring, isBank)) shores.push({ points });
      }
      land.push({ tag: tag + FINE, polygons: [rings] });
    }
    for (let n = data[at++]!; n > 0; n--) rivers.push({ rank: data[at++]!, points: line().points });
    return { land, shores, rivers };
  }
}

/** The file has no signs: 0, 1, 2, 3, 4 stand for 0, -1, 1, -2, 2. */
const signed = (n: number) => (n >> 1) ^ -(n & 1);

/** The parts of a closed ring where edge after edge is a shore. */
export function runs(ring: Ring, isShore: readonly boolean[]): Ring[] {
  const n = isShore.length, start = isShore.indexOf(false);
  if (start < 0) return [ring];
  const out: Ring[] = [];
  let run: Ring = [];
  // Begin right after an edge that is no shore, so no part is cut where the ring closes.
  for (let k = 1; k <= n; k++) {
    const i = (start + k) % n;
    if (!isShore[i]) { if (run.length) out.push(run); run = []; continue; }
    if (!run.length) run.push(ring[i]!);
    run.push(ring[i + 1]!);
  }
  return out;
}

interface Square { shape: BufferGeometry; meshes: Mesh[]; edges: Edges; rivers: LineSet; share: number; used: number }

/** The fine land with its shores and rivers. Land is drawn as part of each coarse area, with the material of that area. */
export class Shores {
  /** The shores and rivers, for the layer that draws the land. */
  readonly object = new Group();
  private readonly streams = new Group();
  private file: ShoreFile | null = null;
  private isAsked = false;
  private isNear = false;
  private readonly areas: Mesh<BufferGeometry, ShaderMaterial>[] = [];
  private readonly squares = new Map<number, Square>();
  private round = 0;

  constructor(private readonly engine: MapEngine) {
    this.streams.renderOrder = OVER;
    this.object.add(this.streams);
  }

  /** Draw the fine land wherever this area is drawn, in the same colours. */
  under(area: Mesh<BufferGeometry, ShaderMaterial>) { this.areas.push(area); }

  /** Returns true while a square is still to come or fades. */
  update(frame: Frame, shown: number, marks: Marks): boolean {
    // All or nothing, with a short fade in time: at rest halfway, the usual land would show through the finer water.
    this.isNear = shown > 0 && frame.scale > (this.isNear ? STAY : FROM);
    const goal = this.isNear ? 1 : 0;
    if (shown > 0 && frame.scale > FETCH) this.fetch();
    if (!this.file || (goal === 0 && !this.squares.size)) return false;
    this.round++;
    // three.js sorts by the innermost group, so this one repeats the order of its layer.
    this.object.renderOrder = this.object.parent?.renderOrder ?? 0;
    const step = frame.animate ? frame.dt / FADE : 1;
    let isBusy = false, isNew = false;
    if (goal > 0) for (const place of inView(frame)) {
      const square = this.squares.get(place);
      if (square) { square.used = this.round; continue; }
      if (!this.file.has(place)) continue;
      // One square for each picture, and none while the map moves fast enough to drop frames.
      if (!isNew && !frame.moving) { this.squares.set(place, this.build(place)); isNew = true; }
      isBusy = true;
    }
    for (const [place, square] of this.squares) {
      const to = square.used === this.round ? goal : 0;
      if (square.share !== to) {
        square.share = Math.abs(to - square.share) <= step ? to : square.share + Math.sign(to - square.share) * step;
        isBusy ||= square.share !== to;
        shares[place] = Math.round(square.share * 255);
        takeover.needsUpdate = true;
      }
      for (const mesh of square.meshes) mesh.visible = square.share > 0;
      square.edges.update(frame, shown * square.share, marks, NONE);
      square.rivers.update(frame, shown * frame.shown(RIVERS) * square.share);
      if (square.share === 0 && square.used !== this.round && this.squares.size > KEPT) this.drop(place, square);
    }
    // While the map is paused nothing else asks for the next picture.
    if (isBusy && !frame.animate) this.engine.invalidate();
    return isBusy;
  }

  dispose() { for (const [place, square] of this.squares) this.drop(place, square); }

  private fetch() {
    if (this.isAsked) return;
    this.isAsked = true;
    // Without this file the map keeps its coarse shores.
    void mapFile(FILE).then(async (answer) => {
      if (!answer.ok) return;
      this.file = new ShoreFile(await answer.arrayBuffer());
      this.engine.invalidate();
    }).catch(() => undefined);
  }

  private build(place: number): Square {
    const { land, shores, rivers } = this.file!.read(place), shape = shapeOf(triangles(land));
    const meshes = this.areas.map((area) => {
      const mesh = new Mesh(shape, area.material);
      mesh.frustumCulled = false;
      mesh.renderOrder = area.renderOrder + 0.1; // Right above the usual land, below everything else.
      area.add(mesh);
      return mesh;
    });
    const edges = new Edges(shores, { flat: { color: INK.coast, width: 1.1, opacity: 1 }, hex: null, plates: null }, { order: 6 });
    // The usual rivers may run two kilometres beside their true banks, so they step back too. These end where banks begin.
    const streams = new LineSet(rivers.map(({ rank, points }, i): Line => ({ id: String(i), points, color: SEA.river, width: 1.3 - 0.05 * rank })));
    this.object.add(edges.set.object);
    this.streams.add(streams.object);
    return { shape, meshes, edges, rivers: streams, share: 0, used: this.round };
  }

  private drop(place: number, { shape, meshes, edges, rivers }: Square) {
    this.squares.delete(place);
    for (const mesh of meshes) mesh.removeFromParent();
    shape.dispose();
    for (const set of [edges.set, rivers]) { set.object.removeFromParent(); set.dispose(); }
    shares[place] = 0;
    takeover.needsUpdate = true;
  }
}
const NONE = new Map<never, number>();

/** The squares of the map plane that the view touches. */
function inView({ camera }: Frame): number[] {
  const [x0, y0, x1, y1] = camera.bounds(4), out: number[] = [];
  const col = (x: number) => Math.floor((x - EXTENT.x0) / SQUARE), row = (y: number) => Math.floor((y - EXTENT.y0) / SQUARE);
  for (let r = Math.max(row(y0), 0); r <= Math.min(row(y1), ROWS - 1); r++) for (let c = Math.max(col(x0), 0); c <= Math.min(col(x1), COLUMNS - 1); c++) out.push(r * COLUMNS + c);
  return out;
}
