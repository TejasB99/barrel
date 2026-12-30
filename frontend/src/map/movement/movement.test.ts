import type { Mesh } from "three";
import { beforeAll, describe, expect, it } from "vitest";
import type { Schema } from "../../api/client";
import { MapCamera } from "../engine/camera";
import type { MapEngine } from "../engine/engine";
import { projectMain } from "../engine/geo";
import { leaves } from "../engine/labels";
import { viewOf } from "../engine/places";
import type { Frame, Hit, MapMode } from "../engine/types";
import { loadWorld, type World } from "../engine/world";
import { Inputs, type ScenarioImpact } from "../inputs";
import { readData, serveData } from "../sites/disk";
import { createMovement } from ".";
import recorded from "./api.fixture.json";
import { Convoy, lengthOf, sharedBy } from "./convoy";
import { CORRIDORS, corridorOf, unknown, type Leg } from "./corridors";
import { arrange, headingAt, offsetAt, placeAt } from "./layout";
import { cardOf, PATH_NOTE, RibbonLayer, tripOf, type Sea } from "./layer";
import { FIRST, Movements, networkLanes, volumeAt, type Lane } from "./model";
import { exitLabels, flowLabels } from "./names";
import { Ribbons } from "./ribbons";
import { sightOf, type Box } from "./sight";
import { grownAt } from "./tankers";
import { legend, pixelsPerKbd, SHIPS, shipAmount, shipsFor, WIDTH } from "./width";

type Network = Schema<"FlowNetwork">;
type Edge = Schema<"FlowEdge">;
type Playback = Schema<"Playback">;

/** Build a full answer of the API from the short record of it. */
function answer({ product, period, edges, members }: (typeof recorded.networks)[number]): Network {
  const names = recorded.names as Record<string, string>;
  return {
    product, period, source: "EIA", nodes: [],
    edges: edges.map(([id, value, dataClass]): Edge => {
      const [, origin, destination, mode = "trade"] = /^(P\d|US|TR:[^>]+)>(P\d|US|TR:[^:]+)(?::(\w+))?$/.exec(id as string)!;
      return {
        id, origin, destination, mode, kind: /TR:/.test(id as string) ? "trade" : "domestic", mode_name: mode, origin_name: names[origin!], destination_name: names[destination!],
        volume: { value, data_class: dataClass, change: null, yoy: null, avg: null, years: null, note: null, ref: null }, high: null, members: ((members as unknown as Record<string, [string, number | null][]>)[id as string] ?? []).map(([m, v]) => ({ id: m, name: m, value: v })),
      } as unknown as Edge;
    }),
  } as unknown as Network;
}
const networks = recorded.networks.map(answer), playback = recorded.playback as unknown as Playback;
const nameOf = ({ product, period }: Network) => `${product} ${period}`;

/** A picture of the map, as the engine describes it, without a graphics chip. */
function picture(over: Partial<Frame> & { layers?: Record<string, number> } = {}): Frame {
  const camera = new MapCamera();
  camera.resize(1920, 1080);
  const mix: Record<MapMode, number> = { hex: 1, terminal: 0, fundamentals: 0, flows: 0 };
  return {
    time: 0, dt: 1 / 30, view: camera.view, camera, scale: camera.home().scale, bounds: [-9e3, -9e3, 9e3, 9e3], detail: 0, mode: "hex", mix, quality: "high", animate: false, moving: false,
    shown: (id) => over.layers?.[id] ?? 1, ...over,
  };
}
/** The model of all movements after one picture. */
function modelOf(patch: Parameters<Inputs["set"]>[0], frame = picture()) {
  type Listen = Pick<MapEngine, "stats" | "on" | "invalidate">;
  let point: (hit: Hit | null) => void = () => {}, asked = 0;
  const inputs = new Inputs(), on = ((_: "hover", run: typeof point) => { point = run; return () => {}; }) as Listen["on"];
  const engine: Listen = { stats: { frames: 0, milliseconds: 0, triangles: 0, calls: 0 }, on, invalidate: () => { asked++; } };
  inputs.set(patch);
  const movements = new Movements(engine, inputs);
  const draw = (next = frame) => { engine.stats.frames++; movements.step(next); return movements; };
  draw();
  /** Move the pointer onto a thing of a layer. Gives the number of new pictures that this asked for. */
  const pointAt = (layer: string, id: string | null) => { const before = asked; point(id === null ? null : { kind: "flow", layer, id, x: 0, y: 0, distance: 0 }); return asked - before; };
  return { movements, inputs, draw, pointAt };
}

describe("corridors", () => {
  it("knows a path for every pair of regions that EIA reports", () => {
    for (const { product, edges } of networks) for (const { origin, destination, mode } of edges) {
      expect(corridorOf(origin, destination, mode as Lane["way"], product).isKnown, `${origin} to ${destination} by ${mode}`).toBe(true);
    }
    for (const { origin, destination, kind } of playback.movements) expect(corridorOf(origin, destination, kind === "domestic" ? "pipeline" : "trade", playback.product).isKnown).toBe(true);
    expect([...unknown]).toEqual([]);
  });

  it("says for every path what it follows", () => {
    expect(CORRIDORS.length).toBeGreaterThan(60);
    for (const { key, basis } of CORRIDORS) expect(basis.length, key).toBeGreaterThan(10);
  });

  it("draws an arc for a new pair and reports it", () => {
    const { isKnown, legs, basis } = corridorOf("P4", "TR:Atlantis", "trade", "JET");
    expect(isKnown).toBe(false);
    expect(basis).toContain("plain arc");
    expect(legs[0]!.length).toBeGreaterThan(100);
    expect(unknown.has("P4>TR:Atlantis:trade")).toBe(true);
    unknown.clear();
  });

  it("runs the way back along the same path", () => {
    const out = corridorOf("P3", "P1", "marine", "JET"), back = corridorOf("P1", "P3", "marine", "JET"), n = out.legs[0]!.points.length;
    expect(back.legs[0]!.points[n - 1]).toEqual(out.legs[0]!.points[0]);
    expect(back.key).toBe(out.key);
  });

  it("goes round Africa with crude for Northeast Asia, and through Panama with products", () => {
    expect(corridorOf("P3", "TR:Northeast Asia", "trade", "CRUDE").basis).toContain("Africa");
    expect(corridorOf("P3", "TR:Northeast Asia", "trade", "GASOLINE").basis).toContain("Panama");
  });
});

