import { lazy, Suspense } from "react";
import { useParam } from "@/app/params";
import { Segmented, Skeleton } from "@/ui";
import { Market } from "./Market";

const MorningBrief = lazy(() => import("./MorningBrief"));

/** The first screen: the market now, or the morning brief. */
export default function Overview() {
  const [view, setView] = useParam<"market" | "brief">("view", "market"), isBrief = view === "brief";
  const switcher = <Segmented label="View" value={isBrief ? "brief" : "market"} onChange={setView} options={[{ value: "market", label: "Market" }, { value: "brief", label: "Morning brief" }]} />;
  return isBrief ? <Suspense fallback={<Skeleton rows={16} />}><MorningBrief switcher={switcher} /></Suspense> : <Market switcher={switcher} />;
}
