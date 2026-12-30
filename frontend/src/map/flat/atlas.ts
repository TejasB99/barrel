import type { MapEngine } from "../engine/engine";
import type { XY } from "../engine/geo";
import type { LineSet } from "../engine/lines";
import type { World } from "../engine/world";
import type { Course } from "./edges";
import { loadHills } from "./fill";
import type { FineRegion } from "./regions";
import { loadIslands, loadLakes, loadNeighbours, loadStates, seams, type Lake, type Ring, type Shape } from "./shapes";
import { Shores } from "./shores";

/** Shapes beyond the states, and the lines that only they can tell apart. */
export interface Rest {
  neighbours: Shape[];
  lakes: Lake[];
  /** Coast of the country, Great Lakes included. */
  coasts: Course[];
  farCoasts: Ring[];
  /** Borders with Canada and Mexico, and between their provinces. */
  countryLines: Course[];
  provinceLines: Ring[];
}

/** A line between two states: inside one region, between two parts of the East Coast, or between two regions. */
export interface Seam extends Course { kind: "state" | "part" | "region"; sides: [FineRegion, FineRegion] }

/** The true shapes, shared by the flat layers. The states come first; everything else follows when it is needed. */
export class Atlas {
  readonly seams: Seam[];
  /** Finer land along the coasts, for close views. */
  readonly shores: Shores;
  private pending: Promise<Rest> | null = null;

  private constructor(readonly engine: MapEngine, readonly world: World, readonly states: Shape[]) {
    this.shores = new Shores(engine);
    const found = seams(states, (a, b) => (b === null ? null : [states[a]!.region, states[b]!.region].sort().join(" ")));
    this.seams = [...found].flatMap(([pair, lines]) => {
      const sides = pair.split(" ") as Seam["sides"], [one, two] = sides;
      const kind = one === two ? "state" : one.slice(0, 2) === two.slice(0, 2) ? "part" : "region";
      return lines.map((points): Seam => ({ kind, points, sides }));
    });
  }

  static async open(engine: MapEngine, world: World) { return new Atlas(engine, world, await loadStates()); }

  rest(): Promise<Rest> {
    return (this.pending ??= (async () => {
      loadHills(() => this.engine.invalidate());
      const [near, islands, lakes] = await Promise.all([loadNeighbours(), loadIslands(), loadLakes()]);
      const neighbours = [...near, ...islands], home = this.states.length, all: { polygons: Ring[][] }[] = [...this.states, ...neighbours];
      const country = (i: number) => (i < home ? "US" : neighbours[i - home]!.code.slice(0, 2)), region = (i: number) => this.states[i]!.region;
      const lines = seams(all, (a, b) => {
        if (b === null) return a < home ? `coast ${region(a)}` : "far";
        const one = country(a), two = country(b);
        return one !== two ? `country ${a < home ? region(a) : b < home ? region(b) : ""}` : one === "US" ? null : "province";
      });
      const inWorld = (list: Ring[] = []) => list.map(trim).flat();
      const ofRegions = (kind: string) => [...lines].filter(([name]) => name.startsWith(kind)).flatMap(([name, list]) => {
        const code = name.split(" ")[1] as FineRegion | "";
        return inWorld(list).map((points): Course => ({ points, sides: code ? [code, null] : undefined }));
      });
      return {
        neighbours, lakes, coasts: ofRegions("coast"), farCoasts: inWorld(lines.get("far")),
        countryLines: ofRegions("country"), provinceLines: inWorld(lines.get("province")),
      };
    })());
  }

  /** Run once the first picture is up and the browser has nothing better to do. */
  whenCalm(run: () => void) {
    const wait = () => setTimeout(() => idle(run), 2500);
    if (this.engine.isReady) wait();
    else this.engine.on("ready", wait);
  }

  private readonly waiting: LineSet[] = [];
  /** Build every detail of a set of lines in quiet moments, a little at a time, so no zoom and no mode has to wait for it. */
  prepare(set: LineSet) {
    this.waiting.push(set);
    if (this.waiting.length > 1) return;
    const work = () => {
      if (!this.waiting[0]!.prepare()) this.waiting.shift();
      if (this.waiting.length) idle(work);
    };
    this.whenCalm(work);
  }
}

const idle = (run: () => void) => { if ("requestIdleCallback" in window) requestIdleCallback(run, { timeout: 3000 }); else setTimeout(run, 50); };

/** Shapes were cut to a box. Leave out the pieces of outline that only follow its sides. */
function trim(line: Ring): Ring[] {
  const out: Ring[] = [];
  let run: Ring = [];
  for (let i = 1; i < line.length; i++) {
    const a = line[i - 1]!, b = line[i]!;
    if (onSide(a, b)) { if (run.length > 1) out.push(run); run = []; continue; }
    if (!run.length) run.push(a);
    run.push(b);
  }
  if (run.length > 1) out.push(run);
  return out;
}
const SIDES = { x: [-4200, 4200, -3060, -2280], y: [-1500, 4700, 250, 870] };
const onSide = (a: XY, b: XY) => (a[0] === b[0] && SIDES.x.includes(a[0])) || (a[1] === b[1] && SIDES.y.includes(a[1]));