describe("paths on the ground", () => {
  let world: World | null = null;
  beforeAll(async () => {
    if (!readData("geo/hex/manifest.json")) return;
    serveData();
    world = await loadWorld();
  });
  const corridors = () => CORRIDORS.map(({ key }) => {
    const [, from, to, way, crude] = /^(P\d|US)-(.+?)(?: (pipeline|marine|rail))?( crude)?$/.exec(key)!;
    return corridorOf(from!, way ? to! : `TR:${to}`, (way ?? "trade") as Lane["way"], crude ? "CRUDE" : "JET");
  });
  /** `count` places spread evenly over many legs. The first and the last `quay` km lie in a harbor, so they do not count. */
  function sampled(legs: Leg[], count: number, quay: number) {
    const total = legs.reduce((sum, { length }) => sum + Math.max(length - 2 * quay, 0), 0);
    return Array.from({ length: count }, (_, i) => {
      let km = (total * (i + 0.5)) / count, l = 0;
      while (km > Math.max(legs[l]!.length - 2 * quay, 0)) km -= Math.max(legs[l++]!.length - 2 * quay, 0);
      return placeAt(legs[l]!, km + quay);
    });
  }

  it("keeps sea lanes on the water", ({ skip }) => {
    if (!world) return skip();
    const land = sampled(corridors().filter(({ bed }) => bed === "sea").flatMap(({ legs }) => legs), 200, 70).filter(({ x, y }) => {
      const at = world!.coarse.at(x, y);
      return at >= 0 && !world!.coarse.isWater(at);
    });
    expect(land.map(({ x, y }) => [Math.round(x), Math.round(y)])).toEqual([]);
  });

  it.each(networks.map((n) => [nameOf(n), n] as const))("never sends a ship over land, also where many lanes share a strait: %s", (_, network) => {
    if (!world) return;
    const aground: string[] = [];
    for (const scale of [0.269, 0.359, 0.6, 1.25]) {
      const { movements } = modelOf({ product: network.product, network }, picture({ scale }));
      for (const lane of movements.lanes) {
        if (lane.corridor.bed !== "sea" || lane.shown < 0.5 || !shipsFor(lane.volume, movements.perShip)) continue;
        lane.corridor.legs.forEach((leg, l) => {
          for (let km = Math.max(60, 20 / scale); km < leg.length - Math.max(60, 20 / scale); km += 20) {
            const { x, y } = placeAt(leg, km, (offsetAt(lane.knots[l]!, km) * movements.perKbd) / scale), at = world!.coarse.at(x, y);
            if (at >= 0 && !world!.coarse.isWater(at)) aground.push(`${lane.id} at ${scale}: ${Math.round(x)}, ${Math.round(y)}`);
          }
        });
      }
    }
    expect(aground).toEqual([]);
  });

  it("keeps barges near their rivers", ({ skip }) => {
    const water = readData<{ features: { properties: { name: string }; geometry: { type: string; coordinates: [number, number][] | [number, number][][] } }[] }>("geo/water/waterways.geojson");
    if (!water) return skip();
    const river = water.features.filter(({ properties: { name } }) => /^(Mississippi|Ohio) River$/.test(name))
      .flatMap(({ geometry }) => (geometry.type === "MultiLineString" ? (geometry.coordinates as [number, number][][]).flat() : (geometry.coordinates as [number, number][]))).map(([lon, lat]) => projectMain(lon, lat));
    const barges = corridors().filter(({ key }) => / marine/.test(key) && /P2/.test(key)).flatMap(({ legs }) => legs);
    // 60 km is one and a half of the large hexagons: the river and its barges share a tile or touch.
    for (const { x, y } of sampled(barges, 200, 0)) expect(Math.min(...river.map(([a, b]) => Math.hypot(a - x, b - y)))).toBeLessThan(60);
  });
});

