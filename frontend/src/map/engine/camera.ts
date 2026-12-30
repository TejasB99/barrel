import { PerspectiveCamera, Vector3 } from "three";
import { EXTENT, HOME, type XY } from "./geo";
import type { Ground } from "./types";

/** Where the camera looks. Position in km, scale in pixels per km at the centre, angles in degrees. */
export interface View { x: number; y: number; scale: number; bearing: number; pitch: number }

export interface Padding { left: number; right: number; top: number; bottom: number }

export const FIELD_OF_VIEW = 16; // Narrow, so the picture looks almost isometric.
export const SCALE_RANGE = [0.12, 42] as const;
/** Kilometres that every frame can show, across and down, beside its panels. In a small one the whole country then fits below the usual smallest scale. */
const REACH = [6200, 5200] as const;
export const MAX_PITCH = 60;
export const HOME_PITCH = 38;
/** Pixels that a fit reckons with at least, also in a frame that has no size yet. */
const LEAST_ROOM = 80;
/** Pixels around the country in the home view. */
const HOME_MARGIN = 22;
/** In a small frame the country itself needs the room more. */
const SMALL_MARGIN = 0.04;

const RAD = Math.PI / 180;
const HALF = Math.tan((FIELD_OF_VIEW * RAD) / 2);
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
/** Shortest signed turn from a to b, in degrees. */
const turn = (a: number, b: number) => ((((b - a) % 360) + 540) % 360) - 180;

/** Places around the centre where the camera asks for the height of the ground, in pixels: the centre and two rings. */
const AROUND: readonly XY[] = [[0, 0], ...([[80, 6], [160, 12]] as const).flatMap(([far, n]) => Array.from({ length: n }, (_, i): XY => [far * Math.cos((2 * Math.PI * i) / n), far * Math.sin((2 * Math.PI * i) / n)]))];

/**
 * Height in km that the camera looks at: the mean of the ground around the centre. With the height of the one hexagon in the
 * centre, the whole picture would bob up and down while it moves across mountains.
 */
export function heightAround(ground: (x: number, y: number) => Ground, { x, y, scale }: Pick<View, "x" | "y" | "scale">, detail: number): number {
  let sum = 0;
  for (const [east, north] of AROUND) {
    const { z0, z1 } = ground(x + east / scale, y + north / scale);
    sum += z0 + (z1 - z0) * detail;
  }
  return sum / AROUND.length;
}

interface Flight { from: View; to: View; start: number; duration: number; path: (t: number) => { along: number; scale: number } }

/**
 * The one camera behind all four map modes. A mode change never touches it, so position, zoom, bearing and tilt stay.
 *
 * Gestures set a target and the camera eases to it. `step` returns true while it is still moving.
 */
export class MapCamera {
  readonly three = new PerspectiveCamera(FIELD_OF_VIEW, 1, 1, 100);
  readonly view: View = { x: 0, y: 1500, scale: 0.2, bearing: 0, pitch: HOME_PITCH };
  width = 1;
  height = 1;
  /** Height of the ground under the centre, in km. The engine keeps it current. */
  groundZ = 0;
  /** Parts of the canvas that panels cover. Fitting keeps clear of them. */
  padding: Padding = { left: 0, right: 0, top: 0, bottom: 0 };
  /** The corners of what the home view shows, on a screen about one part of the country. Null: the whole country. */
  subject: readonly XY[] | null = null;
  /** What the home view keeps clear, where that is not `padding`. A legend that grows and shrinks then leaves that view alone. */
  homePadding: Padding | null = null;

  private goal: View = { ...this.view };
  /** The reader dragged the map since the last picture. A drag moves the view at once, without easing. */
  private isDragged = false;
  /** Ground point that must stay under the pointer while zooming. */
  private anchor: XY | null = null;
  private glide: XY = [0, 0];
  private flight: Flight | null = null;
  private readonly right = new Vector3();
  private readonly up = new Vector3();
  private readonly back = new Vector3();
  private readonly position = new Vector3();

  /** Where the camera comes to rest: the end of a flight or of a gesture. */
  get target(): Readonly<View> { return this.flight?.to ?? this.goal; }

  /** The smallest scale in this frame. */
  private get least() {
    const { left, right, top, bottom } = this.homePadding ?? this.padding;
    return Math.min(SCALE_RANGE[0], Math.max(this.width - left - right, LEAST_ROOM) / REACH[0], Math.max(this.height - top - bottom, LEAST_ROOM) / REACH[1]);
  }

