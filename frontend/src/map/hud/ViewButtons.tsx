import { useEffect, useState } from "react";
import { useShortcut } from "@/app/keys";
import { usePrefs } from "@/app/prefs";
import { Icon } from "@/ui/icons";
import type { MapEngine } from "../engine/engine";
import { isFlat as looksDown, tiltMap } from "../engineHost";
import { level } from "./address";
import { useMapMemory } from "./memory";
import s from "./hud.module.css";

const HOME = "M2.6 7.7 8 3l5.4 4.7M4.2 6.6v6.4h7.6V6.6", MINUS = "M3.5 8h9", PAUSE = "M5.4 4v8M10.6 4v8", MOVE = "M1.8 5.4c2-1.9 4-1.9 6.2 0s4.2 1.9 6.2 0M1.8 10.6c2-1.9 4-1.9 6.2 0s4.2 1.9 6.2 0";
const STEP = 1.6;

/** Zoom, tilt, north, the whole country, and a switch for everything that moves by itself. */
export function ViewButtons({ engine, onHome, keys, isStatic = false }: { engine: MapEngine; onHome: () => void; /** Only one map on the screen should have the keys. */ keys: boolean; /** Nothing on this map moves by itself, so there is nothing to stop. */ isStatic?: boolean }) {
  const [{ bearing, isFlat }, setLook] = useState(() => lookOf(engine)), moving = useMapMemory((m) => m.moving), motion = usePrefs((p) => p.motion);
  useEffect(() => {
    const read = () => setLook((old) => { const now = lookOf(engine); return now.bearing === old.bearing && now.isFlat === old.isFlat ? old : now; });
    read();
    return engine.on("view", read);
  }, [engine]);

  const zoom = (factor: number) => { engine.camera.zoomBy(factor); engine.invalidate(); };
  const tilt = () => tiltMap(engine);
  useShortcut("r", "Show the whole country", onHome, keys);
  useShortcut("t", isFlat ? "Tilt the map" : "Look straight down on the map", tilt, keys);
  const isStill = motion === "off" || engine.reducedMotion;
  return (
    <div className={s.view} role="group" aria-label="View">
      <div>
        <button type="button" aria-label="Zoom in" data-tip="Zoom in (+)" onClick={() => zoom(STEP)}><Icon name="plus" size={14} /></button>
        <button type="button" aria-label="Zoom out" data-tip="Zoom out (-)" onClick={() => zoom(1 / STEP)}><Icon path={MINUS} size={14} /></button>
      </div>
      <div>
        <button type="button" aria-label={isFlat ? "Tilt the map" : "Look straight down"} data-tip={isFlat ? "Tilt the map (T)" : "Look straight down (T)"} onClick={tilt}>{isFlat ? "3D" : "2D"}</button>
        <button type="button" aria-label="Turn north up" data-tip={bearing === 0 ? "North is up" : "Turn north up"} disabled={bearing === 0} onClick={() => engine.flyTo({ bearing: 0 }, 0.6)}>
          <svg width={14} height={14} viewBox="0 0 16 16" aria-hidden="true" style={{ transform: `rotate(${-bearing}deg)` }}><path d="M8 1.5 11 8H5z" fill="currentColor" /><path d="M8 14.5 5 8h6z" fill="none" stroke="currentColor" strokeWidth={1.1} /></svg>
        </button>
        <button type="button" aria-label="Show the whole country" data-tip="Show the whole country (R)" onClick={onHome}><Icon path={HOME} size={14} /></button>
      </div>
      {!isStatic && <div>
        <button type="button" aria-label={moving ? "Stop all movement" : "Let the map move"} aria-pressed={!moving} disabled={isStill}
          data-tip={isStill ? "Movement is off in the settings of BARREL or of this computer." : moving ? "Stop ships and flow marks" : "Let ships and flow marks move"} onClick={() => useMapMemory.setState({ moving: !moving })}>
          <Icon path={moving ? PAUSE : MOVE} size={14} />
        </button>
      </div>}
    </div>
  );
}

function lookOf(engine: MapEngine) {
  const bearing = Math.round(level(engine.camera.view.bearing));
  return { bearing: bearing + 0, isFlat: looksDown(engine) };
}