describe("widths", () => {
  it.each(networks.map((n) => [nameOf(n), n] as const))("adds up to the reported volume: %s", (_, network) => {
    const lanes = networkLanes(network), sum = (list: (number | null)[]) => list.reduce<number>((all, v) => all + (v ?? 0), 0);
    expect(sum(lanes.map(({ volume }) => volume))).toBeCloseTo(sum(network.edges.map(({ volume }) => volume.value)), 6);
    expect(new Set(lanes.map(({ id }) => id)).size).toBe(lanes.length);
    // No figure becomes a zero on the way.
    expect(lanes.filter(({ volume }) => volume === null).length).toBe(network.edges.filter(({ volume }) => volume.value === null).length);
  });

  it("follows volume in a straight line, on one scale for a product", () => {
    const { movements } = modelOf({ product: "DISTILLATE", network: networks[0]! });
    for (const { volume, width } of movements.lanes) if (volume !== null) expect(width).toBe(volume);
    const [large, , small] = legend("DISTILLATE", 0.36, "hex");
    expect(large!.pixels / small!.pixels).toBeCloseTo(large!.kbd / small!.kbd);
    expect(large!.pixels).toBeCloseTo(large!.kbd * pixelsPerKbd("DISTILLATE", 0.36, { hex: 1, terminal: 0, fundamentals: 0, flows: 0 }));
  });

  it("draws an outline and no volume where EIA reports nothing", () => {
    const network = networks.find(({ edges }) => edges.some(({ volume }) => volume.value === null))!, { movements } = modelOf({ product: network.product, network });
    const empty = movements.lanes.filter(({ volume }) => volume === null);
    expect(empty.length).toBeGreaterThan(0);
    for (const lane of empty) expect(lane.blank).toBe(1);
  });

  it("shows the ten largest at home and all of them closer in", () => {
    const frame = picture(), { movements, draw } = modelOf({ product: "DISTILLATE", network: networks[0]! }, frame), count = () => new Set(movements.lanes.filter(({ shown }) => shown > 0).map(({ edge }) => edge)).size;
    expect(count()).toBe(FIRST);
    draw(picture({ scale: 1.25 }));
    expect(count()).toBe(networks[0]!.edges.filter(({ volume: { value } }) => value === null || value >= 0.05).length);
  });

  it("draws no line for a volume that reads 0.0", () => {
    const network = { ...networks[0]!, edges: networks[0]!.edges.map((edge, i) => ({ ...edge, volume: { ...edge.volume, value: [0, 0.04, 0.05][i] ?? edge.volume.value } })) };
    const { movements: { lanes } } = modelOf({ product: "DISTILLATE", network }, picture({ scale: 1.25 })), shown = (i: number) => lanes.filter(({ edge }) => edge === network.edges[i]!.id).map((lane) => lane.shown > 0);
    expect([shown(0), shown(1), shown(2)]).toEqual([[false], [false], [true]]);
  });
});

describe("ribbons side by side", () => {
  it.each(networks.map((n) => [nameOf(n), n] as const))("never lie on top of each other: %s", (_, network) => {
    const { movements: { lanes } } = modelOf({ product: network.product, network }, picture({ scale: 1.25 }));
    const shown = lanes.filter(({ shown: s, width }) => s > 0 && width > 0);
    // In a bundle: the places across at one gate do not overlap.
    const gates = new Map<string, { from: number; to: number }[]>();
    for (const lane of shown) lane.corridor.legs.forEach((leg, l) => {
      for (const { name, km, heading } of leg.gates) {
        const middle = heading * offsetAt(lane.knots[l]!, km);
        gates.set(name, [...(gates.get(name) ?? []), { from: middle - lane.width / 2, to: middle + lane.width / 2 }]);
      }
    });
    for (const [name, list] of gates) {
      list.sort((a, b) => a.from - b.from);
      for (let i = 1; i < list.length; i++) expect(list[i]!.from, name).toBeGreaterThanOrEqual(list[i - 1]!.to);
    }
    // Along the whole way: a movement and the one in the opposite direction.
    for (const a of shown) for (const b of shown) {
      if (a.corridor.key !== b.corridor.key || a.origin !== b.destination || a.destination !== b.origin) continue;
      a.corridor.legs.forEach((leg, l) => {
        const other = b.knots[a.corridor.legs.length - 1 - l]!;
        for (let i = 0; i <= 40; i++) {
          const km = (leg.length * i) / 40, apart = offsetAt(a.knots[l]!, km) + offsetAt(other, leg.length - km);
          expect(Math.abs(apart), `${a.id} and ${b.id}`).toBeGreaterThanOrEqual((a.width + b.width) / 2);
        }
      });
    }
  });

  it.each(networks.map((n) => [nameOf(n), n] as const))("never fold over themselves in a bend: %s", (_, network) => {
    // Flows on a small screen is the hardest case: the widest ribbons on the smallest land.
    const mix = { hex: 0, terminal: 0, fundamentals: 0, flows: 1 }, scale = 0.269, { movements } = modelOf({ product: network.product, network }, picture({ scale, mix }));
    const folded = new Set<string>();
    for (const lane of movements.lanes.filter(({ shown }) => shown > 0.5)) lane.corridor.legs.forEach(({ points, along }, l) => {
      for (const side of [-0.5, 0.5]) {
        const edge = points.map(([x, y], i) => { const [dx, dy] = headingAt(points, i), off = ((offsetAt(lane.knots[l]!, along[i]!) + side * lane.width) * movements.perKbd) / scale; return [x - dy * off, y + dx * off, dx, dy] as const; });
        edge.forEach(([x, y, dx, dy], i) => { const [a, b] = edge[i - 1] ?? [x - dx, y - dy]; if ((x - a) * dx + (y - b) * dy <= 0) folded.add(lane.id); });
      }
    });
    expect([...folded]).toEqual([]);
  });

  it("keeps to the right, like traffic", () => {
    const lanes = [["P3", "P1"], ["P1", "P3"]].map(([from, to]) => ({ corridor: corridorOf(from!, to!, "pipeline", "JET"), room: 10, order: 0, knots: [] as number[][] }));
    arrange(lanes);
    for (const { knots } of lanes) expect(offsetAt(knots[0]!, 500)).toBeLessThan(0);
  });
});

