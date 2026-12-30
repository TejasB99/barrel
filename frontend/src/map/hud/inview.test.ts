import { describe, expect, it } from "vitest";
import { MapCamera } from "../engine/camera";
import { project } from "../engine/geo";
import type { HitKind, Listed } from "../engine/types";
import { isOnScreen } from "./InView";

const thing = (kind: HitKind, lon: number, lat: number): Listed => { const [x, y] = project(lon, lat); return { hit: { kind, layer: kind, id: "", x, y, distance: 0 }, name: "", size: "", weight: 0 }; };
/** The Gulf Coast from Galveston to Mobile, on a laptop. */
function gulf(padding: Partial<MapCamera["padding"]> = {}) {
  const camera = new MapCamera();
  camera.resize(1256, 786);
  camera.padding = { left: 8, right: 52, top: 42, bottom: 52, ...padding };
  camera.jump({ x: 330, y: 760, scale: 1.3, bearing: 0, pitch: 38 });
  return camera;
}

describe("what is in view", () => {
  it("is what the reader can see, not what waits at the edge of the picture", () => {
    const camera = gulf(), sees = (l: Listed) => isOnScreen(l, camera);
    expect(sees(thing("refinery", -95.01, 29.74))).toBe(true);
    // Corpus Christi lies a few pixels to the left of this view. An event there must not appear in the legend.
    expect(sees(thing("event", -97.43, 27.81))).toBe(false);
    expect(sees(thing("hub", -87.63, 41.88))).toBe(false);
  });

  it("leaves out what lies under an open list", () => {
    const houston = thing("terminal", -95.2, 29.73);
    expect(isOnScreen(houston, gulf())).toBe(true);
    expect(isOnScreen(houston, gulf({ left: 520 }))).toBe(false);
  });

  it("keeps lines and areas, which reach into the picture from outside", () => {
    for (const kind of ["pipeline", "flow", "waterway", "basin", "storm"] as const) expect(isOnScreen(thing(kind, -80, 40), gulf())).toBe(true);
  });
});
