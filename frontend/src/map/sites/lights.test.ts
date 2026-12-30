import { describe, expect, it, vi } from "vitest";
import { MapCamera } from "../engine/camera";
import type { Frame } from "../engine/types";
import { Glow } from "../refineries/glow";
import type { SceneContext } from "../scene";
import { Lights, type Lamp } from "./lights";

const GROUND = { z0: 0, z1: 0 };
const lamp = (x: number, more: Partial<Lamp> = {}): Lamp => ({ thing: { x, y: 1500, ground: GROUND, size: 0.5 }, from: 1, to: 1e9, strength: 0.6, ...more });

/** Strength of each light in one picture. `plant` is the place of a refinery. */
function lit(lamps: Record<string, Lamp[]>, { scale = 3, off = [] as string[], plant = null as number | null } = {}): number[] {
  const camera = new MapCamera(), stands = { things: [0], at: () => ({ x: plant!, y: 1500, size: 1 }) }, engine = { get: () => (plant === null ? undefined : { stands }) };
  camera.resize(1600, 900);
  camera.jump({ x: 0, y: 1500, scale, pitch: 0, bearing: 0 });
  const lights = new Lights({ engine } as unknown as SceneContext), mix = { hex: 1, terminal: 0, fundamentals: 0, flows: 0 };
  for (const [id, list] of Object.entries(lamps)) lights.put(id, list);
  const add = vi.spyOn(Glow.prototype, "add");
  lights.update({ view: camera.view, camera, scale, bounds: camera.bounds(20), mix, shown: (id: string) => (off.includes(id) ? 0 : 1) } as unknown as Frame);
  const strengths = add.mock.calls.map(([, , , , strength]) => strength);
  add.mockRestore();
  return strengths;
}

describe("the light of the sites", () => {
  it("shines only where a site stands and is in view", () => {
    expect(lit({ terminals: [lamp(0), lamp(9000), lamp(40, { from: 6 }), lamp(80, { to: 2 })] })).toHaveLength(1);
  });

  it("goes out with its layer", () => {
    expect(lit({ terminals: [lamp(0)], rail: [lamp(200)] }, { off: ["rail"] })).toHaveLength(1);
  });

  it("gives way to its neighbours", () => {
    const [alone] = lit({ terminals: [lamp(0)] }), crowd = lit({ terminals: [lamp(0), lamp(8), lamp(16)], ports: [lamp(4)] });
    expect(alone).toBeCloseTo(0.6, 2);
    expect(Math.max(...crowd)).toBeLessThan(alone! * 0.7);
    // Together they are brighter than one, but not by much.
    expect(crowd.reduce((a, b) => a + b)).toBeLessThan(alone! * 2);
  });

  it("nearly goes out beside a refinery, which lights the same ground", () => {
    expect(lit({ terminals: [lamp(0)] }, { plant: 3 })[0]).toBeLessThan(0.25);
    expect(lit({ terminals: [lamp(0)] }, { plant: 400 })[0]).toBeCloseTo(0.6, 2);
  });
});