describe("ships", () => {
  it.each(networks.map((n) => [nameOf(n), n] as const))("are as many as the volume calls for: %s", (_, network) => {
    const { movements: { lanes, perShip } } = modelOf({ product: network.product, network }), convoy = new Convoy();
    convoy.man(lanes, perShip, false);
    const count = (lane: Lane) => convoy.ships.filter((ship) => ship.lane === lane).length;
    for (const lane of lanes) expect(count(lane), lane.id).toBe(lane.corridor.bed === "land" ? 0 : Math.round((lane.volume ?? 0) / perShip));
    expect(lanes.filter(({ corridor }) => corridor.bed === "sea").reduce((sum, lane) => sum + count(lane), 0)).toBeLessThanOrEqual(SHIPS.most);
    // After an hour of sailing they are still as many, still in order, and never bunched up on their own lane.
    for (let i = 0; i < 300; i++) convoy.sail(68, 0.1);
    for (const lane of lanes) {
      const at = convoy.ships.filter((ship) => ship.lane === lane).map(({ km }) => km).sort((a, b) => a - b), even = lengthOf(lane) / at.length;
      for (let i = 1; i < at.length; i++) expect(at[i]! - at[i - 1]!, lane.id).toBeGreaterThan(even * 0.5 - 1);
    }
  });

  it("stand for 50,000 b/d each, and for more when a product fills the sea", () => {
    expect(shipsFor(24.9, 50)).toBe(0);
    expect(shipsFor(25, 50)).toBe(1);
    expect(shipsFor(130, 50)).toBe(3);
    expect(shipsFor(null, 50)).toBe(0);
    expect(shipAmount([300, 400])).toBe(50);
    expect(shipAmount(Array.from({ length: 20 }, () => 400))).toBe(150);
  });

  it("leave a port at the shore, and go before their lane fades at the edge of the map", () => {
    expect(grownAt(0, 500, [false, false])).toBe(0);
    expect(grownAt(30, 500, [false, false])).toBe(1);
    // A lane has lost two thirds of its strength 31 pixels before an open end.
    expect(grownAt(500, 31, [false, true])).toBeLessThan(0.1);
    expect(grownAt(31, 500, [true, false])).toBeLessThan(0.1);
    expect(grownAt(90, 90, [true, true])).toBe(1);
  });

  it("give each other room on shared water", () => {
    const { movements: { lanes } } = modelOf({ product: "DISTILLATE", network: networks[0]! }), convoy = new Convoy();
    convoy.man(lanes, 50, false);
    const mates = lanes.flatMap((a, i) => lanes.slice(i + 1).map((b) => ({ a, b, shared: sharedBy(a, b)! }))).filter(({ shared }) => shared);
    let close = 0, seen = 0;
    for (let i = 0; i < 400; i++) {
      convoy.sail(40, 0.1);
      const on = new Map(lanes.map((lane) => [lane, convoy.ships.filter((ship) => ship.lane === lane)]));
      for (const { a, b, shared } of mates) for (const one of on.get(a)!) for (const other of on.get(b)!) {
        const ours = one.km - shared.ours, theirs = other.km - shared.theirs;
        if (Math.min(ours, theirs) < 0 || Math.max(ours, theirs) > shared.wide) continue;
        seen++;
        if (Math.abs(ours - theirs) < 30) close++;
      }
    }
    expect(seen).toBeGreaterThan(500);
    expect(close / seen).toBeLessThan(0.03);
  });
});

