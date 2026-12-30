import { describe, expect, it } from "vitest";
import { APART, CLOSE } from "../engine/labels";
import { seatsFor, type Room, type Side, type Text } from "./seats";

/** A tank of 30 by 40 pixels around a point, and a text of 90 by 40 pixels beside it. */
const tank = (x: number, y: number): Room => ({ x0: x - 15, y0: y - 20, x1: x + 15, y1: y + 20 });
const text = (x: number, y: number, usual: Side): Text => ({ usual, boxAt: (side, up) => { const x0 = side === "right" ? x + 25 : x - 115; return { x0, y0: y - 20 - up, x1: x0 + 90, y1: y + 20 - up }; } });
const MAP: Room = { x0: 0, y0: 0, x1: 600, y1: 400 };
const seat = (...places: [x: number, y: number, usual: Side][]) => (kept: Room[] = []) => seatsFor(places.map((p) => text(...p)), places.map(([x, y]) => tank(x, y)), MAP, kept).map(({ side, up, isFree }) => (isFree ? `${side} ${up}` : "none"));

describe("places for the texts beside the tanks", () => {
  it("are the usual ones where nothing is in the way", () => {
    expect(seat([200, 200, "left"], [400, 200, "right"])()).toEqual(["left 0", "right 0"]);
  });

  it("move no farther than they must, and to the other side only when a few pixels do not help", () => {
    // Another text reaches 5 pixels into this one from below, and then all of it is taken.
    expect(seat([200, 200, "left"])([{ x0: 90, y0: 215, x1: 170, y1: 260 }])).toEqual(["left 12"]);
    expect(seat([200, 200, "left"])([{ x0: 90, y0: 150, x1: 170, y1: 250 }])).toEqual(["right 0"]);
  });

  it("keep the space that the label board asks for, and the closer one only where a text would else have no place", () => {
    const gap = (y: number) => { const [a, b] = seatsFor([text(200, 200, "left"), text(200, y, "left")], [tank(200, 200), tank(200, y)], MAP); return y - 40 - 200 + a!.up - b!.up; };
    expect(gap(243)).toBeGreaterThan(APART.y); // Only 3 pixels lie between the usual places.
    // Three texts in a narrow slot: with the wide space only two of them would fit.
    const slot = { ...MAP, y0: 100, y1: 100 + 3 * 40 + 2 * CLOSE.y + 6 }, places = [120, 165, 210].map((y) => text(80, y, "right")), rooms = [120, 165, 210].map((y) => ({ ...tank(80, y), y0: y - 2, y1: y + 2 }));
    expect(seatsFor(places, rooms, slot).map(({ isFree }) => isFree)).toEqual([true, true, true]);
  });

  it("stay on the map", () => {
    expect(seat([80, 200, "left"], [400, 24, "left"])()).toEqual(["right 0", "left 0"]);
    expect(seat([400, 15, "left"])()).toEqual(["left -6"]);
  });

  it("go to the text with the fewest choices first, so that none loses its only one", () => {
    // The first tank could write on both sides. The second one stands at the right edge, and only the place between them is left.
    expect(seat([360, 200, "right"], [560, 200, "left"])()).toEqual(["left 0", "left 0"]);
  });

  it("leave out a text without any place, and never one that has found its own", () => {
    // Between the two tanks there is a gap for one text only, and neither of them can write on its other side.
    const wall = { x0: 300, y0: 100, x1: 400, y1: 300 }, roof = { x0: 440, y0: 100, x1: 560, y1: 170 }, floor = { x0: 440, y0: 230, x1: 560, y1: 300 };
    expect(seat([425, 200, "left"], [580, 200, "left"], [100, 200, "right"])([wall, roof, floor])).toEqual(["none", "left 0", "right 0"]);
  });
});