  resize(width: number, height: number) {
    this.width = Math.max(width, 1);
    this.height = Math.max(height, 1);
    this.apply();
  }

  /** Jump at once, without easing. */
  jump(view: Partial<View>) {
    Object.assign(this.goal, view);
    this.limit(this.goal);
    Object.assign(this.view, this.goal);
    this.halt();
    this.apply();
  }

  /** Drag the map by a number of pixels. The ground point under the pointer follows it. */
  panBy(from: XY, to: XY) {
    this.flight = null;
    this.anchor = null;
    const a = this.groundAt(from[0], from[1]), b = this.groundAt(to[0], to[1]);
    if (!a || !b) return;
    this.isDragged = true;
    this.goal.x = this.view.x + a[0] - b[0];
    this.goal.y = this.view.y + a[1] - b[1];
    this.limit(this.goal);
    this.view.x = this.goal.x;
    this.view.y = this.goal.y;
    this.apply();
  }

  /** Keep moving after a drag, in km per second. */
  release(vx: number, vy: number) {
    this.glide = [vx, vy];
  }

  /** Zoom by a factor and keep the ground under a pixel in place. */
  zoomBy(factor: number, px = this.width / 2, py = this.height / 2) {
    this.flight = null;
    this.glide = [0, 0];
    this.anchor = this.groundAt(px, py);
    this.goal.scale = clamp(this.goal.scale * factor, this.least, SCALE_RANGE[1]);
  }

  /** Move the target by a number of pixels, for the arrow keys. */
  nudge(dx: number, dy: number) {
    const a = this.groundAt(this.width / 2, this.height / 2), b = this.groundAt(this.width / 2 + dx, this.height / 2 + dy);
    if (!a || !b) return;
    this.halt();
    this.goal.x += b[0] - a[0];
    this.goal.y += b[1] - a[1];
    this.limit(this.goal);
  }

  turnBy(bearing: number, pitch: number) {
    this.flight = null;
    this.anchor = null;
    this.goal.bearing += bearing;
    this.goal.pitch = clamp(this.goal.pitch + pitch, 0, MAX_PITCH);
  }

  /** Fly on the path that feels steady to the eye (van Wijk and Nuij, 2003), in at most 2.4 seconds. */
  flyTo(target: Partial<View>, now: number, seconds?: number) {
    const from = { ...this.view }, to = { ...this.view, ...target };
    this.limit(to);
    this.halt();
    if (seconds === 0) return this.jump(to);
    const w0 = this.width / from.scale, w1 = this.width / to.scale;
    const distance = Math.hypot(to.x - from.x, to.y - from.y);
    const rho = 1.35;
    let length: number, path: Flight["path"];
    if (distance < w0 * 1e-3) {
      length = Math.abs(Math.log(w1 / w0)) / rho;
      path = (t) => ({ along: t, scale: from.scale * (to.scale / from.scale) ** t });
    } else {
      const b = (sign: 1 | -1, w: number) =>
        (w1 * w1 - w0 * w0 + sign * rho ** 4 * distance ** 2) / (2 * w * rho ** 2 * distance);
      const r = (v: number) => Math.log(Math.sqrt(v * v + 1) - v);
      const r0 = r(b(1, w0)), r1 = r(b(-1, w1));
      length = (r1 - r0) / rho;
      path = (t) => {
        const s = t * length;
        const w = (w0 * Math.cosh(r0)) / Math.cosh(rho * s + r0);
        const u = (w0 / rho ** 2) * (Math.cosh(r0) * Math.tanh(rho * s + r0) - Math.sinh(r0));
        return { along: clamp(u / distance, 0, 1), scale: this.width / w };
      };
    }
    const angles = Math.abs(turn(from.bearing, to.bearing)) / 180 + Math.abs(to.pitch - from.pitch) / 60;
    const duration = 1000 * clamp(seconds ?? Math.max(length * 0.75, angles * 0.8), 0.25, 2.4);
    this.flight = { from, to, start: now, duration, path };
  }

  /** The view that shows a box, in km, inside the part of the canvas that no panel covers. */
  fit([x0, y0, x1, y1]: readonly [number, number, number, number], view: Partial<View> = {}): View {
    return this.fitAll([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], view);
  }