describe("names and figures", () => {
  const flat = { texture: null!, heightAt: () => 0 };
  const cases = networks.flatMap((n) => (["home", "gulf"] as const).map((view) => [`${nameOf(n)}, ${view}`, n, view] as const));

  it.each(cases)("stand clear of the ribbons and of each other: %s", (_, network, view) => {
    const frame = picture();
    if (view === "gulf") frame.camera.jump(viewOf("gulf"));
    const { movements } = modelOf({ product: network.product, network }, { ...frame, scale: frame.camera.view.scale }), sea: Sea = { movements, carpet: flat };
    const now = { ...frame, scale: frame.camera.view.scale }, labels = exitLabels(now, sea, sightOf(`${view} ${nameOf(network)}`, now, sea));
    expect(labels.length).toBeGreaterThan(view === "home" ? 1 : 0);
    const rows = labels.map(({ x, y, lift = 0, text, detail }) => { const s = frame.camera.screenOf(x, y, 0); return { text, detail, x: s.x, y: s.y - lift }; });
    for (const { x, y } of rows) expect(x > 0 && x < 1920 && y > 0 && y < 1080).toBe(true);
    for (const a of rows) for (const b of rows) if (a !== b && Math.abs(a.x - b.x) < 20) expect(Math.abs(a.y - b.y), `${a.text} and ${b.text}`).toBeGreaterThan(13);
    // Every figure has its unit: on its own line, or at the head of its table.
    for (const { id, kind, text, detail } of labels) expect(detail ? /\skb\/d|no data/.test(detail) : kind === "note" ? /kb\/d|smaller/.test(text) : /\d|no data/.test(text), id).toBe(true);
  });

  it.each(cases)("keep clear of the large names, and hold on to their lane by a hairline: %s", (_, network, view) => {
    const frame = picture();
    if (view === "gulf") frame.camera.jump(viewOf("gulf"));
    const now = { ...frame, scale: frame.camera.view.scale }, { movements } = modelOf({ product: network.product, network }, now), sea: Sea = { movements, carpet: flat };
    const write = (names: Box[]) => exitLabels(now, sea, sightOf(`${view} ${nameOf(network)} ${names.length}`, now, sea, names)), at = ({ x, y }: { x: number; y: number }) => frame.camera.screenOf(x, y, 0);
    // Put a large name where each of ours would stand. All of them must find another place or go.
    const names = write([]).map((label) => { const { x, y } = at(label); return { x0: x - 60, x1: x + 60, y0: y - 20, y1: y + 20 }; }), labels = write(names);
    for (const label of labels) {
      const { x, y } = at(label);
      expect(names.some((n) => x > n.x0 && x < n.x1 && y - (label.lift ?? 0) > n.y0 && y - (label.lift ?? 0) < n.y1), label.text).toBe(false);
      if (!label.leader) continue;
      const [lx, ly] = label.leader, off = ([px, py]: readonly [number, number]) => Math.hypot(px - lx, py - ly) * now.scale;
      const here = movements.lanes.flatMap(({ corridor }) => corridor.legs).filter(({ points }) => Math.min(...points.map(off)) < 80);
      expect(here.length, label.text).toBeGreaterThan(0);
      // One of them at least is still clear to see here: it does not fade out yet.
      expect(Math.max(...here.map(({ points, open }) => Math.min(open[0] ? off(points[0]!) : 1e4, open[1] ? off(points.at(-1)!) : 1e4))), label.text).toBeGreaterThan(30);
    }
    expect(labels.length).toBeGreaterThan(0);
  });

  it.each(cases)("never draw a hairline through another name: %s", (_, network, view) => {
    const frame = picture();
    if (view === "gulf") frame.camera.jump(viewOf("gulf"));
    const now = { ...frame, scale: frame.camera.view.scale }, { movements } = modelOf({ product: network.product, network }, now), sea: Sea = { movements, carpet: flat };
    const labels = exitLabels(now, sea, sightOf(`lines ${view} ${nameOf(network)}`, now, sea));
    const rows = labels.map((label) => {
      const { x, y } = frame.camera.screenOf(label.x, label.y, 0), wide = Math.max(label.text.length, label.detail?.length ?? 0) * 5, x0 = label.align === "right" ? x - wide : x, y0 = y - (label.lift ?? 0) - 6;
      return { label, table: `${label.x} ${label.y}`, x0, y0, x1: x0 + wide, y1: y0 + (label.detail ? 24 : 12) };
    });
    for (const { label, table } of rows) {
      if (!label.leader) continue;
      const own = rows.filter((row) => row.table === table), whole = { x0: Math.min(...own.map((r) => r.x0)), y0: Math.min(...own.map((r) => r.y0)), x1: Math.max(...own.map((r) => r.x1)), y1: Math.max(...own.map((r) => r.y1)) };
      const tip = frame.camera.screenOf(label.leader[0], label.leader[1], 0), from = leaves(whole, [tip.x, tip.y])!;
      for (let t = 0; t <= 1; t += 0.05) {
        const x = from[0] + (tip.x - from[0]) * t, y = from[1] + (tip.y - from[1]) * t;
        expect(rows.filter((r) => r.table !== table && x > r.x0 && x < r.x1 && y > r.y0 && y < r.y1).map((r) => `${label.text} through ${r.label.text}`)).toEqual([]);
      }
    }
  });

  it("say which region trades where one market stands on the map twice", () => {
    const frame = picture(), [P3, P1] = ["P3", "P1"].map((region) => networks[0]!.edges.find(({ origin, destination }) => origin === region && destination === "TR:Northwest Europe")!);
    const edges = [P3!, P1 ?? { ...P3!, id: "P1>TR:Northwest Europe", origin: "P1", origin_name: "East Coast" }].map((edge) => ({ ...edge, volume: { ...edge.volume, value: 300 } }));
    const write = (list: Edge[]) => {
      const { movements } = modelOf({ product: "DISTILLATE", network: { ...networks[0]!, edges: list } }, frame), sea: Sea = { movements, carpet: flat };
      return exitLabels(frame, sea, sightOf(`twice ${list.length}`, frame, sea)).map(({ text }) => text).filter((text) => text.includes("Northwest Europe"));
    };
    expect(write(edges.slice(0, 1))).toEqual(["Northwest Europe"]);
    expect(write(edges).sort()).toEqual([expect.stringMatching(/Northwest Europe, from East Coast$/), expect.stringMatching(/Northwest Europe, from Gulf Coast$/)]);
  });

  it("write the ten largest volumes and the totals of the regions in Flows", () => {
    const frame = picture({ mix: { hex: 0, terminal: 0, fundamentals: 0, flows: 1 } }), { movements } = modelOf({ product: "DISTILLATE", network: networks[0]! }, frame), sea: Sea = { movements, carpet: flat };
    const labels = flowLabels(frame, sea, sightOf("flows", frame, sea)), values = labels.filter(({ kind }) => kind === "flow");
    expect(values.length).toBeGreaterThan(1);
    expect(values.length).toBeLessThanOrEqual(FIRST);
    for (const { text } of values) expect(text).toMatch(/kb\/d$/);
  });

  it("add up what is reported, and name what is missing instead of hiding the rest", () => {
    const q = (value: number | null) => ({ value }), node = { id: "P4", name: "Rocky Mountain", receipts: q(31.25), imports: q(4.25), shipments: q(24.8), exports: q(null) };
    const network = { ...networks[0]!, nodes: [node] } as unknown as Network, frame = picture({ mix: { hex: 0, terminal: 0, fundamentals: 0, flows: 1 } }), { movements } = modelOf({ product: network.product, network }, frame);
    expect(movements.totals("P4")).toEqual({ in: { known: 35.5, missing: [] }, out: { known: 24.8, missing: ["exports"] } });
    const sea: Sea = { movements, carpet: flat }, label = flowLabels(frame, sea, sightOf("a gap", frame, sea)).find(({ id }) => id === "total P4")!;
    expect([label.text, label.detail]).toEqual(["Rocky Mountain\n35.5", "kb/d in, 24.8 out\nexports not reported"]);
  });

  it("say on every card what is reported, and that the path is not", () => {
    for (const network of networks) {
      const { movements } = modelOf({ product: network.product, network });
      for (const lane of movements.lanes) {
        const { note, rows, period, source, evidence } = cardOf(lane, [lane], movements);
        expect(note).toContain(PATH_NOTE);
        expect(rows[0]!.value, lane.id).toMatch(lane.facts!.volume.value === null ? /^no data$/ : /\d\skb\/d$/);
        expect(rows.at(-1)).toEqual({ name: "Path drawn", value: lane.corridor.basis });
        expect([period, source, evidence]).not.toContain(undefined);
      }
    }
  });
});

