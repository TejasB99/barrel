import { lazy, Suspense, useState } from "react";
import { useShortcut } from "@/app/keys";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, Skeleton } from "@/ui";
import { MapStage } from "@/map/MapStage";
import type { DrawerTab } from "./Drawer";
import s from "./map.module.css";

const Drawer = lazy(() => import("./Drawer"));

/** The whole petroleum system on one map. A drawer below it holds the charts of the chosen region. */
export default function PhysicalMap() {
  const [tab, setTab] = useParam<DrawerTab | "">("drawer", ""), [lit, setLit] = useState<string | null>(null), vocab = useVocab(), region = useApp((a) => a.region);
  const toggle = () => setTab(tab ? null : "stocks"), name = vocab.region(region)?.short ?? region;
  useShortcut("d", tab ? "Close the charts under the map" : "Open the charts of the region under the map", toggle);
  return (
    <div className={s.screen}>
      <h1 className="sr">Physical map</h1>
      <div className={s.map}>
        <MapStage preset="full" highlight={tab === "moves" ? lit : null}
          foot={<Button quiet small aria-expanded={!!tab} data-tip={tab ? "Close the charts (D)" : `Stocks, balance, movements, forecast and scenario for ${name} (D)`} onClick={toggle}>{tab ? "Close charts" : "Charts"}</Button>} />
      </div>
      {tab && <div className={s.drawer}><Suspense fallback={<Skeleton rows={7} />}><Drawer tab={tab} onTab={setTab} onPoint={setLit} /></Suspense></div>}
    </div>
  );
}
