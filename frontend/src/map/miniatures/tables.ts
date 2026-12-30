import { DataArrayTexture, DataTexture, FloatType, LinearFilter, LinearMipmapLinearFilter, NearestFilter, RGBAFormat } from "three";
import { bake, FLAT, PLAN_SIZE, type Shape } from "./bake";
import { Kit, type Form } from "./kit";
import { MODELS, type ModelId } from "./models";
import { COPIES_PER_ROW, COPY_CELLS, KIND_CELLS, LAMPS_PER_FORM } from "./shaders";

/** Shared tables on the graphics chip: one row of facts for each model, and one record for each copy on the map. */

const KINDS = 48;
/** Strength of the faint light all around a model that does not set its own. */
const POOL = 0.6;
const table = (width: number, height: number) => {
  const t = new DataTexture(new Float32Array(width * height * 4), width, height, RGBAFormat, FloatType);
  t.minFilter = t.magFilter = NearestFilter;
  return t;
};

const kindWidth = KIND_CELLS + LAMPS_PER_FORM * 3 * 2;
const kinds = table(kindWidth, KINDS);
const plans = new DataArrayTexture(new Uint8Array(PLAN_SIZE * PLAN_SIZE * 4 * KINDS), PLAN_SIZE, PLAN_SIZE, KINDS);
plans.minFilter = LinearMipmapLinearFilter;
plans.magFilter = LinearFilter;
plans.generateMipmaps = true;

/** A model that has been built. Its near form waits until there is time, or until a copy is large enough to need it. */
export class Kind {
  readonly height: number;
  /** What it does to the ground: throws a shadow, lights it. Flat plates do not throw one. */
  readonly casts: boolean;
  readonly lights: boolean;
  private readonly shapes: (Shape | null)[] = [null, null, null];

  constructor(readonly model: ModelId, readonly id: number) {
    const kit = this.build(1);
    let top: readonly number[] = [0, 0, 0];
    for (let i = 0; i < kit.position.length; i += 3) if (kit.position[i + 2]! > top[2]!) top = kit.position.slice(i, i + 3);
    this.height = Math.max(top[2]!, 0.05);
    this.casts = top[2]! > FLAT;
    this.lights = (MODELS[model].pool ?? POOL) > 0 || kit.lamps.some((l) => l.reach > 0);
    const { pivots, gauge } = kit;
    kinds.image.data!.set([
      this.height, gauge[0], gauge[1], MODELS[model].pool ?? POOL,
      ...(pivots ? [...pivots.beam, pivots.throw, ...pivots.crank, pivots.arm] : [0, 0, 0, 0, 0, 0, 0, 0]),
      top[0]!, top[1]!, top[2]!, MODELS[model].sails ?? 0,
    ], id * kindWidth * 4);
    const size = PLAN_SIZE * PLAN_SIZE * 4;
    this.keep(1, bake(kit, this.height, plans.image.data!.subarray(id * size, (id + 1) * size) as Uint8Array));
    plans.needsUpdate = true;
  }

  shape(form: Form): Shape { return this.shapes[form] ?? this.keep(form, bake(this.build(form), this.height)); }

  /** Builds the near form ahead of time. False if it was there already. */
  ready(): boolean { return !this.shapes[0] && Boolean(this.shape(0)); }

  private build(form: Form) {
    const kit = new Kit(form);
    MODELS[this.model].build(kit);
    if (kit.lamps.length > LAMPS_PER_FORM) throw new Error(`Miniature "${this.model}" has more than ${LAMPS_PER_FORM} lamps.`);
    return kit;
  }

  private keep(form: Form, shape: Shape) {
    shape.lamps.forEach(({ at, size, power, kind }, i) => {
      kinds.image.data!.set([...at, size, power, kind, 0, 0], (this.id * kindWidth + KIND_CELLS + (form * LAMPS_PER_FORM + i) * 2) * 4);
    });
    kinds.needsUpdate = true;
    this.shapes[form] = shape;
    return shape;
  }
}

const built = new Map<ModelId, Kind>();
export function kindOf(model: ModelId): Kind {
  let kind = built.get(model);
  if (!kind) {
    if (built.size >= KINDS) throw new Error("Too many kinds of miniature.");
    built.set(model, (kind = new Kind(model, built.size)));
  }
  return kind;
}

/** Copies the table can hold. An entry in a drawing list keeps 16 bits for the copy. */
const MOST = 65536;
export const RECORD = COPY_CELLS * 4;

/** One record for each copy. Batches rent a run of records; only rows that changed go to the graphics chip. */
class Ledger {
  texture = table(COPIES_PER_ROW * COPY_CELLS, 64);
  private readonly free: { start: number; count: number }[] = [{ start: 0, count: MOST }];
  private stale = new Uint8Array(64);
  private anyStale = false;

  get data() { return this.texture.image.data as unknown as Float32Array; }

  rent(count: number): number {
    const hole = this.free.find((h) => h.count >= count);
    if (!hole) throw new Error("No room for more miniatures.");
    const { start } = hole;
    hole.start += count;
    hole.count -= count;
    const rows = Math.ceil((start + count) / COPIES_PER_ROW);
    if (rows > this.texture.image.height) this.grow(Math.max(rows, this.texture.image.height * 2));
    return start;
  }

  giveBack(start: number, count: number) {
    this.data.fill(0, start * RECORD, (start + count) * RECORD);
    this.free.push({ start, count });
    this.free.sort((a, b) => a.start - b.start);
    for (let i = this.free.length - 1; i > 0; i--) {
      const a = this.free[i - 1]!, b = this.free[i]!;
      if (a.start + a.count !== b.start) continue;
      a.count += b.count;
      this.free.splice(i, 1);
    }
  }

  touch(copy: number) {
    this.stale[Math.floor(copy / COPIES_PER_ROW)] = 1;
    this.anyStale = true;
  }

  /** Send changed rows. Called once before each picture. */
  send() {
    if (!this.anyStale) return;
    this.anyStale = false;
    const row = COPIES_PER_ROW * RECORD;
    for (let i = 0; i < this.stale.length; i++) {
      if (!this.stale[i]) continue;
      this.stale[i] = 0;
      this.texture.addUpdateRange(i * row, row);
    }
    this.texture.needsUpdate = true;
  }

  private grow(rows: number) {
    const next = table(COPIES_PER_ROW * COPY_CELLS, rows);
    (next.image.data as unknown as Float32Array).set(this.data);
    this.texture.dispose();
    this.texture = next;
    tables.uCopies.value = next;
    this.stale = new Uint8Array(rows).fill(1);
    this.anyStale = true;
  }
}

export const ledger = new Ledger();

/** Uniforms every miniature shader shares. `uUnit` is the half-width of the reference plant, in km. */
export const tables = {
  uCopies: { value: ledger.texture },
  uKinds: { value: kinds },
  uPlans: { value: plans },
  uUnit: { value: 1 },
  uRatio: { value: 1 },
  uMoving: { value: 1 },
};