describe("a trip in public sources", () => {
  const figure = (value: number, unit: string, more: object = {}) => ({ value, low: value, high: value, unit, data_class: "SCENARIO" as const, basis: "Assumption", dated: null, source: "EIA", ...more });
  const way = { mode: "pipeline" as const, name: "Pipeline", lines: ["Colonial Pipeline"], trip: null, cost: figure(2.34, "$/bbl", { low: 1.21, high: 3.52, dated: "September 2026" }), days: figure(15, "days", { low: 6.9, high: 24 }), capacity: null };

  it("gives cost, days and lines with their class, date and source, and says nothing about a capacity that nobody published", () => {
    const rows = tripOf(way, false);
    expect(rows.map(({ name }) => name)).toEqual(["Typical cost", "Typical time", "Pipelines on record"]);
    expect(rows[0]!.value).toMatch(/^2\.34\s\$\/bbl$/);
    expect(rows[0]!.detail).toMatch(/^Assumption, September 2026\. Between \S+ and \S+\. Source: EIA\.$/);
    expect(rows[1]!.value).toMatch(/^15(\.0)?\sdays$/);
  });
  it("names the kind of transport where a movement has several", () => expect(tripOf(way, true)[0]!.name).toBe("Typical cost, pipeline"));
});

describe("time", () => {
  const { months, month_of_week: monthOfWeek, movements: past } = playback, last = monthOfWeek.findLastIndex((m) => m !== null);

  it("gives every ribbon the volume of its month", () => {
    for (const week of [0, 40, 90, last]) {
      const { movements } = modelOf({ product: playback.product, playback: { data: playback, week } });
      for (const { id, values } of past) {
        const lane = movements.lanes.find((l) => l.id === id)!, value = values[monthOfWeek[week]!];
        expect(lane.volume, id).toBe(value ?? null);
        if (lane.volume !== null) expect(lane.width).toBe(value);
      }
      expect(movements.period).toBe(months[monthOfWeek[week]!]);
    }
  });

  it("glides from one month to the next", () => {
    const week = monthOfWeek.findIndex((m, i) => i > 0 && m !== monthOfWeek[i - 1]) - 1, values = months.map((_, i) => 100 + 10 * i);
    expect(volumeAt(values, monthOfWeek, week)).toBe(100 + 10 * monthOfWeek[week]!);
    expect(volumeAt(values, monthOfWeek, week + 0.5)).toBe(105 + 10 * monthOfWeek[week]!);
    expect(volumeAt(values, monthOfWeek, week + 1)).toBe(110 + 10 * monthOfWeek[week]!);
  });

  it("keeps the same lanes while time runs, so ribbons and ships follow them", () => {
    const { movements, inputs, draw } = modelOf({ product: playback.product, playback: { data: playback, week: 0 } }), first = [...movements.lanes], { version, drawn } = movements;
    inputs.set({ playback: { data: playback, week: 90 } });
    draw();
    expect(movements.version).toBe(version);
    expect(movements.drawn).toBeGreaterThan(drawn);
    movements.lanes.forEach((lane, i) => expect(lane).toBe(first[i]));
    for (const { id, values } of past) expect(first.find((lane) => lane.id === id)!.volume, id).toBe(values[monthOfWeek[90]!] ?? null);
    // Another product is another set, also where the ids are the same.
    inputs.set({ product: "GASOLINE", playback: null, network: networks.find(({ product }) => product === "GASOLINE")! });
    draw();
    expect(movements.version).toBeGreaterThan(version);
    for (const lane of movements.lanes) expect(first).not.toContain(lane);
  });

  it("takes another path when the main way of transport changes, also while no width does", () => {
    // The history knows the pair alone, so the month on the map decides. By ship the way to the West Coast has two legs, by pipeline one.
    const by = (mode: Edge["mode"]): Network => ({ ...networks[0]!, edges: networks[0]!.edges.map((e) => (e.id === "P3>P5:pipeline" ? { ...e, mode } : e)) });
    const { movements, inputs, draw } = modelOf({ product: playback.product, playback: { data: playback, week: 90 }, network: by("marine") }), { version } = movements;
    const lane = movements.lanes.find(({ id }) => id === "P3>P5")!;
    expect(lane.corridor.legs.length).toBe(2);
    inputs.set({ network: by("pipeline") });
    draw();
    expect(movements.version).toBeGreaterThan(version);
    expect(lane.corridor.legs.length).toBe(1);
    for (const { id, knots, corridor } of movements.lanes) expect(knots.length, id).toBe(corridor.legs.length);
  });

  it("shows an empty outline for weeks whose month is not published yet", () => {
    const { movements } = modelOf({ product: playback.product, playback: { data: playback, week: monthOfWeek.length - 1 } });
    expect(monthOfWeek.at(-1)).toBeNull();
    expect(movements.lanes.every(({ volume, blank }) => volume === null && blank === 1)).toBe(true);
    expect(movements.period).toBeNull();
  });

  it("does not fill the map with outlines while a month is missing, not even in Flows or for one region", () => {
    const flows = picture({ mix: { hex: 0, terminal: 0, fundamentals: 0, flows: 1 } }), week = monthOfWeek.length - 1;
    for (const chosen of [{}, { region: "P1" }]) {
      const { movements } = modelOf({ product: playback.product, playback: { data: playback, week }, ...chosen }, flows), shown = movements.lanes.filter((lane) => lane.shown > 0);
      expect(shown.length).toBe(FIRST);
      // The same ribbons as in the months before.
      for (const { rank } of shown) expect(rank).toBeLessThan(FIRST);
    }
  });
});

