import { refineryKm, refinerySize, unitKm } from "../engine/detail";
import { project, type XY } from "../engine/geo";
import type { Frame, Layer } from "../engine/types";
import type { SceneContext } from "../scene";
import type { Placed } from "../sites";
import { watchGround } from "../sites/ground";
import { STANDS } from "../storage/stands";
import type { Clearings, Site } from "./clearings";

/** The courses of the great pipelines. */
type Routes = readonly (readonly XY[])[];

/** Least radius in km of the clearing around a site. The picture has 3 km for each pixel, so a smaller one would get lost. */
const LEAST = 2.5;

/**
 * Keeps trees and mountains off the ground of refineries, other sites, tank groups and the great pipelines. Refineries and
 * sites move apart on crowded coasts and take other places as the map zooms, so their own layers say where they stand now.
 */
export function keepRoom({ engine, inputs }: SceneContext, clearings: Clearings) {
  let stands: Placed | null | undefined, routes: Routes | null = null, sites: readonly Site[] = [], groups = "";
  const plants = (): Site[] => {
    const { scale } = engine.camera.view, by = unitKm(scale) / refineryKm(scale), now = stands;
    if (!now) return (inputs.get("refineries")?.refineries ?? []).map(({ lon, lat, capacity_bcd }) => ({ at: project(lon, lat), size: refinerySize(capacity_bcd / 1000) }));
    // The answer of `at` is reused, so each one is read before the next.
    return now.things.map((_, i): Site => { const { x, y, size } = now.at(i, scale); return { at: [x, y], size: size * by }; }).filter(({ size }) => size > 0.02);
  };
  const draw = () => clearings.draw({ sites: [...plants(), ...sites] });
  const watch = watchGround(engine, (ground) => {
    const least = (2 * LEAST) / refineryKm(engine.camera.view.scale);
    sites = ground.map(({ at, size }) => ({ at, size: Math.max(size, least) }));
    draw();
  });
  const stops = [
    inputs.on("refineries", draw),
    // Each regional tank group stands on ground of its own. Crude shows other groups than the products do.
    inputs.on("gauges", (answer) => {
      const ids = answer?.gauges.map((g) => g.id) ?? [];
      if (!ids.length || ids.join() === groups) return;
      groups = ids.join();
      clearings.draw({ groups: ids.flatMap((id) => STANDS[id] ?? []).map(({ at }) => at) });
    }),
  ];
  return {
    /** Call it before each picture. */
    update(frame: Frame) {
      const now = engine.get<Layer & { stands?: Placed | null }>("refineries")?.stands;
      if (now !== stands) { stands = now; draw(); }
      const lines = (frame.shown("pipelines") > 0.5 && engine.get<Layer & { routes?: Routes | null }>("pipelines")?.routes) || null;
      if (lines !== routes) { routes = lines; clearings.draw({ pipelines: lines ?? [] }); }
      watch(frame);
    },
    stop() { for (const stop of stops) stop(); },
  };
}
