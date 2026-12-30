import { describe, expect, it } from "vitest";
import { innerSize, steady } from "./useSize";

/** An element as the browser reports it: whole pixels, rounded to the nearest, and the exact size beside them. */
const box = (width: number, height: number, bar = 0) =>
  ({ clientWidth: Math.round(width) - bar, clientHeight: Math.round(height), offsetWidth: Math.round(width), offsetHeight: Math.round(height), getBoundingClientRect: () => ({ width, height }) }) as unknown as HTMLElement;

describe("the room inside an element", () => {
  it("is never more than there is, so what fills it needs no scroll bar", () => {
    expect(innerSize(box(1508.76, 460.6))).toEqual({ width: 1508, height: 460 });
    expect(innerSize(box(1102.36, 300.2))).toEqual({ width: 1102, height: 300 });
    expect(innerSize(box(800, 600))).toEqual({ width: 800, height: 600 });
  });

  it("leaves out the scroll bar, and is nothing before the element has a size", () => {
    expect(innerSize(box(1508.76, 460, 10)).width).toBe(1498);
    expect(innerSize(box(0, 0))).toEqual({ width: 0, height: 0 });
  });
});

describe("a scroll bar that comes and goes", () => {
  it("comes to rest at the narrower width", () => {
    const accepts = steady(), outside = "1102 336";
    expect([[1102, 0], [1092, 16], [1102, 32], [1102, 48]].map(([w, at]) => accepts(w!, outside, at!))).toEqual([true, true, false, false]);
  });

  it("may go for good: at the start, after a while, or with a change of the element itself", () => {
    const start = steady(), later = steady(), resized = steady();
    expect([[1092, 0], [1102, 16]].map(([w, at]) => start(w!, "1102 336", at!))).toEqual([true, true]);
    expect([[1102, 0], [1092, 16], [1102, 5000]].map(([w, at]) => later(w!, "1102 336", at!))).toEqual([true, true, true]);
    expect([resized(1102, "1102 336", 0), resized(1092, "1102 600", 16), resized(1102, "1102 336", 32)]).toEqual([true, true, true]);
  });
});
