import { describe, expect, it } from "vitest";
import { MapCamera } from "../engine/camera";
import type { Frame } from "../engine/types";
import { NEAR_SLIDES, SLIDES, place, type Candidate } from "../engine/labels";
import type { RegionMeasure } from "../inputs";
import type { Plate } from "../terrain";
import type { Atlas } from "./atlas";
import { MeasureLayer, captions, roomAt, type Room } from "./measure";

const reading = (value: number) => ({ value, color: "#24505a", text: `${value} MMbbl` });
const measure = (codes: string[]): RegionMeasure => ({ title: "Stocks", unit: "MMbbl", regions: Object.fromEntries(codes.map((code, i) => [code, reading(i + 1)])) });
const FINE = ["P1A", "P1B", "P1C", "P2", "P3", "P4", "P5"], ROOMS: Room[] = ["tight", "far", "near"], codeOf = ({ id }: { id: string }) => id.split(" ")[0];

describe("plates of Fundamentals", () => {
  it("lose the colours of a measure that is switched off, and get them back with it", () => {
    let plates: ReadonlyMap<string, Plate> = new Map();
    const tiles = { setPlates: (now: typeof plates) => { plates = now; }, heightAt: () => 0 }, engine = { get: () => tiles, invalidate() {} };
    const layer = new MeasureLayer({ states: [], shores: { under() {} }, engine } as unknown as Atlas);
    const draw = (shown: number) => {
      const frame = { mix: { hex: 0, terminal: 0, fundamentals: 1, flows: 0 }, shown: () => shown, scale: 0.3, dt: 0, animate: false, moving: true } as unknown as Frame;
      // The rule of the engine: a layer that is switched off is updated only if it asks for it.
      if (shown > 0 || layer.isNeeded(frame)) layer.update(frame);
      return plates.get("P2")!;
    };
    layer.set(null);
    const plain = draw(1);
    layer.set(measure(FINE));
    const coloured = draw(1);
    expect(coloured.color).not.toBe(plain.color);
    expect(draw(0)).toEqual(plain);
    expect(draw(1)).toEqual(coloured);
  });
});

describe("captions of the measure", () => {
  it("writes every region once, in a small frame, from far and from near", () => {
    for (const room of ROOMS) expect(captions(measure(FINE), room).map(codeOf).sort()).toEqual(FINE);
  });

  it("joins the figures of small regions to them from far, and sets them inside from near", () => {
    const joined = (room: Room) => captions(measure(FINE), room).filter(({ leader }) => leader).map(codeOf);
    expect(ROOMS.map(joined)).toEqual([["P1A", "P1B"], ["P1A", "P1B"], []]);
  });

  it("keeps to one form while the scale wavers around a limit", () => {
    for (const now of ["far", "near"] as const) expect([0.49, 0.51].map((scale) => roomAt(scale, now))).toEqual([now, now]);
    for (const now of ["tight", "far"] as const) expect([0.167, 0.173].map((scale) => roomAt(scale, now))).toEqual([now, now]);
    expect([0.13, 0.25, 0.9].map((scale) => roomAt(scale, "far"))).toEqual(ROOMS);
  });

  it("finds room for the figures of all regions on the first view, in every usual window, with and without panels", () => {
    // The map gets the window less the navigation, and less the panel at the right when that is open.
    const windows = [[1280, 720], [1366, 768], [1440, 900], [1536, 864], [1920, 1080]] as const, frames = windows.flatMap(([w, h]) => [0, 340].map((panel) => [w - 184 - panel, h - 142] as const));
    for (const [width, height] of frames) for (const left of [8, 272]) for (const pitch of [undefined, 0]) {
      const camera = new MapCamera();
      camera.resize(width, height);
      camera.padding = { left, right: 52, top: 42, bottom: width < 1080 ? 74 : 52 };
      camera.jump(camera.home(pitch));
      const room = roomAt(camera.view.scale, "far"), [w, h] = room === "tight" ? [119, 53] : [164, 67]; // The widest, measured in the browser.
      const chips = captions(measure(FINE), room).map(({ id, priority, x, y, leader }) => {
        const at = camera.screenOf(x, y, 0), end = leader && camera.screenOf(...leader, 0);
        return { id, priority, strong: true, tip: end && ([end.x, end.y] as const), near: NEAR_SLIDES, spots: SLIDES.map(([i, j]) => ({ x0: at.x + (i - 0.5) * w, y0: at.y + (j - 0.5) * h, x1: at.x + (i + 0.5) * w, y1: at.y + (j + 0.5) * h })) };
      });
      const written = place(chips, new Map(), { x0: left + 8, y0: 50, x1: width - 60, y1: height - camera.padding.bottom - 8 });
      expect([...written.keys()].map((id) => codeOf({ id })).sort(), `${width}x${height}, panel ${left > 8}, pitch ${pitch ?? "home"}`).toEqual(FINE);
    }
  });

  it("stay at their region, and cover a small plant rather than going to the next region", () => {
    const at = (x: number, y: number, w = 140, h = 58) => ({ x0: x - w / 2, y0: y - h / 2, x1: x + w / 2, y1: y + h / 2 }), area = { x0: 0, y0: 0, x1: 1200, y1: 700 };
    const chip: Candidate = { id: "P4", priority: 900, strong: true, near: NEAR_SLIDES, spots: SLIDES.map(([i, j]) => at(500 + i * 140, 300 + j * 58)) };
    const plant = (id: string, x: number, y: number, r = 5): Candidate => ({ id, priority: 620, covers: at(x, y, 2 * r, 2 * r), spots: [] });
    const spotOf = (...others: Candidate[]) => SLIDES[place([chip, ...others], new Map(), area).get("P4")!]!;
    expect(spotOf(plant("beside", 700, 300))).toEqual([0, 0]);
    // A plant at the edge is worth a small step. Plants all over the region are not worth leaving it.
    expect(spotOf(plant("edge", 500, 328, 9))).toEqual([0, -0.25]);
    const all = [-1, 0, 1].flatMap((i) => [-1, 0, 1].map((j) => plant(`${i} ${j}`, 500 + i * 45, 300 + j * 35)));
    expect(Math.abs(spotOf(...all)[0])).toBeLessThanOrEqual(0.25);
    // Only another figure can push it farther.
    const other: Candidate = { id: "P2", priority: 990, strong: true, spots: [at(560, 300, 140, 200)] };
    expect(spotOf(other)[0]).toBeLessThan(-0.25);
  });

  it("says no data, and never gives such a region a colour or a figure", () => {
    const blank = captions(measure(["P1A", "P1B", "P2", "P3", "P5"]), "far").filter(({ kind }) => kind === "note");
    expect(blank.map(codeOf)).toEqual(["P1C", "P4"]);
    for (const { text, mark, detail } of blank) { expect(text).toMatch(/no data$/); expect(mark).toBeUndefined(); expect(detail).toBeUndefined(); }
  });

  it("says so once when the whole East Coast has no figure", () => {
    expect(captions(measure(["P2", "P3", "P4", "P5"]), "far").filter(({ kind }) => kind === "note").map(codeOf)).toEqual(["P1"]);
  });
});
