import { describe, expect, it } from "vitest";
import { nearest, onTwoLines, placeLabel, sharedScale, spreadLabels, stackLabels, valueAxis } from "./axis";
import { histogram } from "./stats";

describe("histogram", () => {
  it("counts every value once, on round edges", () => {
    const v = Array.from({ length: 500 }, (_, i) => Math.sin(i) * 37), h = histogram(v);
    expect(h.reduce((a, b) => a + b.count, 0)).toBe(500);
    expect(h[0]!.from).toBeLessThanOrEqual(Math.min(...v));
    expect(h.at(-1)!.to).toBeGreaterThanOrEqual(Math.max(...v));
    expect(Number.isInteger(h[0]!.from)).toBe(true);
  });
  it("copes with one value, equal values and none", () => {
    expect(histogram([5]).reduce((a, b) => a + b.count, 0)).toBe(1);
    expect(histogram([0, 0, 0]).reduce((a, b) => a + b.count, 0)).toBe(3);
    expect(histogram([])).toEqual([]);
  });
  it("puts a value on an edge into the bin above it", () => expect(histogram([0, 10, 20, 30, 40], 4).map((b) => b.count)).toEqual([1, 1, 1, 2]));
});

describe("chart scales", () => {
  it("holds every value on round limits", () => {
    expect(sharedScale([20.9, 31.2, null])).toEqual([20, 32]);
    expect(sharedScale([12, 88], true)).toEqual([0, 100]);
    expect(sharedScale([-136.2, 21])).toEqual([-150, 50]);
    expect(sharedScale([null])).toEqual([0, 1]);
  });
  it("puts every line on a multiple of its step", () => {
    const step = (min: number, max: number, height: number) => (valueAxis({ width: 0, height }, { min, max }) as { interval?: number }).interval;
    expect([step(20, 32, 270), step(20, 32, 100), step(-150, 200, 88), step(0, 100, 130)]).toEqual([2, 2, 50, 50]);
  });
  it("moves a label that would touch its neighbour to the next row", () => {
    expect(stackLabels([{ x: 100, width: 60 }, { x: 150, width: 60 }, { x: 260, width: 60 }])).toEqual([0, 1, 0]);
  });
  it("starts or ends a label at its mark near an edge, and centres it elsewhere", () => {
    const place = (x: number) => placeLabel(x, 80, 40, 800);
    expect([place(57), place(400), place(790)]).toEqual([{ x: 97, align: "left" }, { x: 400, align: "center" }, { x: 750, align: "right" }]);
  });
  it("keeps line labels apart and inside the plot", () => {
    const at = (x: number, y: number) => ({ x, y, width: 60 });
    expect(spreadLabels([at(300, 100), at(300, 104), at(300, 98)], 6, 200)).toEqual([111, 124, 98]);
    expect(spreadLabels([at(300, 199), at(300, 198), at(80, 205)], 6, 200)).toEqual([200, 187, 200]);
    expect(spreadLabels([], 0, 10)).toEqual([]);
  });
  it("breaks a name near its middle, and never inside a word", () => {
    expect(["Central Atlantic", "US", "Midwest", "East Coast (PADD 1)", "Low-sulfur distillate fuel oil"].map(onTwoLines)).toEqual(["Central\nAtlantic", "US", "Midwest", "East Coast\n(PADD 1)", "Low-sulfur\ndistillate fuel oil"]);
  });
  it("finds the closest date", () => expect([-5, 0, 4, 6, 99].map((x) => nearest([0, 5, 10], x))).toEqual([0, 0, 1, 1, 2]));
});
