import type { MapEngine } from "../engine/engine";
import type { Box, LabelCanvas } from "../engine/labels";

type Board = Pick<MapEngine, "labels">;
/** Where a text of a layer stands now, in pixels. The label board may move it aside, so only the board knows. Null while it is not written. */
export const boxOf = ({ labels }: Board, layer: string, id: string): Box | null => (labels as LabelCanvas | null)?.boxOf(layer, id) ?? null;

/**
 * Ranks of a text among the things under the pointer, where the lowest wins. A figure goes before the lines that run below
 * it and after a site beside it. A plate hides what is below it, so it also hides that from the pointer.
 */
export const ON_TEXT = 2, ON_PLATE = -1e4;

/** True when a pixel lies on a text of a layer. */
export function isOnText(engine: Board, layer: string, id: string, px: number, py: number): boolean {
  const box = boxOf(engine, layer, id);
  return !!box && px > box.x0 - 3 && px < box.x1 + 3 && py > box.y0 - 2 && py < box.y1 + 2;
}
