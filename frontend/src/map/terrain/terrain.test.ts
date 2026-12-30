import { Mesh, Texture, type InstancedBufferGeometry, type Object3D, type ShaderMaterial } from "three";
import { describe, expect, it, vi } from "vitest";
import { MapCamera } from "../engine/camera";
import { refineryKm, unitKm } from "../engine/detail";
import { HexGrid, LARGE, SMALL, heightOf } from "../engine/geo";
import { PLACES, viewOf, type PlaceId } from "../engine/places";
import { shared } from "../engine/shading";
import type { Frame } from "../engine/types";
import { loadWorld, RELIEF } from "../engine/world";
import { Inputs } from "../inputs";
import type { SceneContext } from "../scene";
import { serveData } from "../sites/disk";
import { readCells, wide } from "./cells";
import type { Clearings, Room } from "./clearings";
import { sampleLayers, type Stage } from "./index";
import { facets, NETS } from "./lie";
import { clumpCount, clumpKm, createPlants, scatter } from "./plants";
import { createRelief, net } from "./relief";
import { createRivers, loadRivers, sections, smooth } from "./rivers";
import { keepRoom } from "./room";
import { createTiles } from "./tiles";
import { blocksOf, InView, Sight } from "./view";

describe("mountains", () => {
  it.each(NETS)("builds a whole hexagon from a net with %i facets on each side", (n) => {
    const { corner, toward, index } = net(n);
    expect(index.length / 3).toBe(6 * n * n);
    expect(corner.length / 2).toBe(3 * n * (n + 1) + 1);
    let area = 0;
    for (let i = 0; i < index.length; i += 3) {
      const [a, b, c] = [0, 1, 2].map((k) => [corner[index[i + k]! * 2]!, corner[index[i + k]! * 2 + 1]!] as const) as [readonly [number, number], readonly [number, number], readonly [number, number]];
      const twice = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
      expect(twice).toBeGreaterThan(0); // Every facet faces up.
      area += twice / 2;
    }
    expect(area).toBeCloseTo(1.5 * Math.sqrt(3), 6);

    // A corner that only this net has lies halfway between two corners of the net of half the size.
    const key = (x: number, y: number) => `${x.toFixed(5)},${y.toFixed(5)}`.replaceAll("-0.00000", "0.00000"), coarse = new Set<string>();
    if (n > NETS[0]) { const half = net(n / 2).corner; for (let i = 0; i < half.length; i += 2) coarse.add(key(half[i]!, half[i + 1]!)); }
    for (let i = 0; i < corner.length && coarse.size; i += 2) {
      const x = corner[i]!, y = corner[i + 1]!, dx = toward[i]!, dy = toward[i + 1]!;
      expect(coarse.has(key(x + dx, y + dy)) && coarse.has(key(x - dx, y - dy))).toBe(true);
    }
  });

  it.each([LARGE, SMALL])("splits facets without a jump as the reader comes closer", ({ radius }) => {
    let before = facets(0.2, radius);
    for (let scale = 0.2; scale < 42; scale *= 1.01) {
      const now = facets(scale, radius);
      expect(now.n).toBeGreaterThanOrEqual(before.n);
      if (now.n !== before.n) {
        expect(before.split).toBe(1);
        expect(now.split).toBeLessThan(0.02);
      }
      before = now;
    }
  });
});

describe("plants", () => {
  it("spreads the first points as evenly as all of them", () => {
    const points = scatter(64), s = Math.sqrt(3);
    for (const [x, y] of points) expect(Math.max(Math.abs(x), Math.abs(x / 2 + (y * s) / 2), Math.abs(x / 2 - (y * s) / 2))).toBeLessThanOrEqual(s / 2 + 1e-9);
    for (const many of [4, 16, 64]) {
      const even = Math.sqrt((1.5 * s) / many); // Distance between points on a square net of the same density
      for (let i = 0; i < many; i++) for (let j = 0; j < i; j++) {
        const gaps = [-1, 0, 1].flatMap((a) => [-1, 0, 1].map((b) => Math.hypot(points[i]![0] - points[j]![0] + s * a + (s / 2) * b, points[i]![1] - points[j]![1] + 1.5 * b)));
        expect(Math.min(...gaps)).toBeGreaterThan(even * 0.45);
      }
    }
  });

  it("grows clumps on the screen while they shrink on the ground", () => {
    for (const [far, near] of [[0.5, 1], [1, 3], [3, 11]] as const) {
      expect(clumpKm(near)).toBeLessThan(clumpKm(far));
      expect(clumpKm(near) * near).toBeGreaterThan(clumpKm(far) * far);
      expect(clumpCount(near)).toBeGreaterThan(clumpCount(far));
    }
  });
});

