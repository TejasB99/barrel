import { vi } from "vitest";
import type { MapEngine } from "../engine/engine";
import { LabelCanvas } from "../engine/labels";
import type { Frame, Layer } from "../engine/types";

/**
 * For tests only: the real label board, on a sheet of paper that only knows how wide text is. So a test sees which texts
 * the reader gets, and where. Call `vi.unstubAllGlobals()` afterwards.
 */
export async function boardFor(engine: object): Promise<LabelCanvas> {
  const face = { font: "", letterSpacing: "0px" } as Record<string, unknown>, letter = () => Number(/([\d.]+)px/.exec(String(face.font))?.[1] ?? 12) * (String(face.font).includes("Mono") ? 0.6 : 0.485);
  const ink = new Proxy(face, {
    get: (all, key) => (key === "measureText" ? (text: string) => ({ width: text.length * letter() }) : key in all ? all[key as string] : () => undefined),
    set: (all, key, value) => { all[key as string] = value; return true; },
  });
  vi.stubGlobal("document", { createElement: () => ({ getContext: () => ink, setAttribute() {}, style: {} }), fonts: { load: async () => [] } });
  const board = Object.assign(engine, { labels: new LabelCanvas(engine as MapEngine) }).labels;
  await new Promise((done) => setTimeout(done, 5)); // The board waits for its fonts.
  return board;
}

/** Ids of the texts of one layer that the board writes in this picture. */
export function idsOn(board: LabelCanvas, frame: Frame, layers: readonly Layer[], of = layers[0]!): string[] {
  board.resize(frame.camera.width, frame.camera.height, 1);
  board.draw(frame, layers);
  return board.written().filter(({ layer }) => layer === of.id).map(({ id }) => id).sort();
}

/** What panels cover: a whole screen with the legend and the time line, the replay with its own, an overview, and a small frame. */
const WHOLE = { left: 8, right: 52, top: 42, bottom: 95 }, REPLAY = { ...WHOLE, bottom: 82 }, OVERVIEW = { ...WHOLE, bottom: 28 }, TINY = { left: 8, right: 8, top: 42, bottom: 8 };
/** Sizes of the map in pixels, from a large screen to the smallest frame. The menu stands beside it, so it is smaller than the screen. */
export const WINDOWS = [
  [1736, 1012, WHOLE], [1352, 796, WHOLE], [1182, 700, WHOLE], [1096, 652, WHOLE], [1040, 870, REPLAY], [811, 655, REPLAY], [709, 560, REPLAY], [1040, 500, OVERVIEW], [811, 410, OVERVIEW], [755, 430, OVERVIEW], [709, 350, TINY],
  [1256, 534, OVERVIEW], [1096, 327, TINY], [840, 307, TINY], // The overview on screens of 1440, 1280 and 1024 pixels.
] as const;
