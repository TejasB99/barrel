import { describe, expect, it } from "vitest";
import { BOX, crossings, layOut, pathOf, settle, smallest, volumeOf, type Drawing, type Volumes } from "./layout";
import { between, numbersOf } from "./painter";
import { CUTS, DRAWN, LAST, ORDER, PIPES, PRODUCTS, UNITS } from "./plan";
import file from "./runs.fixture.json";

const RUNS = file.runs.map((r) => { const s = Object.entries(r.streams) as [string, number[]][]; return { name: r.name, usual: new Map(s.map(([id, v]) => [id, v[0]!])) as Volumes, now: new Map(s.map(([id, v]) => [id, v[1]!])) as Volumes }; });
const SIZES = [[smallest.width, smallest.height], [926, 400], [1210, 560], [1720, 820]] as const;
const HEAD = 24, SUM = 26;
/** Room for the largest crude line, as the diagram works it out. */
const draw = (r: (typeof RUNS)[number], width: number, height: number): Drawing => {
  const row = (height - HEAD - SUM) / PRODUCTS.length, crude = (r.usual.get("CRUDE>CDU:crude") ?? 0) / 0.95;
  return layOut(r.usual, r.now, { width, height, scale: (height * 0.15) / (crude * 1.2), rows: PRODUCTS.map((_, i) => HEAD + (i + 0.5) * row) });
};
const all = RUNS.flatMap((r) => SIZES.map(([w, h]) => ({ name: `${r.name}, ${Math.round(w)} by ${h}`, run: r, width: w, height: h, d: draw(r, w, h) })));

describe("the plan", () => {
  it("gives every pipe a lane in every column that it passes, and no other", () => {
    for (const p of PIPES) for (let c = p.start + 1; c < p.end; c++) expect(ORDER[c]!.includes(p.id), `${p.id} in column ${c}`).toBe(true);
    ORDER.forEach((column, c) => { for (const id of column.filter((x) => x.includes(">"))) { const p = PIPES.find((x) => x.id === id)!; expect(p.start < c && p.end > c, id).toBe(true); } });
  });
  it("starts every pipe of a tower at one of its cuts", () => {
    const cuts = CUTS.flatMap((c) => c.pipes).sort();
    expect(cuts).toEqual(PIPES.filter((p) => p.from === "CDU" || p.from === "VDU").map((p) => p.id).sort());
  });
  it("leaves out only hydrogen, sulfur, what the plant burns, and thin streams between units", () => {
    for (const r of RUNS) for (const [id, v] of r.now) if (!DRAWN.has(id) && v > (r.now.get("CRUDE>CDU:crude") ?? 0) * 0.02) expect(id, r.name).toMatch(/FUEL|fuel|gas|hydrogen|sulfur|butane/);
  });
  it("crosses pipes only where the plan says so", () => {
    for (const r of RUNS) {
      const found = crossings(r.usual), of = new Map(PIPES.map((p) => [p.id, p]));
      expect(found.filter((x) => ![1, 2, 3, 5].includes(x.gap) && x.a !== "HDT_DIESEL>JET" && x.b !== "HDT_DIESEL>JET"), r.name).toEqual([]);
      // Two cuts of one tower are two ends.
      const end = (id: string) => CUTS.find((c) => c.pipes.includes(id))?.id ?? of.get(id)!.from;
      for (const { a, b } of found) expect(end(a) === end(b) || of.get(a)!.to === of.get(b)!.to, `${a} and ${b}`).toBe(false);
    }
  });
});