it("varies the tone of open country slowly and without a jump", () => {
  const walk = Array.from({ length: 4000 }, (_, i) => wide(-1500 + i * 0.7, 900 + i * 0.4, 130, 62));
  expect(Math.min(...walk)).toBeGreaterThanOrEqual(0);
  expect(Math.max(...walk)).toBeLessThanOrEqual(1);
  expect(Math.max(...walk) - Math.min(...walk)).toBeGreaterThan(0.6);
  walk.slice(1).forEach((v, i) => expect(Math.abs(v - walk[i]!)).toBeLessThan(0.04));
});

describe("rivers", () => {
  it("rounds corners and keeps both ends", () => {
    const line = smooth([[0, 0], [10, 0], [10, 10]]);
    expect(line[0]).toEqual([0, 0]);
    expect(line.at(-1)).toEqual([10, 10]);
    expect(line.some(([x, y]) => x === 10 && y === 0)).toBe(false);
  });

  it("cuts a river into joined pieces that each have one width", () => {
    const points = Array.from({ length: 9 }, (_, i): [number, number] => [i, 0]), lines = sections({ points }, points.map(([x]) => 0.5 + x * 0.2), 0);
    expect(lines.length).toBeGreaterThan(3);
    lines.slice(1).forEach((line, i) => {
      expect(line.points[0]).toEqual(lines[i]!.points.at(-1));
      expect(line.km!).toBeGreaterThan(lines[i]!.km!);
    });
  });
});

it("sorts things into blocks without losing any", () => {
  const grid = new HexGrid(24, 40, 30), all = Array.from({ length: grid.size }, (_, c) => c), blocks = blocksOf(all, (c) => grid.center(c), 460, 24, 30);
  expect(blocks.flatMap(({ ids }) => [...ids]).sort((a, b) => a - b)).toEqual(all);
  for (const { ids, x0, x1, y0, y1 } of blocks) for (const c of ids) {
    const [x, y] = grid.center(c);
    expect(x > x0 && x < x1 && y > y0 && y < y1).toBe(true);
  }
});

it("asks only once what stands on a block, until the rule changes", () => {
  const list = new InView(blocksOf([1, 2, 3, 40], (id) => [id, 0], 10, 1, 1), 16), all = { sees: () => true } as unknown as Sight, none = { sees: () => false } as unknown as Sight;
  const twice = vi.fn((id: number, out: Uint32Array, n: number) => { out[n++] = id; out[n++] = id + 100; return n; });
  expect(list.update(all, 1, twice)).toBe(8);
  expect([...list.ids.array].slice(0, 8)).toEqual([1, 101, 2, 102, 3, 103, 40, 140]);
  expect([list.update(none, 1, twice), list.update(all, 1, twice), twice.mock.calls.length]).toEqual([0, 8, 4]);
  list.update(all, 2, twice);
  expect(twice.mock.calls.length).toBe(8);
});

describe("room for sites", () => {
  const look = (scale: number) => ({ scale, moving: false, mix: { hex: 1 }, shown: () => 1 }) as unknown as Frame;

  it("clears the great pipelines while they are on the map, and only then", () => {
    const drawn: Room[] = [], routes = [[[0, 0], [90, 0]]], pipelines: { routes: unknown } = { routes: null };
    const engine = { camera: { view: { scale: 1 } }, get: (id: string) => (id === "pipelines" ? pipelines : undefined), invalidate() {} };
    const room = keepRoom({ engine, inputs: new Inputs() } as unknown as SceneContext, { draw: (r: Room) => drawn.push(r) } as unknown as Clearings), cleared = () => drawn.filter((r) => r.pipelines).map((r) => r.pipelines);
    room.update(look(1));
    expect(cleared()).toEqual([]); // Their file is still on the way.
    pipelines.routes = routes;
    room.update(look(1));
    room.update(look(1));
    expect(cleared()).toEqual([routes]);
    room.update({ ...look(1), shown: (id: string) => Number(id !== "pipelines") } as unknown as Frame);
    expect(cleared()).toEqual([routes, []]);
    room.stop();
  });

  it("clears the ground where refineries and sites stand now", () => {
    vi.useFakeTimers();
    const scale = 2, inputs = new Inputs(), drawn: Room[] = [], farm = { id: "terminals", moves: 1, clears: () => [{ at: [50, 60], size: 0.001 }] };
    let stands: unknown = null;
    const engine = { camera: { view: { scale } }, get: (id: string) => (id === "refineries" ? { stands } : id === "terminals" ? farm : undefined), invalidate() {} };
    const room = keepRoom({ engine, inputs } as unknown as SceneContext, { draw: (r: Room) => drawn.push(r) } as unknown as Clearings);
    inputs.set({ refineries: { refineries: [{ lon: -95, lat: 30, capacity_bcd: 300000 }] } as never });
    expect(drawn.at(-1)!.sites!.map(({ size }) => size)).toEqual([1]);

    // As soon as the refineries say where they stand, that counts: here one stands aside and one is hidden inside its centre.
    stands = { things: [{ name: "a" }, { name: "b" }], plants: 2, at: (i: number) => ({ x: 7, y: 8, size: i ? 0 : 0.5 }) };
    vi.advanceTimersByTime(300);
    room.update(look(scale));
    const [plant, site, ...more] = drawn.at(-1)!.sites!;
    expect(more).toEqual([]);
    expect(plant!.at).toEqual([7, 8]);
    expect(plant!.size * refineryKm(scale)).toBeCloseTo(0.5 * unitKm(scale), 9);
    expect(site!.at).toEqual([50, 60]);
    expect((site!.size * refineryKm(scale)) / 2).toBeCloseTo(2.5, 9); // The picture cannot show a smaller clearing.

    const times = drawn.length;
    room.update(look(scale));
    expect(drawn.length).toBe(times);
    room.stop();
    vi.useRealTimers();
  });
});

