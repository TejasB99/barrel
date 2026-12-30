/**
 * How the map lives in the address bar. A copied link opens the same picture:
 *
 *   map     the mode, for example `terminal`
 *   v       the view: x and y in km, pixels per km, bearing, tilt, for example `355.2_1124.1_1.25_0_40`
 *   layers  what the reader switched: `storms_-rail` turns storms on and rail terminals off
 *
 * The address holds rounded figures. They set the camera when a link opens, and never while somebody uses the map.
 */
import { MAX_PITCH, SCALE_RANGE, type View } from "../engine/camera";
import { EXTENT } from "../engine/geo";
import { LAYERS, type LayerId, type LayerInfo } from "../engine/layers";
import { MAP_MODES, type MapMode } from "../engine/types";

/** A bearing from -180 to 180 degrees. */
export const level = (bearing: number) => ((((bearing % 360) + 540) % 360) - 180);

export function writeView({ x, y, scale, bearing, pitch }: View): string {
  // The outer Number removes trailing zeros, and the sum turns a negative zero into a plain one.
  return [x.toFixed(1), y.toFixed(1), scale.toPrecision(4), level(bearing).toFixed(1), pitch.toFixed(1)].map((v) => String(Number(v) + 0)).join("_");
}

/** Smaller than any frame allows. The camera itself knows what fits in the frame of the reader. */
const TINY = 0.04;

/** Null when the text is not a view on this map, for example in a link that somebody shortened. */
export function readView(text: string): View | null {
  const parts = text.split("_").map((v) => (v.trim() === "" ? NaN : Number(v)));
  if (parts.length !== 5 || !parts.every(Number.isFinite)) return null;
  const [x, y, scale, bearing, pitch] = parts as [number, number, number, number, number];
  const isOnMap = x >= EXTENT.x0 && x <= EXTENT.x1 && y >= EXTENT.y0 && y <= EXTENT.y1;
  return isOnMap && scale >= TINY && scale <= SCALE_RANGE[1] && pitch >= 0 && pitch <= MAX_PITCH ? { x, y, scale, bearing: level(bearing), pitch } : null;
}

export const readMode = (text: string | undefined): MapMode | null => MAP_MODES.find((m) => m === text) ?? null;

/** Layers that the reader switched, on or off. The others follow `layers.ts`. */
export type Switches = Partial<Record<LayerId, boolean>>;

const infoOf = (id: string): LayerInfo | undefined => (LAYERS as Record<string, LayerInfo>)[id];

/** `own` holds the layers that a screen opens with, where they differ from `layers.ts`. The address names only what the reader changed. */
export function writeLayers(switches: Switches, own: Switches = {}): string {
  return (Object.keys(LAYERS) as LayerId[]).filter((id) => switches[id] !== undefined && switches[id] !== (own[id] ?? infoOf(id)!.on)).map((id) => (switches[id] ? id : `-${id}`)).join("_");
}

export function readLayers(text: string, own: Switches = {}): Switches {
  const out: Switches = { ...own };
  for (const part of text.split("_")) {
    const on = !part.startsWith("-"), id = on ? part : part.slice(1), info = infoOf(id);
    if (info && !info.fixed && (own[id as LayerId] ?? info.on) !== on) out[id as LayerId] = on;
  }
  return out;
}

export const isOn = (switches: Switches, id: LayerId) => switches[id] ?? infoOf(id)!.on;
