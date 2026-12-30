import { lazy, Suspense, type ComponentType } from "react";
import { Skeleton } from "@/ui";
import type { Flows } from "./data";
import { corridorOf } from "./facts";

/** The part of the shared map that this screen uses. A text as `highlight` is the id of a movement. */
interface StageProps { preset: "flows"; highlight?: string | null; onSelect?: (hit: { kind: string; id: string }) => boolean | void }

/** Found by its file, so the choice "Map" is offered only where the map exists. */
const [load] = Object.values(import.meta.glob<Record<string, unknown>>("../../map/MapStage.tsx"));
const Shared = load && lazy(async () => { const m = await load(); return { default: (m.default ?? m.MapStage) as ComponentType<StageProps> }; });
export const hasStage = !!load;

/** The same movements on the map. A click on one chooses its corridor here, as a click in the diagram does. */
export function Stage({ flows }: { flows: Flows }) {
  const choose = (hit: { kind: string; id: string }) => { if (hit.kind !== "flow") return false; flows.pick(corridorOf(hit.id), { list: true }); return true; };
  return Shared && <Suspense fallback={<Skeleton rows={10} />}><Shared preset="flows" highlight={[...flows.chosen][0] ?? null} onSelect={choose} /></Suspense>;
}
