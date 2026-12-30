import type { Ground } from "../engine/types";

/**
 * Room for miniatures that are larger than life. Where neighbours would stand in each other, they move apart by the
 * shortest distance that helps. As the reader zooms in the miniatures shrink against the land, so the shifts shrink too.
 *
 * All shifts are worked out once, on a ladder of scales, and read between two rungs. Every rung starts from the one
 * before it, from close up to far away, so a plant glides from its true place and never jumps.
 */
export interface Body {
  /** True position, in km. */
  x: number;
  y: number;
  /** Width against the reference plant at a scale. 0 while it is not on the map: it then takes no room. */
  sizeAt(scale: number): number;
}

export interface Site {
  /** Footprint in km of a body of size 1. */
  kmAt(scale: number): number;
  /** Height of the ground under a point, at both levels of detail. */
  ground(x: number, y: number): Ground;
  /** False where nothing may stand, for example at sea. */
  isFree?(x: number, y: number, scale: number): boolean;
}

/** Rungs for each doubling of the scale, and where bodies come and go and the picture changes fast. */
const STEPS = 7, FINE = 28;
/** Rounds with a pull home, and rounds that only push apart what still overlaps. */
const ROUNDS = 24, PULL = 0.14, TIDY = 80;
/** The plates are nearly rectangles, so their circles may close up a little before the plates touch. */
export const CLOSE = 0.9;
/** Smaller than this is not there yet. */
const THERE = 0.02;

/** Where a body stands at one scale: km east and north of its true position, and the ground there. */
export interface Place extends Ground { dx: number; dy: number }
/** Numbers of a place on a rung. The height comes from the ladder too, so no body jumps when it slides over the edge of a hexagon. */
const FIELDS = 4;

/** A place between two rungs. */
function between(a: Float32Array, i: number, b: Float32Array, j: number, t: number, to: Place) {
  to.dx = a[i]! + (b[j]! - a[i]!) * t;
  to.dy = a[i + 1]! + (b[j + 1]! - a[i + 1]!) * t;
  to.z0 = a[i + 2]! + (b[j + 2]! - a[i + 2]!) * t;
  to.z1 = a[i + 3]! + (b[j + 3]! - a[i + 3]!) * t;
}

export class Layout implements Place {
  /** The last answer of `read`. */
  dx = 0;
  dy = 0;
  z0 = 0;
  z1 = 0;
  private readonly rungs: Float32Array[] = [];
  private readonly ladder: Ladder;

  /** `busy` is the range of scales in which bodies come and go. */
  constructor(readonly bodies: readonly Body[], from: number, to: number, busy: readonly [number, number], private readonly site: Site) {
    this.ladder = new Ladder(from, to, busy);
    const shift = new Float64Array(bodies.length * 2), home = bodies.map(({ x, y }) => site.ground(x, y));
    for (let r = this.ladder.scales.length - 1; r >= 0; r--) {
      this.settle(shift, this.ladder.scales[r]!);
      const rung = (this.rungs[r] = new Float32Array(bodies.length * FIELDS));
      bodies.forEach(({ x, y }, i) => {
        const dx = shift[i * 2]!, dy = shift[i * 2 + 1]!, { z0, z1 } = dx || dy ? site.ground(x + dx, y + dy) : home[i]!;
        rung.set([dx, dy, z0, z1], i * FIELDS);
      });
    }
  }

  /** Place of one body at a scale. */
  read(i: number, scale: number): Place {
    const { rung, t } = this.ladder.find(scale), a = this.rungs[rung]!;
    between(a, i * FIELDS, this.rungs[rung + 1] ?? a, i * FIELDS, t, this);
    return this;
  }

  /**
   * Places for one body that must stand where it would normally be hidden, at every scale below `from`. The others keep
   * their places.
   */
  beside(i: number, size: number, from: number): Beside {
    const { bodies, ladder, site: { kmAt, isFree, ground } } = this, { x, y } = bodies[i]!, top = Math.min(ladder.find(from).rung + 1, this.rungs.length - 1);
    const path = new Float32Array((top + 1) * FIELDS);
    let dx = this.rungs[top]![i * FIELDS]!, dy = this.rungs[top]![i * FIELDS + 1]!;
    for (let r = top; r >= 0; r--) {
      const scale = ladder.scales[r]!, half = (kmAt(scale) / 2) * CLOSE, own = size * half;
      const others = bodies.flatMap((body, j) => {
        const s = j === i ? 0 : body.sizeAt(scale);
        return s > THERE ? [{ x: body.x + this.rungs[r]![j * FIELDS]! - x, y: body.y + this.rungs[r]![j * FIELDS + 1]! - y, need: s * half + own }] : [];
      });
      const clear = (ex: number, ey: number) => others.every((o) => Math.hypot(ex - o.x, ey - o.y) >= o.need * 0.985) && (!isFree || isFree(x + ex, y + ey, scale));
      if (!clear(dx * 0.98, dy * 0.98)) {
        // Go round in growing circles from the true place, and take the first free spot, close to the last one if there is a choice.
        let best = Infinity, bx = dx, by = dy;
        for (let ring = 0; ring < 26 && best === Infinity; ring++) for (let k = 0; k < 24; k++) {
          const reach = ring * own * 0.25, a = (k * Math.PI) / 12, ex = Math.cos(a) * reach, ey = Math.sin(a) * reach, far = Math.hypot(ex - dx, ey - dy);
          if (far < best && clear(ex, ey)) { best = far; bx = ex; by = ey; }
        }
        dx = bx;
        dy = by;
      } else { dx *= 0.98; dy *= 0.98; }
      const { z0, z1 } = ground(x + dx, y + dy);
      path.set([dx, dy, z0, z1], r * FIELDS);
    }
    return new Beside(path, ladder);
  }

