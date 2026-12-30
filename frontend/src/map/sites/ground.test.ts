import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { refineryKm, unitKm } from "../engine/detail";
import type { XY } from "../engine/geo";
import type { Frame } from "../engine/types";
import { watchGround, type Covered } from "./ground";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

function stage() {
  const farms = { id: "terminals", moves: 1, clears: (scale: number) => (scale > 0.8 ? [{ at: [10, 20] as XY, size: 0.5 }] : []) }, told: Covered[][] = [], off = new Set<string>();
  const watch = watchGround({ get: ((id: string) => (id === "terminals" ? farms : undefined)) as never, invalidate: () => {} }, (ground) => told.push(ground));
  const look = (scale: number, moving = false, hex = 1) => { vi.advanceTimersByTime(300); watch({ scale, moving, mix: { hex }, shown: (id: string) => (off.has(id) ? 0 : 1) } as unknown as Frame); return told.length; };
  return { farms, told, off, look };
}

describe("the ground under sites", () => {
  it("reaches the terrain in the size of a refinery at that scale", () => {
    const { told, look } = stage();
    look(1);
    expect(told).toHaveLength(1);
    expect(told[0]![0]!.at).toEqual([10, 20]);
    expect(told[0]![0]!.size * refineryKm(1)).toBeCloseTo(0.5 * unitKm(1), 9);
  });

  it("is worked out again only when sites moved, were switched off, or changed their size on the ground", () => {
    const { farms, told, off, look } = stage();
    expect([look(2), look(2), look(2.05), look(2.4, true)]).toEqual([1, 1, 1, 1]);
    expect(look(2.4)).toBe(2);
    farms.moves++;
    expect(look(2.4)).toBe(3);
    off.add("terminals");
    expect(look(2.4)).toBe(4);
    expect(told.at(-1)).toEqual([]);
  });

  it("does no work on the flat maps", () => {
    const { look } = stage();
    expect(look(2, false, 0)).toBe(0);
  });
});
