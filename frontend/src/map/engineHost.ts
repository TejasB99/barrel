import { create } from "zustand";
import { isStill, usePrefs } from "@/app/prefs";
import { useApp } from "@/app/store";
import { HOME_PITCH, type Padding, type View } from "./engine/camera";
import { MapEngine } from "./engine/engine";
import type { XY } from "./engine/geo";
import { writeView } from "./hud/address";
import { Inputs } from "./inputs";
import { buildScene } from "./scene";

/**
 * The one map of the application. It is made when the first screen asks for it and then moves from screen to screen, so
 * the camera, the mode and the loaded world survive every change of screen.
 *
 *  - none: this browser cannot draw the map.
 *  - lost: the graphics chip dropped the map and did not bring it back.
 *  - failed: a file of the map did not load.
 */
export type MapStatus = "loading" | "ready" | "none" | "lost" | "failed";

interface Host {
  status: MapStatus;
  engine: MapEngine | null;
  inputs: Inputs | null;
  /** Every layer is in place, not only the land. */
  complete: boolean;
  error: Error | null;
  /** Frames stay slow at the lowest quality. */
  slow: boolean;
}

const EMPTY: Host = { status: "loading", engine: null, inputs: null, complete: false, error: null, slow: false };
export const useMapHost = create<Host>()(() => EMPTY);

/** A chip that restarts brings the map back within a second or two. After this time it will not. */
const PATIENCE_MS = 5000;

/** Listeners of the present engine, and where its camera was if it had to start again. */
let stop = new AbortController(), kept: View | null = null, isPlaced = false;

function hasWebGl2(): boolean {
  const gl = document.createElement("canvas").getContext("webgl2");
  // Browsers allow a small number of pictures at a time. Give this one back.
  gl?.getExtension("WEBGL_lose_context")?.loseContext();
  return !!gl;
}

/** Make the map, unless it exists. Safe to call from every screen. */
export function openMap(): void {
  if (useMapHost.getState().engine) return;
  let engine: MapEngine;
  try {
    if (!hasWebGl2()) throw new Error("There is no WebGL 2.");
    engine = new MapEngine();
  } catch {
    useMapHost.setState({ ...EMPTY, status: "none" });
    return;
  }
  const inputs = new Inputs(() => engine.invalidate());
  stop = new AbortController();
  watch(engine, stop.signal);
  useMapHost.setState({ ...EMPTY, engine, inputs });
  // The browser tests compare the camera and the shared state before and after a change of mode.
  if (import.meta.env.DEV || navigator.webdriver) Object.assign(window, { barrelMap: { engine, inputs, app: useApp } });
  buildScene(engine, inputs).then(
    () => { if (isCurrent(engine)) useMapHost.setState({ complete: true }); },
    (error: Error) => { if (isCurrent(engine)) useMapHost.setState({ status: "failed", error }); },
  );
}

/** Start again after a failure. The camera stays where it was. */
export function restartMap(): void {
  close();
  openMap();
}

/** Give the map to an element of the page. `first` is the view that a link asks for. Without one the whole country shows. */
export function attachMap(engine: MapEngine, element: HTMLElement, first: View | null): void {
  engine.attach(element);
  if (isPlaced) return;
  isPlaced = true;
  const view = kept ?? first;
  kept = null;
  if (!view) return goHome(engine, 0);
  engine.camera.jump(view);
  engine.invalidate();
}

/** Take the map out of an element, unless another screen already has it. */
export function detachMap(engine: MapEngine, element: HTMLElement): void {
  if (engine.canvas.parentElement === element) engine.detach();
}

// The camera. A change of mode never comes here.

/** Degrees of tilt below which the reader looks straight down: the 2D view. */
const FLAT = 3;
export const isFlat = (engine: MapEngine) => engine.camera.target.pitch < FLAT;

/** The view of the whole country, as text, when the map last went there. It tells whether somebody has moved the map since. */
let home = "";
/** The whole country is on screen, at either tilt, or the map is on its way there. */
export const isHome = (engine: MapEngine) => writeView(engine.camera.target) === home;
/** The tilt with which the present screen opens its map. */
let opening = HOME_PITCH;
/** The map as it opens, so an address need not describe it. */
export const isUntouched = (engine: MapEngine) => isHome(engine) && isFlat(engine) === (opening === 0);
/** Back to the map as it opens, at once. */
export const reopen = (engine: MapEngine) => goHome(engine, 0, opening);

/**
 * Open from straight above, for a screen on which small areas count more than relief. Returns what brings the tilt back
 * for the next screen. A view that the reader chose stays as it is, both ways.
 */
export function openFlat(engine: MapEngine): () => void {
  const wasFlat = isFlat(engine);
  const open = (tilt: number, pitch: number) => { const isFresh = isUntouched(engine); opening = tilt; if (isFresh) goHome(engine, 0, pitch); };
  open(0, 0);
  return () => open(HOME_PITCH, wasFlat ? 0 : HOME_PITCH);
}

/** Show the whole country. It is taller from straight above, so 2D has a view of its own. Without `pitch` the reader's choice of 2D or 3D stays. */
export function goHome(engine: MapEngine, seconds?: number, pitch = isFlat(engine) ? 0 : HOME_PITCH): void {
  const view = engine.camera.home(pitch);
  home = writeView(view);
  if (seconds !== 0) return engine.flyTo(view, seconds);
  engine.camera.jump(view);
  engine.invalidate();
}

