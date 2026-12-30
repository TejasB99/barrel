import { groupKm } from "../engine/detail";
import { project, type XY } from "../engine/geo";
import type { World } from "../engine/world";
import type { Ground } from "../engine/types";

/**
 * Where each tank group stands, and where its text goes. The places were chosen by eye at the home view and at the Gulf
 * view: inside the region, near the middle of its storage, on level ground, and clear of refining centres and of each
 * other. A region's tank does not stand for one site, so its place is illustrative, and the card says so.
 */
export interface Stand {
  /** Line above the figure: two spaces part the code from the name. */
  name: string;
  /** The same on a small map. */
  short: string;
  /** First words of the card, and the line below them where the tank stands for something else than a region. */
  title: string;
  subtitle?: string;
  at: XY;
  /** Side of the tank on which its text is written. */
  side: "left" | "right";
  /** True for a region: its tank would look like a real site from close by, so it goes away there. */
  isRegion: boolean;
  /** Real places that the tank speaks for. Fine lines lead to them. */
  sites?: readonly XY[];
}

const region = (code: string, name: string, lon: number, lat: number, side: Stand["side"]): Stand =>
  ({ name: `PADD ${code.slice(1)}  ${name}`, short: `PADD ${code.slice(1)}`, title: `All of PADD ${code.slice(1)}`, at: project(lon, lat), side, isRegion: true });

export const STANDS: Readonly<Record<string, Stand>> = {
  // South and east of the pipelines from the Gulf Coast, so that no tank hides them: they run by Atlanta and Greensboro to Baltimore.
  P1: region("P1", "East Coast", -78.2, 34.6, "right"),
  P1A: region("P1A", "New England", -70.9, 44.1, "left"),
  P1B: region("P1B", "Central Atlantic", -77.4, 41.3, "left"),
  // In the south of Georgia its text has room on the sea side, also on a laptop. Further east it would change sides and lie on the pipelines.
  P1C: region("P1C", "Lower Atlantic", -82.4, 31.2, "right"),
  P2: region("P2", "Midwest", -93.3, 42.4, "left"),
  P3: region("P3", "Gulf Coast", -98.7, 31.6, "left"),
  P4: region("P4", "Rocky Mountain", -106.5, 46.4, "left"),
  P5: region("P5", "West Coast", -118.9, 43.0, "left"),
  // Its tank farms lie south and east of the town. The tank would cover them close up, so it stands 30 km north and a little east
  // of them: nine pixels at the home view. There it also leaves the refineries of Ponca City and Tulsa in sight.
  CUSHING: {
    name: "Cushing", short: "Cushing", title: "Cushing, Oklahoma", subtitle: "Delivery point of the WTI contract", at: project(-96.61, 36.255), side: "right", isRegion: false,
    sites: [project(-96.767, 35.985)],
  },
  // The four sites lie among the refineries of the coast, so the tank stands inland of them and fine lines lead there.
  SPR: {
    name: "Strategic Petroleum Reserve", short: "Reserve", title: "Strategic Petroleum Reserve", subtitle: "Four underground sites in Texas and Louisiana", at: project(-92.75, 31.95), side: "right", isRegion: false,
    sites: [project(-95.3771, 28.9165), project(-94.2438, 29.7496), project(-93.4034, 29.9953), project(-91.3082, 30.3166)],
  },
};

const RING = Array.from({ length: 12 }, (_, i): XY => { const r = i < 6 ? 0.92 : 0.55, a = ((60 * i + (i < 6 ? 30 : 0)) * Math.PI) / 180; return [Math.cos(a) * r, Math.sin(a) * r]; });

/** Height on which a group stands at a scale: the highest ground under its base, so that no tile cuts into it. */
export function footing(world: World, [x, y]: XY, scale: number, out: Ground = { z0: 0, z1: 0 }): Ground {
  const km = groupKm(scale) / 2, middle = world.ground(x, y);
  out.z0 = middle.z0;
  out.z1 = middle.z1;
  for (const [dx, dy] of RING) {
    const { z0, z1 } = world.ground(x + dx * km, y + dy * km);
    out.z0 = Math.max(out.z0, z0);
    out.z1 = Math.max(out.z1, z1);
  }
  return out;
}