  /** The same for a list of points, with `margin` pixels to spare on every side. */
  fitAll(points: readonly XY[], view: Partial<View> = {}, margin = 0, padding = this.padding): View {
    const { left, right, top, bottom } = padding, { pitch = this.goal.pitch, bearing = 0 } = view, focal = Math.max(this.height, LEAST_ROOM) / 2 / HALF;
    const w = Math.max(this.width - left - right - 2 * margin, LEAST_ROOM), h = Math.max(this.height - top - bottom - 2 * margin, LEAST_ROOM);
    const sb = Math.sin(bearing * RAD), cb = Math.cos(bearing * RAD), sp = Math.sin(pitch * RAD), cp = Math.cos(pitch * RAD);
    // What lies closer to the reader looks larger, so each step measures the points on screen and corrects the view. It starts from
    // far away: closer up, some points of a flat frame would lie behind the reader.
    let [x, y] = points[0]!, scale = this.least;
    for (let step = 0; step < 14; step++) {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const [px, py] of points) {
        const across = (px - x) * cb - (py - y) * sb, ahead = (px - x) * sb + (py - y) * cb, k = focal / Math.max(focal / scale + ahead * sp, 1e-3);
        x0 = Math.min(x0, across * k); x1 = Math.max(x1, across * k);
        y0 = Math.min(y0, -ahead * cp * k); y1 = Math.max(y1, -ahead * cp * k);
      }
      const across = ((x0 + x1) / 2 - (left - right) / 2) / scale, ahead = ((top - bottom) / 2 - (y0 + y1) / 2) / scale / cp;
      x += across * cb + ahead * sb;
      y += ahead * cb - across * sb;
      scale = clamp(scale * Math.min(w / Math.max(x1 - x0, 1e-6), h / Math.max(y1 - y0, 1e-6)), this.least, SCALE_RANGE[1]);
    }
    return { x, y, scale, bearing, pitch, ...view };
  }

  /** The whole country, or the places that the screen is about. With a pitch of 0 it is seen from straight above. */
  home(pitch: number = HOME_PITCH): View {
    return this.fitAll(this.subject ?? HOME, { bearing: 0, pitch }, Math.min(HOME_MARGIN, SMALL_MARGIN * Math.min(this.width, this.height)), this.homePadding ?? this.padding);
  }

  /** Ease the point we look at to the height of the ground there. Returns true while it still moves. */
  lift(height: number, dt: number): boolean {
    const gap = height - this.groundZ;
    if (gap === 0) return false;
    const done = Math.abs(gap) * this.view.scale < 0.2;
    this.groundZ = done ? height : this.groundZ + gap * (1 - Math.exp(-dt / 0.2));
    this.apply();
    return !done;
  }

  /** Move towards the target. Returns true while there is still something to do. */
  step(dt: number, now: number): boolean {
    const { view, goal, isDragged } = this;
    this.isDragged = false;
    if (this.flight) {
      const { from, to, start, duration, path } = this.flight;
      const t = clamp((now - start) / duration, 0, 1), eased = t * t * (3 - 2 * t);
      const { along, scale } = path(eased);
      view.x = from.x + (to.x - from.x) * along;
      view.y = from.y + (to.y - from.y) * along;
      view.scale = scale;
      view.bearing = from.bearing + turn(from.bearing, to.bearing) * eased;
      view.pitch = from.pitch + (to.pitch - from.pitch) * eased;
      if (t === 1) {
        Object.assign(view, to);
        this.flight = null;
      }
      Object.assign(goal, view);
      this.apply();
      return true;
    }
    const speed = Math.hypot(...this.glide) * view.scale;
    if (speed > 4) {
      goal.x += this.glide[0] * dt;
      goal.y += this.glide[1] * dt;
      const decay = Math.exp(-dt / 0.22);
      this.glide = [this.glide[0] * decay, this.glide[1] * decay];
      this.limit(goal);
      view.x = goal.x;
      view.y = goal.y;
    }
    const ease = 1 - Math.exp(-dt / 0.09);
    const zoom = Math.log(goal.scale / view.scale), spin = turn(view.bearing, goal.bearing), tilt = goal.pitch - view.pitch;
    const dx = (goal.x - view.x) * view.scale, dy = (goal.y - view.y) * view.scale;
    if (speed <= 4 && Math.abs(zoom) < 5e-4 && Math.abs(spin) < 0.01 && Math.abs(tilt) < 0.01 && Math.hypot(dx, dy) < 0.05) {
      Object.assign(view, goal, { x: view.x + dx / view.scale, y: view.y + dy / view.scale });
      this.anchor = null;
      this.apply();
      return isDragged;
    }
    const before = view.scale;
    view.scale *= Math.exp(zoom * ease);
    view.bearing += spin * ease;
    view.pitch += tilt * ease;
    if (this.anchor) {
      // Scaling about a ground point keeps that point still on screen.
      const k = before / view.scale;
      view.x = this.anchor[0] + (view.x - this.anchor[0]) * k;
      view.y = this.anchor[1] + (view.y - this.anchor[1]) * k;
      this.limit(view);
      goal.x = view.x;
      goal.y = view.y;
    } else {
      view.x += (goal.x - view.x) * ease;
      view.y += (goal.y - view.y) * ease;
    }
    this.apply();
    return true;
  }

  /** Ground position under a pixel, at the height of the ground in the centre. Null above the horizon. */
  groundAt(px: number, py: number, z = this.groundZ): XY | null {
    const nx = ((px / this.width) * 2 - 1) * HALF * (this.width / this.height), ny = (1 - (py / this.height) * 2) * HALF;
    const dx = this.right.x * nx + this.up.x * ny - this.back.x;
    const dy = this.right.y * nx + this.up.y * ny - this.back.y;
    const dz = this.right.z * nx + this.up.z * ny - this.back.z;
    if (dz > -0.02) return null;
    const t = (z - this.position.z) / dz;
    return [this.position.x + dx * t, this.position.y + dy * t];
  }

  /** Pixel position of a point; `depth` is its distance along the line of sight, negative behind the camera. */
  screenOf(x: number, y: number, z: number): { x: number; y: number; depth: number } {
    const dx = x - this.position.x, dy = y - this.position.y, dz = z - this.position.z;
    const depth = -(dx * this.back.x + dy * this.back.y + dz * this.back.z);
    const k = this.height / 2 / HALF / depth;
    return {
      x: this.width / 2 + (dx * this.right.x + dy * this.right.y + dz * this.right.z) * k,
      y: this.height / 2 - (dx * this.up.x + dy * this.up.y + dz * this.up.z) * k,
      depth,
    };
  }

  /** Pixels per km at a point, which shrinks slightly with distance. */
  scaleAt(depth: number) {
    return this.height / 2 / HALF / depth;
  }

  /** Box on the ground, in km, that holds everything in view. */
  bounds(margin = 0): [number, number, number, number] {
    const corners = [[0, 0], [this.width, 0], [0, this.height], [this.width, this.height]]
      .map(([px, py]) => this.groundAt(px!, py!)).filter((p) => p !== null);
    const xs = corners.map((p) => p[0]), ys = corners.map((p) => p[1]);
    return [Math.min(...xs) - margin, Math.min(...ys) - margin, Math.max(...xs) + margin, Math.max(...ys) + margin];
  }

  private halt() {
    this.flight = null;
    this.anchor = null;
    this.glide = [0, 0];
  }

  private limit(v: View) {
    v.scale = clamp(v.scale, this.least, SCALE_RANGE[1]);
    v.pitch = clamp(v.pitch, 0, MAX_PITCH);
    v.x = clamp(v.x, EXTENT.x0 + 200, EXTENT.x1 - 200);
    v.y = clamp(v.y, EXTENT.y0 + 200, EXTENT.y1 - 200);
  }

  private apply() {
    const { x, y, scale, bearing, pitch } = this.view;
    const b = bearing * RAD, p = pitch * RAD, sb = Math.sin(b), cb = Math.cos(b), sp = Math.sin(p), cp = Math.cos(p);
    const distance = this.height / (2 * HALF * scale);
    this.right.set(cb, -sb, 0);
    this.up.set(cp * sb, cp * cb, sp);
    this.back.set(-sp * sb, -sp * cb, cp);
    this.position.set(x, y, this.groundZ).addScaledVector(this.back, distance);
    const reach = Math.hypot(this.width, this.height) / scale;
    this.three.aspect = this.width / this.height;
    this.three.near = Math.max(distance - reach * 1.2 - 60, distance * 0.02);
    this.three.far = distance + reach * 1.6 + 60;
    this.three.updateProjectionMatrix();
    this.three.matrix.makeBasis(this.right, this.up, this.back).setPosition(this.position);
    this.three.matrixAutoUpdate = false;
    this.three.matrixWorldNeedsUpdate = true;
    this.three.updateMatrixWorld(true);
  }
}
