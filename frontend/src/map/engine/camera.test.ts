import { describe, expect, it } from "vitest";
import { MapCamera, heightAround } from "./camera";
import { HOME } from "./geo";

const camera = (view = {}) => {
  const c = new MapCamera();
  c.resize(1200, 800);
  c.jump({ x: 100, y: 1500, scale: 1, bearing: 20, pitch: 40, ...view });
  return c;
};
const settle = (c: MapCamera) => { let i = 0; while (c.step(1 / 60, i * 16.7) && i < 600) i++; return i; };

describe("camera", () => {
  it("puts the centre of the view in the middle of the canvas", () => {
    const p = camera().screenOf(100, 1500, 0);
    expect(p.x).toBeCloseTo(600, 6);
    expect(p.y).toBeCloseTo(400, 6);
  });

  it("finds the ground point it just projected", () => {
    const c = camera(), p = c.screenOf(320, 1390, 0), g = c.groundAt(p.x, p.y, 0)!;
    expect(g[0]).toBeCloseTo(320, 6);
    expect(g[1]).toBeCloseTo(1390, 6);
  });

  it("counts as moving while the reader drags it, and rests one picture later", () => {
    const c = camera();
    expect(c.step(1 / 60, 0)).toBe(false);
    c.panBy([600, 400], [590, 396]);
    expect([c.step(1 / 60, 17), c.step(1 / 60, 33)]).toEqual([true, false]);
  });

  it("looks at the mean height around the centre, so a step between two hexagons does not shake the picture", () => {
    const plain = () => ({ z0: 2, z1: 4 }), step = (x: number) => ({ z0: x < 0 ? 0 : 10, z1: 0 });
    expect(heightAround(plain, { x: 0, y: 0, scale: 1 }, 0)).toBeCloseTo(2, 9);
    expect(heightAround(plain, { x: 0, y: 0, scale: 1 }, 0.5)).toBeCloseTo(3, 9);
    // Ten pixels of movement at a time, over a cliff of ten km.
    const path = Array.from({ length: 41 }, (_, i) => heightAround(step, { x: (i * 10 - 200) / 2, y: 0, scale: 2 }, 0));
    expect([path[0], path.at(-1)]).toEqual([0, 10]);
    path.slice(1).forEach((z, i) => expect(z - path[i]!).toBeLessThan(2.7));
  });

  it("draws one km as `scale` pixels at the centre", () => {
    const c = camera({ bearing: 0, pitch: 0, scale: 2.5 });
    expect(c.screenOf(101, 1500, 0).x - c.screenOf(100, 1500, 0).x).toBeCloseTo(2.5, 3);
  });

  it("agrees with the camera three.js draws with", () => {
    const c = camera(), e = c.three.projectionMatrix.clone().multiply(c.three.matrixWorldInverse).elements;
    const [x, y, z] = [420, 1720, 14], w = e[3]! * x + e[7]! * y + e[11]! * z + e[15]!;
    const p = c.screenOf(x, y, z);
    expect((((e[0]! * x + e[4]! * y + e[8]! * z + e[12]!) / w + 1) / 2) * 1200).toBeCloseTo(p.x, 4);
    expect(((1 - (e[1]! * x + e[5]! * y + e[9]! * z + e[13]!) / w) / 2) * 800).toBeCloseTo(p.y, 4);
  });

  it("keeps the ground under the pointer while zooming", () => {
    const c = camera(), before = c.groundAt(900, 250)!;
    c.zoomBy(6, 900, 250);
    settle(c);
    const after = c.groundAt(900, 250)!;
    expect(c.view.scale).toBeCloseTo(6, 3);
    expect(Math.hypot(after[0] - before[0], after[1] - before[1]) * c.view.scale).toBeLessThan(0.5);
  });

  it("moves the ground with the pointer while dragging", () => {
    const c = camera(), before = c.groundAt(300, 300)!;
    c.panBy([300, 300], [420, 180]);
    const after = c.groundAt(420, 180)!;
    expect(Math.hypot(after[0] - before[0], after[1] - before[1])).toBeLessThan(1e-6);
  });

  it("can keep its home view to one part of the country", () => {
    const c = camera(), whole = c.home();
    c.subject = [[0, 1000], [1200, 1000], [1200, 1900], [0, 1900]];
    const part = c.home();
    expect(part.scale).toBeGreaterThan(whole.scale * 1.5);
    c.jump(part);
    for (const [x, y] of c.subject) { const at = c.screenOf(x, y, 0); expect(at.x > 0 && at.x < 1200 && at.y > 0 && at.y < 800).toBe(true); }
    c.subject = null;
    expect(c.home()).toEqual(whole);
  });

  it("flies to a view and then rests", () => {
    const c = camera();
    c.flyTo({ x: -1500, y: 1400, scale: 9, bearing: 0, pitch: 30 }, 0);
    settle(c);
    expect(c.view).toMatchObject({ x: -1500, y: 1400, scale: 9, bearing: 0, pitch: 30 });
    expect(c.step(1 / 60, 1e6)).toBe(false);
  });

  // The last two are the map of a laptop with a panel open on both sides.
  it.each([[1200, 800, 160], [1440, 900, 160], [1920, 1080, 160], [1100, 520, 160], [1000, 900, 160], [750, 450, 160], [620, 360, 160], [916, 758, 304], [842, 626, 304]])("shows the whole country at home, clear of the panels, at %i by %i with %i pixels covered", (width, height, left) => {
    const c = camera();
    c.resize(width, height);
    c.padding = { left, right: 20, top: 40, bottom: 60 };
    c.jump(c.home());
    const on = HOME.map(([x, y]) => c.screenOf(x, y, 0)), xs = on.map((p) => p.x), ys = on.map((p) => p.y), margin = Math.min(22, 0.04 * height), room = margin - 1;
    expect(Math.min(...xs)).toBeGreaterThan(left + room);
    expect(Math.max(...xs)).toBeLessThan(width - 20 - room);
    expect(Math.min(...ys)).toBeGreaterThan(40 + room);
    expect(Math.max(...ys)).toBeLessThan(height - 60 - room);
    // It is as large as it can be: it fills the free part in one direction.
    expect(Math.min(width - left - 20 - 2 * margin - Math.max(...xs) + Math.min(...xs), height - 100 - 2 * margin - Math.max(...ys) + Math.min(...ys))).toBeLessThan(1);
  });

  it("keeps the whole country in view in a frame that is only a strip", () => {
    const c = camera();
    c.padding = { left: 8, right: 8, top: 42, bottom: 8 };
    for (const [width, height] of [[390, 44], [44, 844], [1, 1]] as const) {
      c.resize(width, height);
      const { x, y } = c.home();
      expect(x).toBeGreaterThan(-3000); expect(x).toBeLessThan(3000);
      expect(y).toBeGreaterThan(-1500); expect(y).toBeLessThan(5000);
    }
  });

  it("fits a box into the free part from any side", () => {
    const c = camera(), box = [-400, 900, 300, 1500] as const;
    c.padding = { left: 300, right: 40, top: 10, bottom: 90 };
    for (const bearing of [0, 35, -120]) {
      c.jump(c.fit(box, { bearing, pitch: 50 }));
      const on = [[box[0], box[1]], [box[2], box[1]], [box[2], box[3]], [box[0], box[3]]].map(([x, y]) => c.screenOf(x!, y!, 0));
      expect(Math.min(...on.map((p) => p.x))).toBeGreaterThan(299);
      expect(Math.max(...on.map((p) => p.x))).toBeLessThan(1161);
      expect(Math.min(...on.map((p) => p.y))).toBeGreaterThan(9);
      expect(Math.max(...on.map((p) => p.y))).toBeLessThan(711);
    }
  });
});
