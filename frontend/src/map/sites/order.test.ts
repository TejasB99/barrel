import { describe, expect, it } from "vitest";
import { arrange, FLAT, Floor, SOLID, type Place, type Stand, type Taken } from "./order";

const MOST = 42;
const stand = (x: number, reach: number, rank: number, more: Partial<Stand> = {}): Stand => ({ x, y: 0, reach, rank, from: 1, ...more });
const run = (stands: Stand[], ...rest: Parameters<typeof arrange> extends [unknown, number, ...infer R] ? R : never) => arrange(new Map([["a", stands]]), MOST, ...rest).get("a")!;
/** True when two stands touch at a scale. A little closer than their circles is allowed. */
const touch = (a: Stand, b: Stand, scale: number) => {
  const h = SOLID.km(1, scale), dx = a.x + (a.shift?.[0] ?? 0) * h - b.x - (b.shift?.[0] ?? 0) * h, dy = a.y + (a.shift?.[1] ?? 0) * h - b.y - (b.shift?.[1] ?? 0) * h;
  return Math.hypot(dx, dy) < 0.859 * (a.reach + b.reach) * h;
};

describe("the order of sites", () => {
  it("lets the larger one stand and the smaller one wait until there is room", () => {
    const large = stand(0, 0.9, 10), small = stand(12, 0.3, 5), [a, b] = run([large, small]) as [Place, Place];
    expect(a.from).toBe(1);
    expect(b.from).toBeGreaterThan(1);
    expect(touch(large, small, b.from * 0.97)).toBe(true);
    expect(touch(large, small, b.from * 1.03)).toBe(false);
  });

  it("does not depend on the order in which the sites arrive", () => {
    const all = [stand(0, 0.9, 10), stand(12, 0.3, 5), stand(20, 0.5, 7)];
    expect(run([...all].reverse()).reverse()).toMatchObject(run(all).map(({ from }) => ({ from })));
  });

  it("names the site in whose place another one lies", () => {
    const large = stand(0, 0.9, 10), [, b] = run([large, stand(0.1, 0.3, 5)]) as [Place, Place];
    expect(b.from).toBe(Infinity);
    expect(b.host).toBe(large);
  });

  it("leaves two sites apart that never meet at the same scale", () => {
    const far = stand(0, 0.9, 10, { from: 0.3, to: 2 }), near = stand(1, 0.9, 9, { from: 2 });
    expect(run([far, near]).map((p) => p.from)).toEqual([0.3, 2]);
  });

  it("keeps refineries clear, at every closer scale too", () => {
    const plant = (scale: number) => [{ x: 0, y: 0, half: SOLID.km(1, scale) }], [near, far] = run([stand(20, 0.3, 5), stand(400, 0.3, 5)], SOLID, plant) as [Place, Place];
    expect(far.from).toBe(1);
    expect(near.from).toBeGreaterThan(1);
    for (let s = near.from; s <= MOST; s *= 1.1) expect(20).toBeGreaterThan((SOLID.km(1, s) + SOLID.km(0.3, s)) * 0.8);
  });

  it("lets an important site step aside, to the nearest place that is free", () => {
    const large = stand(0, 0.9, 10), others = () => [0.3, 0.8, 1.5, 2].map((r) => ({ x: 1, y: 0, shift: [r, 0] as const, from: 2.8 }));
    const [, moved, waits] = run([large, stand(1, 0.4, 5, { others }), stand(-1, 0.4, 4)]) as [Place, Place, Place];
    expect(moved).toEqual({ from: 2.8, other: { x: 1, y: 0, shift: [1.5, 0], from: 2.8 } });
    expect(touch(large, stand(1, 0.4, 5, { shift: [1.5, 0] }), 2.8)).toBe(false);
    expect(waits.from).toBe(Infinity);
  });

  it("keeps its real place when that is free soon enough", () => {
    const others = () => [{ x: 0, y: 0, shift: [2, 0] as const }];
    expect(run([stand(0, 0.5, 10), stand(26, 0.5, 5, { others })])[1]!.other).toBeUndefined();
  });

  it("makes room for what stands in any case", () => {
    const [a, b] = run([stand(0, 0.9, 10, { fixed: true }), stand(0.1, 0.9, 9, { fixed: true })], SOLID, () => [{ x: 0, y: 0, half: 50 }]) as [Place, Place];
    expect([a.from, b.from]).toEqual([1, 1]);
  });

  it("parts flat symbols by their size in pixels", () => {
    expect(run([stand(0, 5, 2), stand(4, 3, 1)], FLAT).map((p) => p.from)).toEqual([1, 2]);
  });
});

describe("the floor", () => {
  it("spreads its work over several pictures and tells every layer once", () => {
    const floor = new Floor(MOST), told: number[] = [];
    floor.put("a", Array.from({ length: 900 }, (_, i) => stand(i * 3, 0.4, i)), (places) => told.push(places.length));
    floor.put("b", [stand(5, 0.4, 5000)], (places) => told.push(places.length));
    let pictures = 0;
    while (floor.settle(0)) pictures++;
    expect(pictures).toBeGreaterThan(10);
    expect(told.sort()).toEqual([1, 900]);
    expect(floor.settle(0)).toBe(false);
  });

  it("begins again when something new arrives in the middle of the work", () => {
    const floor = new Floor(MOST), told: number[] = [];
    floor.put("a", Array.from({ length: 200 }, (_, i) => stand(i * 3, 0.4, i)), (places) => told.push(places.length));
    floor.settle(0);
    floor.put("b", [stand(5, 0.4, 5000)], (places) => told.push(-places.length));
    while (floor.settle(1));
    expect(told).toEqual([200, -1]);
  });

  it("gives the ground of a group that is switched off to the others", () => {
    const floor = new Floor(MOST), from: number[] = [], settle = (isOn: (group: string) => boolean) => { floor.only(isOn); while (floor.settle(5)); };
    floor.put("terminals", [stand(0, 0.9, 10)]);
    floor.put("docks", [stand(0.1, 0.3, 5)], ([place]) => from.push(place!.from));
    settle(() => true);
    settle((group) => group !== "terminals");
    settle(() => true);
    settle(() => true);
    expect(from).toEqual([Infinity, 1, Infinity]);
  });
});

describe("soft ground", () => {
  const name: Taken = () => [{ x: 0, y: 0, half: 2, soft: true }], here = stand(0, 0.3, 5, { from: 2 });

  it("stays free while another place will do", () => {
    const [place] = run([{ ...here, others: () => [{ x: 0, y: 0, shift: [1.2, 0], from: 2 }] }], SOLID, name);
    expect(place).toMatchObject({ from: 2, other: { shift: [1.2, 0] } });
  });

  it("is taken by an important site that finds no other place, and never by a small one", () => {
    expect(run([{ ...here, others: () => [] }], SOLID, name)).toEqual([{ from: 2 }]);
    expect(run([here], SOLID, name)).toEqual([{ from: Infinity }]);
  });
});
