/**
 * Coordinates. Everything on the map lives on one flat plane in kilometres: x east, y north, z up.
 *
 * The plane is the U.S. Albers equal-area projection (EPSG:5070), so every hexagon covers the same real area.
 * Alaska and Hawaii are moved and rescaled into insets off southern California. `tools/hexworld/geo.py` holds the
 * same constants, and `geo.test.ts` compares both against points worked out by PROJ.
 */

const A = 6378.137; // GRS80 semi-major axis, km
const E2 = 0.0066943800229;
const E = Math.sqrt(E2);
const RAD = Math.PI / 180;

export type XY = [number, number];

interface Albers { lat0: number; lon0: number; sp1: number; sp2: number }

const m = (sin: number) => Math.sqrt(1 - sin * sin) / Math.sqrt(1 - E2 * sin * sin);
const q = (sin: number) =>
  (1 - E2) * (sin / (1 - E2 * sin * sin) - Math.log((1 - E * sin) / (1 + E * sin)) / (2 * E));

function albers({ lat0, lon0, sp1, sp2 }: Albers) {
  const s1 = Math.sin(sp1 * RAD), s2 = Math.sin(sp2 * RAD);
  const n = (m(s1) ** 2 - m(s2) ** 2) / (q(s2) - q(s1));
  const c = m(s1) ** 2 + n * q(s1);
  const radius = (sin: number) => (A * Math.sqrt(Math.max(c - n * q(sin), 0))) / n;
  const rho0 = radius(Math.sin(lat0 * RAD));
  return {
    forward(lon: number, lat: number): XY {
      const rho = radius(Math.sin(lat * RAD));
      const theta = n * (((lon - lon0 + 540) % 360) - 180) * RAD;
      return [rho * Math.sin(theta), rho0 - rho * Math.cos(theta)];
    },
    inverse(x: number, y: number): XY {
      const dy = rho0 - y;
      const target = (c - ((x * x + dy * dy) * n * n) / (A * A)) / n;
      let phi = Math.asin(Math.max(-1, Math.min(1, target / 2)));
      for (let i = 0; i < 6; i++) {
        const sin = Math.sin(phi);
        phi += (((1 - E2 * sin * sin) ** 2) / (2 * Math.cos(phi))) * ((target - q(sin)) / (1 - E2));
      }
      return [lon0 + Math.atan2(x, dy) / n / RAD, phi / RAD];
    },
  };
}

const LOWER_48 = albers({ lat0: 23, lon0: -96, sp1: 29.5, sp2: 45.5 });

export interface Inset {
  id: "AK" | "HI";
  /** Frame on the map plane: x0, y0, x1, y1. */
  rect: [number, number, number, number];
  scale: number;
  /** Point of the inset's own projection that sits at the middle of the frame. */
  source: XY;
  contains: (lon: number, lat: number) => boolean;
  projection: ReturnType<typeof albers>;
}

export const INSETS: Inset[] = [
  {
    id: "AK", rect: [-3060, 250, -2280, 870], scale: 0.3, source: [200, 1400],
    contains: (lon, lat) => lat > 50 && (lon < -129.5 || lon > 170),
    projection: albers({ lat0: 50, lon0: -154, sp1: 55, sp2: 65 }),
  },
  {
    id: "HI", rect: [-3060, -310, -2280, 190], scale: 1.15, source: [-60, 830],
    contains: (lon, lat) => lat < 23.5 && lon < -153 && lon > -162,
    projection: albers({ lat0: 13, lon0: -157, sp1: 8, sp2: 18 }),
  },
];

