import { useCallback, useEffect, useMemo, useRef } from "react";
import { useParam } from "@/app/params";
import { isStill } from "@/app/prefs";
import type { MapEngine } from "../engine/engine";
import { LAYERS, type LayerId, type LayerInfo } from "../engine/layers";
import type { MapMode } from "../engine/types";
import { isUntouched, reopen } from "../engineHost";
import { readLayers, readMode, readView, writeLayers, writeView, type Switches } from "./address";
import { useMapMemory } from "./memory";

/** The map rests this long before its view goes to the address bar. */
const REST_MS = 500;
const LAYER_IDS = (Object.entries(LAYERS) as [LayerId, LayerInfo][]).filter(([, l]) => !l.fixed).map(([id]) => id);

/**
 * Mode, view and layers in the address bar, both ways. `own` is the mode of a screen that always opens in the same one;
 * null means that the map opens in the mode used last, and that the address names it. `layers` are those that the screen
 * opens with, where they differ from the usual ones. Give a constant. With `isFixed` the screen has its one mode, whatever
 * the address says.
 */
export function useAddress(engine: MapEngine | null, own: MapMode | null, layers?: Switches, isFixed = false) {
  const [modeText, setModeText] = useParam("map", ""), [viewText, setViewText] = useParam("v", ""), [layerText, setLayerText] = useParam("layers", "");
  const remembered = useMapMemory((m) => m.mode), mode = (isFixed ? null : readMode(modeText)) ?? own ?? remembered;

  const setMode = useCallback((next: MapMode) => {
    setModeText(next === own ? "" : next);
    if (!own) useMapMemory.setState({ mode: next });
  }, [own, setModeText]);
  // Another computer remembers another mode, so a link has to name it. A mode that came with a link counts as used.
  useEffect(() => { if (!own && (modeText !== mode || remembered !== mode)) setMode(mode); }, [own, modeText, mode, remembered, setMode]);

  const drawn = useRef<MapEngine | null>(null);
  useEffect(() => {
    if (!engine) return;
    engine.setMode(mode, drawn.current !== engine || isStill());
    drawn.current = engine;
  }, [engine, mode]);

  // The address holds rounded figures. It must never move a map that somebody is using, so only a text that is not our own counts.
  const written = useRef("");
  useEffect(() => {
    if (!engine) return;
    let timer = 0;
    const write = () => setViewText((written.current = isUntouched(engine) ? "" : writeView(engine.camera.view)));
    const later = () => { clearTimeout(timer); timer = window.setTimeout(write, REST_MS); }, stop = engine.on("view", later);
    later();
    return () => { clearTimeout(timer); stop(); };
  }, [engine, setViewText]);
  useEffect(() => {
    if (!engine || viewText === written.current) return;
    written.current = viewText;
    const view = readView(viewText);
    if (!view) return reopen(engine);
    if (viewText === writeView(engine.camera.view)) return;
    engine.camera.jump(view);
    engine.invalidate();
  }, [engine, viewText]);

  const switches = useMemo(() => readLayers(layerText, layers), [layerText, layers]);
  useEffect(() => { if (engine) for (const id of LAYER_IDS) engine.toggle(id, switches[id] ?? null); }, [engine, switches]);
  const setSwitches = useCallback((next: Switches) => setLayerText(writeLayers(next, layers)), [setLayerText, layers]);

  return { mode, setMode, first: readView(viewText), switches, isChanged: layerText !== "", setSwitches };
}
