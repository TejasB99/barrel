import { lazy, Suspense } from "react";
import type { MapStage as Stage } from "@/map/MapStage";
import { Skeleton } from "@/ui";

const MapStage = lazy(async () => ({ default: (await import("@/map/MapStage")).MapStage }));

/** The map of this screen. Its code is large, so it loads after the tables. */
export const MapHere = (props: Parameters<typeof Stage>[0]) => <Suspense fallback={<Skeleton rows={6} />}><MapStage height="100%" {...props} /></Suspense>;