it("lays hexagons among mountains at the floor of their valleys, and flat country at its own height", async () => {
  serveData();
  for (const level of Object.values(await loadWorld()).filter((part) => "elev" in part)) for (let i = 0; i < level.count; i += 7) {
    if (level.isWater(i)) continue;
    const mean = heightOf(level.elev[i]!);
    if (level.relief[i] === RELIEF.flat) expect(level.top(i)).toBe(mean);
    else expect(mean === 0 || level.top(i) < mean).toBe(true);
  }
});

it("stays inside its budget in every standard view", async () => {
  serveData();
  const world = await loadWorld(), rivers = await loadRivers(), cells = readCells(world), empty = new Texture(), view = new Sight();
  shared.uRelief.value = 1;
  const stage = { world, cells, lie: { uniforms: {} }, patterns: empty, depth: empty, sight: () => view, engine: { invalidate() {} } } as unknown as Stage;
  const layers = [createTiles(stage), createRelief(stage), createPlants(stage), createRivers(world, rivers)];
  for (const name of ["home", ...Object.keys(PLACES)]) {
    const camera = new MapCamera();
    camera.resize(1920, 1080);
    camera.jump(name === "home" ? camera.home() : viewOf(name as PlaceId));
    const { scale } = camera.view, detail = scale > 3.1 ? 1 : 0;
    const frame = { scale, detail, bounds: camera.bounds(80 + 60 / scale), camera, mix: { hex: 1, terminal: 0, fundamentals: 0, flows: 0 }, shown: () => 1, quality: "high", animate: false, moving: false, mode: "hex" } as unknown as Frame;
    view.look(frame);
    let triangles = 2, calls = 1; // The sea
    const count = (o: Object3D) => {
      if (!o.visible) return;
      if (o instanceof Mesh) { const g = o.geometry as InstancedBufferGeometry; triangles += (g.instanceCount * g.index!.count) / 3; calls++; }
      o.children.forEach(count);
    };
    for (const layer of layers) { layer.update(frame); count(layer.object!); }
    expect(triangles, `${name}: triangles`).toBeLessThan(700_000);
    expect(calls, `${name}: draw calls`).toBeLessThanOrEqual(60);
    expect(triangles, `${name}: something is drawn`).toBeGreaterThan(20_000);
  }

  // The chip starts with the programs of a tiny world. If the real land had others, that work would be for nothing.
  const programs = (parts: readonly Object3D[]) => new Set(parts.flatMap((o) => (o instanceof Mesh ? [o.material as ShaderMaterial] : [])).filter((m) => m.defines?.LEVEL !== 1)
    .map((m) => JSON.stringify([m.defines, m.extensions, m.transparent, m.blending, m.depthWrite, m.vertexShader, m.fragmentShader])));
  const parts: Object3D[] = [];
  for (const { object } of layers) object!.traverse((o) => parts.push(o));
  const early = programs(sampleLayers(stage.engine, empty, stage.lie).parts), real = programs(parts);
  expect(real.size).toBeGreaterThanOrEqual(5);
  expect([...real].filter((p) => !early.has(p)).map((p) => p.slice(0, 200))).toEqual([]);
}, 90_000);
