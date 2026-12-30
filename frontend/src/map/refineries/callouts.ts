import { FROM } from "../engine/detail";
import { PRIORITY } from "../engine/labels";
import { shared } from "../engine/shading";
import type { Frame, Ground, Label } from "../engine/types";
import type { Thing } from "./stands";
import { capacityOf, UNITS, unitAmount } from "./words";

/** Height of one name with its capacity, and room between two of them, in pixels. */
const HIGH = 26, STEP = 31;
/** Rows of names above a plant that nobody selected. The smaller units wait until the reader comes closer. */
const ROWS = 4;
/** A plant narrower than this many pixels has its units named only while it is selected. The names would else tower over it and its neighbours. */
export const NAMED_FROM = 100;
/** Guess of the width of a letter in the two rows. It only has to keep names apart. */
const LETTER = 6.1, DIGIT = 6;

interface Flag { id: string; name: string; value: string; capacity: number; x: number; y: number; z: number; sx: number; sy: number; wide: number; side: 1 | -1; row: number }

/**
 * Names of the units inside one plant. They stand above it like flags, each on a hairline from the top of its block:
 * those on the left point left, those on the right point right, and they rise towards the middle, so no line crosses a name.
 */
export function callouts(frame: Frame, thing: Thing, isSelected: boolean, topOf: (unit: string) => { x: number; y: number; z: number } | null, base: Ground, heightAt: (x: number, y: number) => number): Label[] {
  const { camera, detail } = frame, relief = shared.uRelief.value, foot = (base.z0 + (base.z1 - base.z0) * detail) * relief, plant = thing.members[0]!;
  const flags = UNITS.flatMap((unit): Flag[] => {
    const capacity = capacityOf(plant, unit.id), top = capacity === null ? null : topOf(unit.id);
    if (!top || capacity === null) return [];
    const z = foot + top.z, at = camera.screenOf(top.x, top.y, z), value = unitAmount(plant, unit);
    return [{ id: unit.id, name: unit.name, value, capacity, x: top.x, y: top.y, z, sx: at.x, sy: at.y, wide: Math.max(unit.name.length * LETTER, value.length * DIGIT), side: 1, row: 0 }];
  });
  if (!flags.length) return [];
  const xs = flags.map((f) => f.sx), middle = (Math.min(...xs) + Math.max(...xs)) / 2;
  for (const flag of flags) flag.side = flag.sx < middle ? -1 : 1;
  let shown = flags;
  while (stack(shown) > ROWS && !isSelected) {
    const least = shown.reduce((a, b) => (b.capacity < a.capacity ? b : a));
    shown = shown.filter((f) => f !== least);
  }
  const roof = Math.min(...shown.map((f) => f.sy)) - 16;
  return shown.map((flag) => ({
    id: `unit ${flag.id}`, kind: "part", text: flag.name, detail: flag.value, x: flag.x, y: flag.y, z: (flag.z - heightAt(flag.x, flag.y)) / Math.max(relief, 1e-3),
    // They stand over neighbours and have one place only, so they rank above the names of plants, also above one with an outage.
    align: flag.side > 0 ? "left" : "right", lift: Math.round(flag.sy - roof + flag.row * STEP + HIGH / 2), priority: isSelected ? PRIORITY.selected - 1 : PRIORITY.value + 90, from: FROM.unitNames,
  }));
}

/** Give every name a row of its own where it would touch another. Returns the number of rows. */
function stack(flags: readonly Flag[]): number {
  let rows = 0;
  for (const side of [-1, 1] as const) {
    const set: { x0: number; x1: number; row: number }[] = [];
    for (const flag of flags.filter((f) => f.side === side).sort((a, b) => side * (b.sx - a.sx))) {
      const x0 = side > 0 ? flag.sx - 4 : flag.sx - 14 - flag.wide, x1 = side > 0 ? flag.sx + 14 + flag.wide : flag.sx + 4;
      flag.row = Math.max(-1, ...set.filter((t) => t.x0 < x1 && t.x1 > x0).map((t) => t.row)) + 1;
      set.push({ x0, x1, row: flag.row });
      rows = Math.max(rows, flag.row + 1);
    }
  }
  return rows;
}
