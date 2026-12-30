import { shortRoute } from "./facts";

/** Where the words of the supply curve stand. All of it is in pixels of the chart. */
export interface Box { x0: number; x1: number; y0: number; y1: number }
/** One letter of 12 px condensed type is no wider than this on average. */
const LETTER = 5.7;
export const widthOf = (text: string) => text.length * LETTER;

const WAYS: Record<string, string> = { pipeline: "pipeline", marine: "ship", rail: "rail", truck: "truck" };
/** The longest name of a step that has room: the whole trip, the town and its transport, or the town alone. Two trips from one town should not read the same where that can be helped. */
export function nameFor({ source, route, mode }: { source: string; route: string; mode: string }, to: string, room: number): string {
  const town = source.split(",")[0]!, way = WAYS[mode] ?? mode;
  return [`${source}, ${shortRoute(route, to)}`, `${source}, ${way}`, `${town}, ${way}`, town].find((text) => widthOf(text) < room) ?? "";
}

const meets = (a: Box, b: Box) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

/** Where words stand on a level line without touching anything: at its right end above or below it, or else at its left end. With no such place they keep clear of other words at least. */
export function spotOn(line: { x0: number; x1: number; y: number }, width: number, words: readonly Box[], lines: readonly Box[], area: { y0: number; y1: number }): { x: number; y: number; anchor: "start" | "end" } | null {
  const all = (["end", "start"] as const).flatMap((anchor) => [line.y - 5, line.y + 13].map((y) => {
    const x = anchor === "end" ? line.x1 : line.x0 + 4, x0 = anchor === "end" ? x - width : x;
    return { x, y, anchor, box: { x0, x1: x0 + width, y0: y - 11, y1: y + 3 } };
  })).filter(({ box }) => box.y0 >= area.y0 && box.y1 <= area.y1 && !words.some((w) => meets(w, box)));
  const best = all.find(({ box }) => !lines.some((l) => meets(l, box))) ?? all[0];
  return best ? { x: best.x, y: best.y, anchor: best.anchor } : null;
}