const middle = ({ rect }: Inset): XY => [(rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2];

export const insetAt = (x: number, y: number) =>
  INSETS.find(({ rect }) => x >= rect[0] && x <= rect[2] && y >= rect[1] && y <= rect[3]);

/** Longitude and latitude to the map plane, in km. Alaska and Hawaii land in their insets. */
export function project(lon: number, lat: number): XY {
  const inset = INSETS.find((i) => i.contains(lon, lat));
  if (!inset) return LOWER_48.forward(lon, lat);
  const [x, y] = inset.projection.forward(lon, lat), [mx, my] = middle(inset);
  return [mx + (x - inset.source[0]) * inset.scale, my + (y - inset.source[1]) * inset.scale];
}

/** The same without the insets, for shapes such as Canada that run past the limit of the Alaska inset. */
export const projectMain = (lon: number, lat: number): XY => LOWER_48.forward(lon, lat);

/** The map plane back to longitude and latitude. */
export function unproject(x: number, y: number): XY {
  const inset = insetAt(x, y);
  if (!inset) return LOWER_48.inverse(x, y);
  const [mx, my] = middle(inset);
  return inset.projection.inverse(inset.source[0] + (x - mx) / inset.scale, inset.source[1] + (y - my) / inset.scale);
}

/** The whole drawn world, in km. */
export const EXTENT = { x0: -3100, y0: -450, x1: 3100, y1: 3650 } as const;
/** What the home view shows: the outermost corners of the lower 48 states, and the frames of both insets. */
export const HOME: readonly XY[] = [
  ...([[-124.8, 48.4], [-95.2, 49.4], [-68.3, 47.5], [-66.9, 44.8], [-80, 25.8], [-81.8, 24.5], [-97.2, 25.8]] as XY[]).map(([lon, lat]) => projectMain(lon, lat)),
  ...INSETS.flatMap(({ rect: [x0, y0, , y1] }): XY[] => [[x0, y0], [x0, y1]]),
];

/** Heights are drawn eight times too tall. It keeps relief visible and still subtle. */
export const HEIGHT_SCALE = 8;
export const heightOf = (metres: number) => (Math.max(metres, 0) / 1000) * HEIGHT_SCALE;
/** The sea sits a little below the lowest land, so every coast shows an edge. */
export const SEA_Z = -1.2;

const SQRT3 = Math.sqrt(3);

/**
 * Pointy-top hexagons in rows; odd rows shift right by half a hexagon. Row 0 is the southernmost row.
 * Level 1 has a third of the radius of level 0, and every level 0 centre is also a level 1 centre.
 */
export class HexGrid {
  readonly width: number;
  readonly rise: number;
  readonly cols: number;
  readonly rows: number;

  constructor(readonly radius: number, cols?: number, rows?: number) {
    this.width = SQRT3 * radius;
    this.rise = 1.5 * radius;
    this.cols = cols ?? Math.ceil((EXTENT.x1 - EXTENT.x0) / this.width) + 1;
    this.rows = rows ?? Math.ceil((EXTENT.y1 - EXTENT.y0) / this.rise) + 1;
  }

  get size() { return this.cols * this.rows; }

  center(cell: number): XY {
    const row = Math.floor(cell / this.cols), col = cell - row * this.cols;
    return [EXTENT.x0 + this.width * (col + 0.5 * (row & 1)), EXTENT.y0 + this.rise * row];
  }

  /** Cell holding a point, or -1 outside the grid. */
  cellAt(x: number, y: number): number {
    const px = x - EXTENT.x0, py = y - EXTENT.y0;
    const cx = ((SQRT3 / 3) * px - py / 3) / this.radius, cz = ((2 / 3) * py) / this.radius, cy = -cx - cz;
    let rx = Math.round(cx), rz = Math.round(cz);
    const ry = Math.round(cy);
    const dx = Math.abs(rx - cx), dy = Math.abs(ry - cy), dz = Math.abs(rz - cz);
    if (dx > dy && dx > dz) rx = -ry - rz;
    else if (dy <= dz) rz = -rx - ry;
    const col = rx + (rz - (rz & 1)) / 2;
    return col >= 0 && col < this.cols && rz >= 0 && rz < this.rows ? (rz * this.cols + col) | 0 : -1;
  }

  /** The six neighbours, anticlockwise from the east; -1 where the grid ends. */
  neighbors(cell: number): number[] {
    const row = Math.floor(cell / this.cols), col = cell - row * this.cols, odd = row & 1;
    const at = (c: number, r: number) => (c >= 0 && c < this.cols && r >= 0 && r < this.rows ? r * this.cols + c : -1);
    return [at(col + 1, row), at(col + odd, row + 1), at(col + odd - 1, row + 1),
      at(col - 1, row), at(col + odd - 1, row - 1), at(col + odd, row - 1)];
  }
}

/** Corner k of a unit hexagon, anticlockwise from the lower right. Edge k joins corners k and k + 1 and faces neighbour k. */
export const hexCorner = (k: number): XY => [Math.cos((60 * k - 30) * RAD), Math.sin((60 * k - 30) * RAD)];

/** Large hexagons (level 0) and small hexagons (level 1). The small grid reaches every centre of the large one. */
export const LARGE = new HexGrid(24);
export const SMALL = new HexGrid(8, 3 * LARGE.cols, 3 * LARGE.rows - 2);
