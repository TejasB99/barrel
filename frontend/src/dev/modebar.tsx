/** The mode bar of the map over a real map, in both sizes. Open /src/dev/modebar.html. For engineers only. */
import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/ibm-plex-sans-condensed/latin-400.css";
import "@fontsource/ibm-plex-sans-condensed/latin-500.css";
import "@/styles/base.css";
import { connectKeys } from "@/app/keys";
import { MapEngine } from "@/map/engine/engine";
import type { MapMode } from "@/map/engine/types";
import { ModeBar } from "@/map/hud/ModeBar";
import { Inputs } from "@/map/inputs";
import { buildScene } from "@/map/scene";
import { TooltipHost } from "@/ui/Tooltip";

connectKeys(() => false);
const engine = new MapEngine(), inputs = new Inputs(() => engine.invalidate());
// Outside the component: strict mode runs effects twice, and the map needs its layers once.
void buildScene(engine, inputs);

function Trial() {
  const host = useRef<HTMLDivElement>(null), [mode, setMode] = useState<MapMode>("terminal");
  useEffect(() => {
    engine.attach(host.current!);
    engine.camera.jump(engine.camera.home());
    return () => engine.detach();
  }, []);
  useEffect(() => engine.setMode(mode), [mode]);
  return (
    <>
      <div ref={host} style={{ position: "fixed", inset: 0 }} />
      <div style={{ position: "fixed", left: 16, top: 16 }}><ModeBar mode={mode} onChange={setMode} /></div>
      <div style={{ position: "fixed", left: 16, top: 56 }}><ModeBar mode={mode} onChange={setMode} compact keys={false} /></div>
      <TooltipHost />
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><Trial /></StrictMode>);
Object.assign(window, { engine, inputs });