describe.each(all)("$name", ({ d, run, width, height }) => {
  it("keeps every box inside the picture and apart from the others", () => {
    for (const b of d.boxes) { expect(b.x).toBeGreaterThanOrEqual(0); expect(b.y).toBeGreaterThanOrEqual(-0.01); expect(b.x + b.width).toBeLessThanOrEqual(width); expect(b.y + b.height, b.id).toBeLessThanOrEqual(height + 0.01); }
    d.boxes.forEach((a, i) => d.boxes.slice(i + 1).forEach((b) => { if (a.x < b.x + b.width && b.x < a.x + a.width) expect(a.y + a.height <= b.y + 0.01 || b.y + b.height <= a.y + 0.01, `${a.id} and ${b.id}`).toBe(true); }));
    expect(UNITS.every((u) => d.boxes.some((b) => b.id === u))).toBe(true);
  });
  it("draws no pipe over a box that it does not join", () => {
    for (const r of d.routes) { const p = PIPES.find((x) => x.id === r.id)!; r.leaps.slice(1).forEach((l, i) => { for (const b of d.boxes) if (b.id !== p.from && b.id !== p.to && b.x < l.x0 && b.x + b.width > r.leaps[i]!.x1) expect(l.from + r.room / 2 <= b.y + 0.6 || l.from - r.room / 2 >= b.y + b.height - 0.6, `${r.id} over ${b.id}`).toBe(true); }); }
  });
  it("keeps the order of the plan at both ends of every gap", () => {
    const crossed = new Set(crossings(new Map([...run.now].map(([id, v]) => [id, Math.max(v, run.usual.get(id) ?? 0)]))).map((x) => `${x.gap} ${[x.a, x.b].sort().join(" ")}`));
    for (let gap = 0; gap < LAST; gap++) {
      const here = d.routes.flatMap((r) => { const p = PIPES.find((x) => x.id === r.id)!, leap = r.leaps[gap - p.start]; return leap && gap >= p.start ? [{ id: r.id, leap }] : []; });
      here.forEach((a, i) => here.slice(i + 1).forEach((b) => {
        const swaps = (a.leap.from - b.leap.from) * (a.leap.to - b.leap.to) < -0.01;
        if (swaps) expect(crossed.has(`${gap} ${[a.id, b.id].sort().join(" ")}`), `${a.id} and ${b.id} in gap ${gap}`).toBe(true);
      }));
    }
  });
  it("has no number that is not a number", () => {
    const numbers = numbersOf(d, (id) => { const p = PIPES.find((x) => x.id === id); return p ? { usual: volumeOf(p, run.usual), now: volumeOf(p, run.now) } : { usual: 0, now: 0 }; }, () => null);
    for (const [key, v] of numbers) expect(v.every(Number.isFinite), key).toBe(true);
    for (const r of d.routes) expect(pathOf(r.leaps, r.room)).toMatch(/^M[\d. HVACM,-]+$/);
    expect(d.boxes.find((b) => b.id === "CDU")!.height).toBeGreaterThanOrEqual(BOX.height);
  });
});

describe("moving from one run to the next", () => {
  it("starts at the old picture and ends at the new one", () => {
    const a = new Map([["pipe/x", [2, 2, 0, 10, 5, 5, 5]], ["box/FCC", [1, 1, 1, 1, 0.5, 0.5, 1]]]), b = new Map([["pipe/x", [2, 0, 0, 10, 7, 9, 5]], ["pipe/y", [3, 3, 0, 10, 1, 1, 5]]]);
    expect(between(a, b, 0).get("pipe/x")).toEqual(a.get("pipe/x"));
    expect(between(a, b, 1).get("pipe/x")).toEqual(b.get("pipe/x"));
    expect(between(a, b, 0.5).get("pipe/x")).toEqual([2, 1, 0, 10, 6, 7, 5]);
  });
  it("lets a new pipe grow in its place, and an old one shrink", () => {
    const a = new Map([["pipe/old", [4, 4, 0, 10, 1, 1, 5]]]), b = new Map([["pipe/new", [3, 3, 0, 10, 2, 2, 5]]]), mid = between(a, b, 0.5);
    expect([mid.get("pipe/old"), mid.get("pipe/new")]).toEqual([[2, 2, 0, 10, 1, 1, 5], [1.5, 1.5, 0, 10, 2, 2, 5]]);
  });
});

describe("putting things in a column", () => {
  const item = (id: string, size: number, before = 2) => ({ id, size, before });
  it("puts each where it wants to be when there is room", () => expect(settle([item("a", 4), item("b", 4)], [10, 30], [1, 1], 0, 100)).toEqual([10, 30]));
  it("lets two that want the same place meet half way, in their order", () => expect(settle([item("a", 4), item("b", 4)], [20, 20], [1, 1], 0, 100)).toEqual([17, 23]));
  it("stays inside the column and shrinks the distances when it is full", () => {
    const [a, b, c] = settle([item("a", 10, 0), item("b", 10, 10), item("c", 10, 10)], [90, 91, 92], [1, 1, 1], 0, 40);
    expect([a, b, c]).toEqual([5, 20, 35]);
  });
});
