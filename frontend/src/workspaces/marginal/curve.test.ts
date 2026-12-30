import { describe, expect, it } from "vitest";
import { nameFor, spotOn } from "./curve";

describe("the words on the supply curve", () => {
  const pipe = { source: "Houston, TX", route: "Colonial Pipeline to Linden, NJ", mode: "pipeline" }, ship = { source: "Rotterdam, Netherlands", route: "Tanker to New York Harbor", mode: "marine" };

  it("gives a narrow step the longest name that fits, so that the cheapest one is never nameless", () => {
    expect([400, 130, 100, 60, 20].map((room) => nameFor(pipe, "New York Harbor", room))).toEqual(["Houston, TX, Colonial Pipeline to Linden, NJ", "Houston, TX, pipeline", "Houston, pipeline", "Houston", ""]);
    expect([200, 104, 60].map((room) => nameFor(ship, "New York Harbor", room))).toEqual(["Rotterdam, Netherlands, Tanker", "Rotterdam, ship", "Rotterdam"]);
  });

  const line = { x0: 50, x1: 450, y: 100 }, area = { y0: 10, y1: 200 };
  it("puts the name of the price where no other words stand", () => {
    expect(spotOn(line, 150, [], [], area)).toEqual({ x: 450, y: 95, anchor: "end" });
    const cost = { x0: 400, x1: 450, y0: 84, y1: 98 };
    expect(spotOn(line, 150, [cost], [], area)).toEqual({ x: 450, y: 113, anchor: "end" });
    expect(spotOn(line, 150, [cost, { ...cost, y0: 102, y1: 116 }], [], area)).toEqual({ x: 54, y: 95, anchor: "start" });
  });

  it("keeps clear of the curve where it can, and stays inside the chart", () => {
    const step = { x0: 50, x1: 450, y0: 90, y1: 92 };
    expect(spotOn(line, 150, [], [step], area)).toEqual({ x: 450, y: 113, anchor: "end" });
    expect(spotOn(line, 150, [], [step, { ...step, y0: 108, y1: 110 }], area)).toEqual({ x: 450, y: 95, anchor: "end" });
    expect(spotOn({ ...line, y: 14 }, 150, [], [], area)).toEqual({ x: 450, y: 27, anchor: "end" });
    expect(spotOn(line, 150, [{ x0: 0, x1: 500, y0: 0, y1: 200 }], [], area)).toBeNull();
  });
});