  /** Move the bodies until none overlaps, each as little as possible. `shift` holds km for each body, and is changed. */
  private settle(shift: Float64Array, scale: number) {
    const { bodies, site: { kmAt, isFree } } = this, n = bodies.length, half = (kmAt(scale) / 2) * CLOSE, sizes = bodies.map((b) => b.sizeAt(scale));
    const pairs: number[] = [], crowd = new Set<number>();
    // Only bodies that can meet need a look: none moves farther than the width of a crowd.
    for (let i = 0; i < n; i++) if (sizes[i]! > THERE) for (let j = 0; j < i; j++) if (sizes[j]! > THERE) {
      const a = bodies[i]!, b = bodies[j]!, dx = a.x - b.x, dy = a.y - b.y, reach = ((sizes[i]! + sizes[j]!) * 2.2 + 3) * half;
      if (dx * dx + dy * dy < reach * reach) { pairs.push(i, j); crowd.add(i).add(j); }
    }
    for (let i = 0; i < n; i++) if (sizes[i]! > THERE && !crowd.has(i)) shift[i * 2] = shift[i * 2 + 1] = 0;
    const members = [...crowd], sea = isFree && ((x: number, y: number) => !isFree(x, y, scale));

    /** Push every pair apart that overlaps. The answer is the largest overlap, in half footprints. */
    const push = () => {
      let worst = 0;
      for (let k = 0; k < pairs.length; k += 2) {
        const i = pairs[k]!, j = pairs[k + 1]!, a = bodies[i]!, b = bodies[j]!, p = sizes[i]!, q = sizes[j]!, need = (p + q) * half;
        let ex = a.x + shift[i * 2]! - b.x - shift[j * 2]!, ey = a.y + shift[i * 2 + 1]! - b.y - shift[j * 2 + 1]!;
        const square = ex * ex + ey * ey;
        if (square >= need * need) continue;
        const gap = Math.sqrt(square);
        // Two plants at one place: any direction is as good as another, but it has to be the same one every time.
        if (gap < 1e-6) { ex = Math.cos(i * 2.4 + j); ey = Math.sin(i * 2.4 + j); } else { ex /= gap; ey /= gap; }
        // The small one makes room for the large one.
        const share = (q * q) / (p * p + q * q), far = need - gap;
        worst = Math.max(worst, far / half);
        shift[i * 2]! += ex * far * share;
        shift[i * 2 + 1]! += ey * far * share;
        shift[j * 2]! -= ex * far * (1 - share);
        shift[j * 2 + 1]! -= ey * far * (1 - share);
      }
      return worst;
    };
    /** Pushed out to sea: come back towards the true place, which is always on land, and let the others give way. */
    const land = () => {
      if (!sea) return;
      for (const i of members) {
        const { x, y } = bodies[i]!;
        for (let k = 0; k < 9 && sea(x + shift[i * 2]!, y + shift[i * 2 + 1]!); k++) { shift[i * 2]! *= 0.75; shift[i * 2 + 1]! *= 0.75; }
      }
    };
    for (let round = 0; round < ROUNDS; round++) {
      // Pull everything home, ever more gently, and let the pushes undo what does not fit.
      const pull = PULL * (1 - round / ROUNDS) ** 2;
      for (const i of members) { shift[i * 2]! *= 1 - pull; shift[i * 2 + 1]! *= 1 - pull; }
      push();
      if (round % 3 === 0) land();
    }
    for (let round = 0; round < TIDY && push() > 0.004; round++);
    // What is left of the pull is less than anyone can see.
    for (const i of members) if (shift[i * 2]! ** 2 + shift[i * 2 + 1]! ** 2 < (0.004 * half) ** 2) shift[i * 2] = shift[i * 2 + 1] = 0;
  }
}

/** Places of one body beside its crowd, over the same ladder. */
export class Beside implements Place {
  dx = 0;
  dy = 0;
  z0 = 0;
  z1 = 0;
  constructor(private readonly path: Float32Array, private readonly ladder: Ladder) {}
  read(scale: number): Place {
    const { path } = this, last = path.length / FIELDS - 1, { rung, t } = this.ladder.find(scale);
    between(path, Math.min(rung, last) * FIELDS, path, Math.min(rung + 1, last) * FIELDS, t, this);
    return this;
  }
}

/** The scales at which shifts are worked out, from far to close. */
class Ladder {
  readonly scales: number[] = [];
  rung = 0;
  t = 0;
  constructor(from: number, to: number, [low, high]: readonly [number, number]) {
    for (let at = Math.log2(from); ; at += at < Math.log2(low) - 1e-9 || at >= Math.log2(high) ? 1 / STEPS : 1 / FINE) {
      this.scales.push(2 ** at);
      if (2 ** at >= to) break;
    }
  }
  /** The rung below a scale, and how far the scale lies on the way to the next one. The answer is reused. */
  find(scale: number): this {
    const { scales } = this;
    let a = 0, b = scales.length - 1;
    while (b - a > 1) { const m = (a + b) >> 1; if (scales[m]! <= scale) a = m; else b = m; }
    this.rung = a;
    this.t = b > a ? Math.min(1, Math.max(0, Math.log(scale / scales[a]!) / Math.log(scales[b]! / scales[a]!))) : 0;
    return this;
  }
}
