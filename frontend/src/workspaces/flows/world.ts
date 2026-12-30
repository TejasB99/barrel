/** A flat map of the world with the Americas in the middle. A degree has the same length in both directions. */
const EDGE = 88, NORTH = 78, SOUTH = -57;
/** Width of the whole world in the units of the map, and one degree. */
const WIDTH = 1000, UNIT = WIDTH / 360, HEIGHT = (NORTH - SOUTH) * UNIT;
const down = (lat: number) => (NORTH - lat) * UNIT;

export type Point = readonly [x: number, y: number];
/** Longitude and latitude to a position on the map. */
export const project = (lon: number, lat: number): Point => [((lon - EDGE + 720) % 360) * UNIT, down(lat)];

type Ring = [number, number][];
interface Land { features: { geometry: { type: string; coordinates: Ring[] | Ring[][] } }[] }

/** The outline of all land as one path. Points closer than the eye can see are left out, and so are the smallest islands and Antarctica. */
export function outline(land: Land): string {
  const parts: string[] = [], step = 1;
  for (const { geometry: g } of land.features) {
    for (const [ring] of (g.type === "Polygon" ? [g.coordinates] : g.coordinates) as Ring[][]) {
      if (!ring || ring.every(([, lat]) => lat < -60)) continue;
      // Drawn as if the map began at the date line. It is shown more than once, so that countries across the edge are whole.
      const at = ring.map(([lon, lat]) => [(lon + 180) * UNIT, down(lat)] as const), xs = at.map((p) => p[0]), ys = at.map((p) => p[1]);
      if (Math.max(...xs) - Math.min(...xs) < 2 && Math.max(...ys) - Math.min(...ys) < 2) continue;
      let last = at[0]!, path = `M${last[0].toFixed(1)} ${last[1].toFixed(1)}`;
      for (const p of at) if (Math.hypot(p[0] - last[0], p[1] - last[1]) >= step) { path += `L${p[0].toFixed(1)} ${p[1].toFixed(1)}`; last = p; }
      parts.push(`${path}Z`);
    }
  }
  return parts.join("");
}

/** The part of the world on screen: its top left corner in map units, and the pixels of one unit. */
export interface View { x: number; y: number; scale: number }
/** Never closer than this part of the world, so that a neighbour does not fill the panel on its own. */
const CLOSEST = 0.32;
/** Room around the outermost places for circles and names, in pixels. */
const ROOM = { side: 64, top: 24 };
/** A place, and the radius of its circle in pixels. */
export type Disc = readonly [x: number, y: number, r?: number];

/** The largest scale at which every circle is whole between the top and the bottom of the panel. */
function whole(discs: Disc[], height: number): number {
  let scale = Infinity;
  for (const [, high, r = 0] of discs) for (const [, low, q = 0] of discs) if (low > high) scale = Math.min(scale, (height - 4 - r - q) / (low - high));
  return scale;
}

/** Show all the places given, as large as the panel allows. Only a very wide and low panel shows a part of the world twice. */
export function frame(points: Disc[], width: number, height: number): View {
  const range = (axis: 0 | 1) => { const all = points.map((p) => p[axis]); return all.length ? [Math.min(...all), Math.max(...all)] as const : axis ? [0, HEIGHT] as const : [0, WIDTH] as const; };
  const [x0, x1] = range(0), [y0, y1] = range(1), fit = (size: number, room: number, span: number) => (size - 2 * Math.min(room, size / 4)) / Math.max(1, span);
  const once = width / WIDTH, wanted = Math.min(width / (WIDTH * CLOSEST), fit(height, ROOM.top, y1 - y0), Math.max(once, fit(width, ROOM.side, x1 - x0)));
  // Rather less room at the top and the bottom than the same continent on both sides, as long as the circles stay whole.
  const low = wanted < once, scale = low ? Math.max(wanted, Math.min(once, whole(points, height))) : wanted, edge = (side: 1 | -1) => side * Math.max(...points.map(([, y, r = 0]) => side * y + r / scale));
  const tall = height / scale, middle = (low && points.length ? edge(-1) + edge(1) : y0 + y1) / 2 - tall / 2;
  return { x: (x0 + x1) / 2 - width / scale / 2, y: tall >= HEIGHT ? (HEIGHT - tall) / 2 : Math.max(0, Math.min(HEIGHT - tall, middle)), scale };
}
/** Where each visible copy of the outline begins. */
export function copies(v: View, width: number): number[] {
  const first = -(EDGE + 180) * UNIT;
  return [-1, 0, 1, 2, 3].map((k) => first + k * WIDTH).filter((x) => x + WIDTH > v.x && x < v.x + width / v.scale);
}

export interface Spot { id: string; name: string; x: number; y: number; r: number; value: number }
export interface Label { id: string; text: string; x: number; y: number; end: boolean }

/** Names beside the largest circles. A name that would touch another name or a larger circle is left out: the table has them all. */
export function labels(spots: Spot[], width: number, height: number, widthOf: (text: string) => number, first: string | null, most = 9): Label[] {
  const taken = spots.slice(0, 14).map((s) => ({ x0: s.x - s.r, x1: s.x + s.r, y0: s.y - s.r, y1: s.y + s.r, id: s.id })), out: Label[] = [];
  const order = [...spots].sort((a, b) => Number(b.id === first) - Number(a.id === first) || b.value - a.value);
  for (const s of order.slice(0, most + 6)) {
    if (out.length >= most) break;
    const w = widthOf(s.name);
    for (const end of [false, true]) {
      const x0 = end ? s.x - s.r - 4 - w : s.x + s.r + 4, box = { x0, x1: x0 + w, y0: s.y - 7, y1: s.y + 7, id: s.id };
      if (box.x0 < 2 || box.x1 > width - 2 || box.y0 < 0 || box.y1 > height) continue;
      if (taken.some((t) => t.id !== s.id && t.x0 < box.x1 && t.x1 > box.x0 && t.y0 < box.y1 && t.y1 > box.y0)) continue;
      taken.push({ ...box, id: `name:${s.id}` });
      out.push({ id: s.id, text: s.name, x: end ? s.x - s.r - 4 : s.x + s.r + 4, y: s.y, end });
      break;
    }
  }
  return out;
}