/** Change between 2D and 3D. The whole country stays whole. Any other place keeps its middle and its scale. */
export function tiltMap(engine: MapEngine): void {
  const pitch = isFlat(engine) ? HOME_PITCH : 0;
  if (isHome(engine)) goHome(engine, 0.6, pitch);
  else engine.flyTo({ pitch }, 0.6);
}

/** The home view shows at least this much land, in km, however close together the places of a screen are. */
const LEAST = 1100;

/** Say what the home view shows: some places, or the whole country. If the map stands at home, it moves there; any other view stays where it is. */
export function showPlaces(engine: MapEngine, places: readonly XY[] | null, seconds?: number): void {
  const wasHome = isHome(engine), xs = places?.map((p) => p[0]) ?? [], ys = places?.map((p) => p[1]) ?? [];
  const span = (all: number[]) => { const low = Math.min(...all), high = Math.max(...all), more = Math.max(0, LEAST - (high - low)) / 2; return [low - more, high + more] as const; };
  const [x0, x1] = span(xs), [y0, y1] = span(ys);
  engine.camera.subject = places?.length ? [[x0, y0], [x1, y0], [x1, y1], [x0, y1]] : null;
  if (wasHome) goHome(engine, seconds);
}

/**
 * Tell the camera how large the picture is and what covers its edges. If the whole country was on screen, it stays so.
 * Any other view stays exactly where it is. The home view keeps to this `padding` until the next call; `coverFoot` may
 * change the lower edge in between.
 */
export function frameMap(engine: MapEngine, width: number, height: number, padding: Padding, seconds: number): void {
  const wasHome = isHome(engine);
  engine.camera.resize(width, height);
  engine.camera.padding = engine.camera.homePadding = padding;
  if (wasHome) goHome(engine, seconds);
}

/** The height that the legend covers now. Names, facts and places keep clear of it, and the map itself does not move. */
export function coverFoot(engine: MapEngine, height: number): void {
  if (engine.camera.padding.bottom === height) return;
  engine.camera.padding = { ...engine.camera.padding, bottom: height };
  engine.invalidate();
}

/** A view with a place in the middle of the part that nothing covers. */
export function centred(engine: MapEngine, [x, y]: XY, scale: number): Partial<View> {
  const { padding: { left, right, top, bottom }, view: { pitch, bearing } } = engine.camera, turn = (bearing * Math.PI) / 180;
  const dx = (right - left) / 2 / scale, dy = (top - bottom) / 2 / scale / Math.max(Math.cos((pitch * Math.PI) / 180), 0.3);
  return { x: x + dx * Math.cos(turn) + dy * Math.sin(turn), y: y - dx * Math.sin(turn) + dy * Math.cos(turn), scale };
}

/** Pixels between the edge of the open part of the picture and the thing that the reader chose. */
const MARGIN = 70;

/** Move the map by the smallest distance that brings a place out from under the panels. */
export function bringIn(engine: MapEngine, [x, y]: XY): void {
  const { camera } = engine, { left, right, top, bottom } = camera.padding, at = camera.screenOf(x, y, camera.groundZ);
  const inside = (v: number, lo: number, hi: number) => (hi > lo ? Math.max(lo, Math.min(hi, v)) : (lo + hi) / 2);
  const px = inside(at.x, left + MARGIN, camera.width - right - MARGIN), py = inside(at.y, top + MARGIN, camera.height - bottom - MARGIN);
  if (at.depth > 0 && px === at.x && py === at.y) return;
  const from = at.depth > 0 ? camera.groundAt(at.x, at.y) : null, to = camera.groundAt(px, py);
  engine.flyTo(from && to ? { x: camera.view.x + from[0] - to[0], y: camera.view.y + from[1] - to[1] } : centred(engine, [x, y], camera.view.scale), 0.6);
}

const isCurrent = (engine: MapEngine) => useMapHost.getState().engine === engine;

function watch(engine: MapEngine, signal: AbortSignal) {
  let timer = 0;
  const listen = (type: string, run: () => void) => engine.canvas.addEventListener(type, run, { signal });
  listen("webglcontextlost", () => { timer = window.setTimeout(() => useMapHost.setState({ status: "lost" }), PATIENCE_MS); });
  // Pictures that the layers drew for themselves are gone too, so a fresh start is the only safe one.
  listen("webglcontextrestored", restartMap);
  engine.on("ready", () => useMapHost.setState({ status: "ready" }));
  let isTold = false;
  engine.on("slow", () => { if (!isTold) useMapHost.setState({ slow: true }); isTold = true; });

  const calm = () => { engine.reducedMotion = isStill(); engine.invalidate(); };
  calm();
  matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", calm, { signal });
  const leave = usePrefs.subscribe(calm);
  signal.addEventListener("abort", () => { clearTimeout(timer); leave(); });
}

function close() {
  const { engine } = useMapHost.getState();
  if (!engine) return;
  stop.abort();
  if (isPlaced) kept = { ...engine.camera.view };
  isPlaced = false;
  engine.dispose();
  engine.renderer.forceContextLoss();
  useMapHost.setState(EMPTY);
}

// During development a changed file replaces this module. Without this, every save would leave a map behind.
import.meta.hot?.dispose(close);