describe("attention", () => {
  it("dims what does not touch the chosen region or movement", () => {
    const { movements, inputs, draw } = modelOf({ product: "DISTILLATE", network: networks[0]!, region: "P1B" });
    for (const { origin, destination, tone } of movements.lanes) expect(tone).toBe(origin === "P1" || destination === "P1" ? 1.4 : 0.2);
    inputs.set({ selected: { kind: "flow", id: "P3>P1:pipeline" } });
    draw();
    expect(movements.lanes.filter(({ tone }) => tone === 2).map(({ id }) => id)).toEqual(["P3>P1:pipeline"]);
    expect(movements.lanes.filter(({ tone }) => tone === 0.2).length).toBe(movements.lanes.length - 1);
  });

  it("lights the ribbon under the pointer, or under a ship, and moves no name for it", () => {
    const { movements, draw, pointAt } = modelOf({ product: "DISTILLATE", network: networks[0]! }), lit = () => draw().lanes.filter((lane) => lane.lit > 0).map(({ id }) => id), { placed } = movements;
    expect(lit()).toEqual([]);
    expect(pointAt("flows", "P3>P1:pipeline")).toBe(1);
    expect(lit()).toEqual(["P3>P1:pipeline"]);
    // The same thing again asks for nothing.
    expect(pointAt("flows", "P3>P1:pipeline")).toBe(0);
    expect(pointAt("tankers", "P3>TR:Northwest Europe")).toBe(1);
    expect(lit()).toEqual(["P3>TR:Northwest Europe"]);
    // A route of another layer is not one of these movements.
    pointAt("sourcing", "P3>P1:pipeline");
    expect(lit()).toEqual([]);
    expect(movements.placed).toBe(placed);
    for (const { tone } of movements.lanes) expect(tone).toBe(1);
  });

  it.each(["home", "gulf", "rockies"] as const)("finds the ribbon under the pointer, and nothing far from all of them: %s", (view) => {
    const { camera, ...frame } = picture();
    if (view !== "home") camera.jump(viewOf(view));
    const now = { ...frame, camera, scale: camera.view.scale }, { movements } = modelOf({ product: "DISTILLATE", network: networks[0]! }, now), sea: Sea = { movements, carpet: { texture: null!, heightAt: () => 0 } };
    const layers = (["flows", "trade"] as const).map((id) => new RibbonLayer(id, sea, () => [])), places = [...sightOf(`pointer ${view}`, now, sea).seen];
    for (const layer of layers) layer.update(now);
    const pick = (x: number, y: number) => layers.flatMap((layer) => layer.pick(x, y, now) ?? []);
    let right = 0, all = 0;
    for (const [lane, seen] of places) for (const { sx, sy } of seen) {
      const hits = pick(sx, sy);
      // The places are samples of a bend, so the middle of a hairline may lie a pixel or two beside the drawn one.
      expect(Math.min(...hits.map(({ distance }) => distance)), lane.id).toBeLessThan(6);
      all++;
      if (hits.some(({ id }) => id === lane.edge)) right++;
    }
    expect(all).toBeGreaterThan(100);
    expect(right / all).toBeGreaterThan(0.95);
    for (let y = 20; y < 1080; y += 60) for (let x = 20; x < 1920; x += 60) {
      const least = Math.min(...places.flatMap(([lane, seen]) => seen.map(({ sx, sy }) => Math.hypot(sx - x, sy - y) - (lane.width * movements.perKbd) / 2)));
      if (least > 60) expect(pick(x, y), `${x}, ${y}`).toEqual([]);
    }
    for (const layer of layers) layer.dispose();
  });

  it("lets the map rest when nothing changes, also without any movement", () => {
    for (const patch of [{ product: "DISTILLATE", network: networks[0]! }, { product: "DISTILLATE" }]) {
      const { movements, draw } = modelOf(patch, picture({ animate: true })), counts = () => [movements.drawn, movements.placed, movements.version];
      for (let i = 0; i < 200; i++) draw();
      const before = counts();
      draw();
      expect(movements.isMoving).toBe(false);
      expect(counts()).toEqual(before);
    }
  });

  it("draws nothing but the changes when a screen asks for that, the largest one always as wide", () => {
    const movements = { "P3>P1:pipeline": { base: 760, scenario: 753 }, "TR:Eastern Canada>P1": { base: null, scenario: 14 } }, own = { name: "Trial", word: "Cheapest", alone: true, outages: {}, stocks: {}, limits: [], movements };
    const { movements: small } = modelOf({ product: "DISTILLATE", region: "P5", network: networks[0]!, scenario: own }), shown = small.lanes.filter((l) => l.shown > 0.5);
    expect(shown.map((l) => [l.edge, l.width, l.change?.word])).toEqual([["P3>P1:pipeline", 7, "Cheapest"], ["TR:Eastern Canada>P1", 14, "Cheapest"]]);
    // A region that the reader chose elsewhere dims none of them.
    expect(shown.every((l) => l.tone === 1)).toBe(true);
    const { movements: large } = modelOf({ product: "DISTILLATE", network: networks[0]!, scenario: { ...own, movements: { "P3>P1:pipeline": { base: 760, scenario: 460 } } } });
    expect(300 * large.perKbd).toBeCloseTo(14 * small.perKbd, 6);
  });

  it("draws the change of a scenario beside the observed ribbon", () => {
    const scenario = { name: "Trial", outages: {}, stocks: {}, limits: [], movements: { "P3>P1:pipeline": { base: 760, scenario: 640 } } };
    const { movements } = modelOf({ product: "DISTILLATE", network: networks[0]!, scenario }), [seen, change] = ["P3>P1:pipeline", "P3>P1:pipeline scenario"].map((id) => movements.lanes.find((l) => l.id === id)!);
    expect(change!.evidence).toBe("estimated");
    expect(change!.width).toBe(120);
    expect(seen!.volume).toBe(networks[0]!.edges.find(({ id }) => id === "P3>P1:pipeline")!.volume.value);
    expect(Math.abs(offsetAt(seen!.knots[0]!, 800) - offsetAt(change!.knots[0]!, 800))).toBeGreaterThanOrEqual((seen!.width + change!.width) / 2);
    // The change is an average over the shock, so the card names its days when it knows them.
    const said = (given: ScenarioImpact) => { const { movements: m } = modelOf({ product: "DISTILLATE", network: networks[0]!, scenario: given }), own = m.lanes.filter((l) => l.edge === "P3>P1:pipeline"); return cardOf(own.find((l) => !l.change)!, own, m).rows.find((r) => r.name === "With the scenario")!.detail; };
    expect([said(scenario), said({ ...scenario, during: ["2027-01-01", "2027-01-14"] })]).toEqual(["\u2212120 kb/d. Estimated by the scenario model, not observed.", "\u2212120 kb/d on average, 1 to 14 Jan. Estimated by the scenario model, not observed."]);
  });

  it("never calls the figures of a scenario a report of EIA", () => {
    const scenario: ScenarioImpact = { name: "Trial", outages: {}, stocks: {}, limits: [], during: ["2027-01-01", "2027-01-14"], movements: { "P3>P1": { base: 2157.4, scenario: 2132.1 }, "P4>P1": { base: null, scenario: 12 } } };
    const { movements } = modelOf({ product: "DISTILLATE", network: networks[0]!, scenario }), card = (id: string) => { const own = movements.lanes.filter((l) => l.edge === id); return cardOf(own[0]!, own, movements); }, { rows, note, period, source, subtitle, evidence } = card("P3>P1");
    expect(rows.slice(0, 2).map((r) => [r.name, r.value.replace(/\u00a0/g, " ")])).toEqual([["Baseline", "2,157 kb/d"], ["With the scenario", "2,132 kb/d"]]);
    // The scenario counts every way of transport between the two regions, and its days are not the month of the reported volumes.
    expect([subtitle, period, source, evidence]).toEqual(["All ways of transport together", "1 to 14 Jan 2027", "BARREL scenario model, from EIA data", "estimated"]);
    expect(note).not.toMatch(/reported/);
    expect(card("P4>P1").rows[0]).toMatchObject({ name: "Baseline", value: "no movement" });
    // The observed ribbon beside it keeps its report.
    expect(card("P3>P1:pipeline")).toMatchObject({ note: PATH_NOTE, evidence: "observed", source: movements.source });
  });

  it("uses a gap between ribbons that every product can afford", () => expect(WIDTH.gap).toBeGreaterThan(0.5));
});

describe("the end", () => {
  it("leaves no listener behind when the last of the three layers goes", async ({ skip }) => {
    if (!readData("geo/hex/manifest.json")) return skip();
    serveData();
    const inputs = new Inputs(), listen = inputs.on.bind(inputs), engine = { stats: { frames: 0 }, labels: null, invalidate() {}, on: () => held() };
    let open = 0;
    const held = (stop = () => {}) => { open++; return () => { open--; stop(); }; };
    inputs.on = (key, run) => held(listen(key, run));
    const layers = await createMovement({ engine: engine as unknown as MapEngine, world: await loadWorld(), inputs });
    expect(open).toBeGreaterThan(0);
    const before = open;
    for (const layer of layers) { expect(open).toBe(before); layer.dispose(); }
    expect(open).toBe(0);
  });
});

describe("quick hands", () => {
  it("draw every ribbon whole while product, month and way of transport change with each picture", async ({ skip }) => {
    if (!readData("geo/hex/manifest.json")) return skip();
    serveData();
    const inputs = new Inputs(), engine = { stats: { frames: 0 }, labels: null, invalidate() {}, on: () => () => {}, get: () => undefined }, frame = picture({ animate: true });
    const layers = (await createMovement({ engine: engine as unknown as MapEngine, world: await loadWorld(), inputs })).filter((layer) => layer instanceof RibbonLayer);
    const by = (mode: Edge["mode"]): Network => ({ ...networks[0]!, edges: networks[0]!.edges.map((e) => (e.id === "P3>P5:pipeline" ? { ...e, mode } : e)) });
    const turns: Parameters<Inputs["set"]>[0][] = [
      ...networks.map((network) => ({ product: network.product, network, playback: null })), { network: null, playback: null },
      ...(["marine", "pipeline"] as const).map((mode, i) => ({ product: playback.product, network: by(mode), playback: { data: playback, week: 90 - 78 * i } })),
    ];
    expect(layers).toHaveLength(2);
    for (let i = 0; i < 8 * turns.length; i++) {
      inputs.set(turns[(i * 5 + Math.floor(i / turns.length)) % turns.length]!);
      engine.stats.frames++;
      for (const layer of layers) expect(() => layer.update(frame), `change ${i} on ${layer.id}`).not.toThrow();
    }
    for (const layer of layers) layer.dispose();
  });
});

describe("budget", () => {
  const cases = [...networks.map((network) => [nameOf(network), { product: network.product, network }] as const), ["ten years of history", { product: playback.product, playback: { data: playback, week: 0 } }] as const];

  // The task allows 160,000 triangles for ribbons, their shadows and the ships together. Sixty ships need about 40,000.
  it.each(cases)("draws ribbons and shadows with few triangles: %s", (_, patch) => {
    const ribbons = new Ribbons({ texture: null!, heightAt: () => 0 });
    ribbons.set(modelOf(patch).movements.lanes.flatMap(({ corridor }) => corridor.legs.map((leg) => ({ leg, isAtSea: corridor.bed === "sea" }))));
    expect(ribbons.object.children.reduce((sum, mesh) => sum + (mesh as Mesh).geometry.index!.count / 3, 0)).toBeLessThan(90_000);
    ribbons.dispose();
  });
});
