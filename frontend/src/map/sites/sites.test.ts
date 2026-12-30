import { beforeAll, describe, expect, it, vi } from "vitest";
import { SCALE_RANGE } from "../engine/camera";
import { FROM } from "../engine/detail";
import { EXTENT, project, type XY } from "../engine/geo";
import { loadWorld, type World } from "../engine/world";
import plants from "../refineries/plants.fixture.json";
import { Stands } from "../refineries/stands";
import { datesIn, editionsOf, serveData } from "./disk";
import { load, pointOf } from "./files";
import { underPlants } from "./index";
import { brief, siteName } from "./names";
import { arrange, SOLID, type Place, type Taken } from "./order";
import { biofuelGroups, platformGroups, railGroups } from "./others";
import { solidStand, type Site } from "./points";
import { LARGE_PORT, portGroups } from "./ports";
import { loadRivers, type Rivers } from "./rivers";
import { farmSize } from "./tanks";
import { joinTerminals, terminalGroups } from "./terminals";

// These tests read every site in the public files. On a busy computer that takes a while.
vi.setConfig({ testTimeout: 60_000 });
const MOST = SCALE_RANGE[1];
let world: World, rivers: Rivers, taken: Taken, places: Map<string, Place[]>;
/** Every site with its place, in the pose that the floor chose for it. */
let all: { layer: string; site: Site; pose: Site; from: number }[];
const sites = new Map<string, Site[]>();

beforeAll(async () => {
  serveData();
  world = await loadWorld();
  rivers = await loadRivers(world);
  taken = underPlants(new Stands(plants.refineries as never[], world));
  const groups = { platforms: platformGroups(world), ports: portGroups(world), terminals: terminalGroups(world), rail: railGroups(world), biofuels: biofuelGroups(world) };
  for (const [id, list] of Object.entries(groups)) sites.set(id, (await Promise.all(list.map((g) => g.read()))).flat());
  places = arrange(new Map([...sites].map(([id, list]) => [id, list.map(solidStand)])), MOST, SOLID, taken);
  all = [...sites].flatMap(([layer, list]) => list.map((site, i) => {
    const { from, other } = places.get(layer)![i]!;
    return { layer, site, from, pose: other ? { ...site, ...other, from: site.from } : site };
  }));
}, 60_000);

const isWet = (x: number, y: number) => { const b = world.fine.at(x, y), a = world.coarse.at(x, y); return b >= 0 ? world.fine.isWater(b) : a < 0 || world.coarse.isWater(a); };
/** The middle of a site at a scale, and half its width, in km. */
const at = ({ x, y, shift = [0, 0], size }: Site, scale: number) => { const h = SOLID.km(1, scale); return { x: x + shift[0] * h, y: y + shift[1] * h, half: size * h }; };
/** Where the water side of a port or dock looks. */
const front = ({ turn = 0 }: Site) => [Math.sin(turn), -Math.cos(turn)] as const;
/** Its place is a point on the bank of a river. */
const isAtRiver = ({ x, y }: Site) => { const bank = rivers.bank(x, y, 2); return bank !== null && Math.hypot(bank.x - x, bank.y - y) < 0.3; };

describe("sites", () => {
  it("are read from every file", () => {
    expect(Object.fromEntries([...sites].map(([id, list]) => [id, new Set(list.map((s) => s.id)).size]))).toEqual({ platforms: 543, ports: 1305, terminals: 1620, rail: 94, biofuels: 253 });
  });

  it("lie inside the drawn world", () => {
    const isInside = ([x, y]: XY) => x > EXTENT.x0 && x < EXTENT.x1 && y > EXTENT.y0 && y < EXTENT.y1;
    expect(all.filter(({ site }) => !isInside([site.x, site.y]) || (site.real && !isInside(site.real))).map(({ site }) => site.name)).toEqual([]);
  });

  it("stand on land, and platforms on water", () => {
    const bad: string[] = [];
    for (const { layer, pose, from } of all) {
      if (!Number.isFinite(from) || layer === "ports") continue;
      for (const scale of [Math.max(from, 3), 8, 20, MOST]) if (scale >= from) { const { x, y } = at(pose, scale); if (isWet(x, y) !== (layer === "platforms")) bad.push(`${pose.name} at ${scale}`); }
      // Before that the reader sees the large hexagons, and close to the coast they show land where the small ones show sea.
      if (layer === "platforms" && from < FROM.closeUp && !world.coarse.isWater(Math.max(world.coarse.at(pose.x, pose.y), 0)) && world.coarse.at(pose.x, pose.y) >= 0) bad.push(`${pose.name} on a large hexagon`);
    }
    expect(bad).toEqual([]);
  });

  it("keep off the rivers from close up, apart from a few in narrow places", () => {
    const bad: string[] = [], large: string[] = [];
    let count = 0;
    for (const { layer, pose, from } of all) {
      if (!Number.isFinite(from) || !["terminals", "rail", "biofuels"].includes(layer)) continue;
      count++;
      const crossed = [3.2, 6, 12, 25].filter((s) => { const { x, y, half } = at(pose, s); return s >= from && !rivers.isClear(x, y, 0.9 * half); });
      if (crossed.length) bad.push(pose.name);
      // LOOP and St. James lie between a river and a lake. A reader looks at such farms first.
      if (pose.size >= farmSize(1e6) && crossed.some((s) => s > 5)) large.push(pose.name);
    }
    expect(bad.length / count, bad.join(", ")).toBeLessThan(0.02);
    expect(large).toEqual([]);
  });

  it("do not hang over the water with their corners, apart from a few on narrow land", () => {
    const bad: string[] = [];
    let count = 0;
    for (const { layer, pose, from } of all) {
      if (!Number.isFinite(from) || !["terminals", "rail"].includes(layer)) continue;
      count++;
      const isWetSomewhere = [3.2, 6, 12, 25].filter((s) => s >= from).some((scale) => {
        const { x, y, half } = at(pose, scale), c = Math.cos(pose.turn ?? 0) * half, s = Math.sin(pose.turn ?? 0) * half;
        return ([[-0.6, -0.45], [0.6, -0.45], [0.6, 0.45], [-0.6, 0.45]] as const).some(([cx, cy]) => isWet(x + cx * c - cy * s, y + cx * s + cy * c));
      });
      if (isWetSomewhere) bad.push(pose.name);
    }
    expect(bad.length / count, bad.join(", ")).toBeLessThan(0.02);
  });

  /** Share of docks in odd places: where two rivers meet, or in a bend with water on both sides. */
  const FEW = 0.01;

  it("have water in front of every port and dock at the sea or a lake", () => {
    const shores = all.filter(({ layer, pose, from }) => layer === "ports" && Number.isFinite(from) && pose.shift && pose.follows === undefined && pose.x !== pose.real![0] && !isAtRiver(pose));
    expect(shores.length).toBeGreaterThan(400);
    const bad: string[] = [];
    for (const { pose } of shores) {
      const [dx, dy] = front(pose), level = pose.to && pose.to <= 2.8 ? world.coarse : world.fine, wet = (km: number) => { const i = level.at(pose.x + dx * km, pose.y + dy * km); return i < 0 || level.isWater(i); };
      if (wet(-1.2) || !wet(1.2)) bad.push(pose.name);
    }
    expect(bad.length / shores.length, bad.join(", ")).toBeLessThan(FEW);
  });

  it("stand on the bank of a river that runs close by, and look at it", () => {
    const banks = all.filter(({ layer, pose, from }) => layer === "ports" && Number.isFinite(from) && isAtRiver(pose));
    expect(banks.length).toBeGreaterThan(250);
    const bad = banks.filter(({ pose }) => { const [dx, dy] = front(pose); return [0.1, 0.2, 0.4, 0.8].every((km) => rivers.isClear(pose.x + dx * km, pose.y + dy * km, 0)) || !rivers.isClear(pose.x - dx * 0.3, pose.y - dy * 0.3, 0); }).map(({ pose }) => pose.name);
    expect(bad.length / banks.length, bad.join(", ")).toBeLessThan(FEW);
    for (const id of ["new-orleans", "south-louisiana", "greater-baton-rouge", "plaquemines", "memphis", "st-louis", "cincinnati"]) {
      const poses = all.filter(({ site, from }) => site.id === id && site.kind === "port" && from <= 11 && 11 < (site.to ?? Infinity));
      expect(poses.some(({ pose }) => isAtRiver(pose)), id).toBe(true);
      expect(Math.max(...poses.map(({ pose }) => Math.hypot(pose.x - pose.real![0], pose.y - pose.real![1]))), id).toBeLessThan(24);
    }
    // These belong to the sea, although a river of the map ends not far away.
    for (const id of ["port-freeport", "brownsville", "houston"]) expect(all.some(({ site, pose }) => site.id === id && isAtRiver(pose)), id).toBe(false);
  });

  it("leave no jetty lying on dry land", () => {
    const jetties = all.filter(({ layer, pose, from }) => layer === "ports" && Number.isFinite(from) && pose.parts.some((p) => p.model === "jetty" && (p.between?.[0] ?? 0) < 1e6));
    const bad = jetties.filter(({ pose }) => !isAtRiver(pose) && ![0.5, 2, 4].some((km) => { const [dx, dy] = front(pose); return [world.coarse, world.fine].some((level) => { const i = level.at(pose.x + dx * km, pose.y + dy * km); return i < 0 || level.isWater(i); }); })).map(({ pose }) => pose.name);
    expect(bad.length / jetties.length, bad.join(", ")).toBeLessThan(FEW);
  });

  it("keep ports out of open water, on the hexagons that the reader sees at that scale", () => {
    const afloat = all.filter(({ layer, pose, from }) => {
      if (layer !== "ports" || !Number.isFinite(from) || pose.parts.some((p) => p.model === "jetty" && (p.between?.[0] ?? 0) < 1e6)) return false;
      const { x, y } = at(pose, from), level = from < FROM.closeUp ? world.coarse : world.fine, i = level.at(x, y);
      return i < 0 || level.isWater(i);
    });
    expect(afloat.map(({ pose }) => pose.name)).toEqual([]);
  });

  it("have their own place for each range of scales", () => {
    const keys = all.map(({ site }) => `${site.kind}/${site.id}/${site.from}`), twice = keys.filter((k, i) => keys.indexOf(k) !== i);
    expect(twice).toEqual([]);
    // A scenario names a port by its id, so two ports of the same name must differ.
    const ids = new Set(sites.get("ports")!.map((s) => s.id));
    for (const id of ["houston", "long-beach", "portland-or", "portland-me", "wilmington-de", "wilmington-nc"]) expect(ids.has(id), id).toBe(true);
  });
});

describe("order on the ground", () => {
  // These are the scales at which the floors look for free ground.
  const SCALES = Array.from({ length: 28 }, (_, i) => MOST / 2 ** (i / 4));
  const shownAt = (scale: number) => all.filter(({ from, site }) => from <= scale && scale < (site.to ?? Infinity)).map(({ pose, site }) => ({ name: pose.name, isSmall: !site.others, ...at(pose, scale) }));

  it("never lets one site stand in another", () => {
    const bad: string[] = [];
    for (const scale of SCALES) {
      const shown = shownAt(scale).sort((a, b) => a.x - b.x), widest = Math.max(...shown.map((s) => s.half));
      shown.forEach((a, i) => { for (let k = i + 1; k < shown.length && shown[k]!.x - a.x < a.half + widest; k++) { const b = shown[k]!; if (Math.hypot(a.x - b.x, a.y - b.y) < 0.855 * (a.half + b.half)) bad.push(`${a.name} in ${b.name} at ${scale.toFixed(2)}`); } });
    }
    expect(bad).toEqual([]);
  });

  it("never lets a site stand in a refinery, nor a small one under the name of a refinery", () => {
    const bad: string[] = [];
    for (const scale of SCALES) {
      const circles = taken(scale);
      for (const s of shownAt(scale)) for (const c of circles) if ((s.isSmall || !c.soft) && Math.hypot(c.x - s.x, c.y - s.y) < 0.855 * (c.half + s.half)) bad.push(`${s.name} at ${scale.toFixed(2)}`);
    }
    expect(bad).toEqual([]);
  });

  it("finds room for everything that matters", () => {
    const lost = all.filter(({ from }) => !Number.isFinite(from)), names = (test: (s: Site) => boolean) => [...new Set(lost.filter(({ site }) => test(site)).map(({ site }) => site.name))];
    expect(names((s) => s.kind === "terminal" && s.weight >= 1e6 / 100 * 5)).toEqual([]);
    expect(names((s) => s.kind === "rail")).toEqual([]);
    // Each large port stands on the map of the whole country or soon after, and from then on at every scale.
    const large = all.filter(({ site }) => site.kind === "port" && site.weight >= LARGE_PORT * 1000);
    for (const id of new Set(large.map(({ site }) => site.id))) {
      const poses = large.filter(({ site }) => site.id === id);
      for (const scale of [1, 2.2, 5, 11, 30]) expect(poses.some(({ from, site }) => from <= scale * 1.4 && scale < (site.to ?? Infinity)), `${id} at ${scale}`).toBe(true);
    }
  });

  it("shows all four sites of the Strategic Petroleum Reserve in the view of the Gulf coast and closer", () => {
    for (const name of ["Bryan Mound", "West Hackberry", "Big Hill", "Bayou Choctaw"]) {
      const poses = all.filter(({ site }) => site.name === name);
      for (const scale of [1.25, 2, 2.6, 4, 11]) expect(poses.some(({ from, site }) => from <= scale && scale < (site.to ?? Infinity)), `${name} at ${scale}`).toBe(true);
    }
  });

  it("moves no site farther than a few of its widths", () => {
    expect(all.filter(({ site, pose }) => site.kind !== "port" && Math.hypot(...(pose.shift ?? [0, 0])) > 3.21).map(({ site }) => site.name)).toEqual([]);
  });
});

describe("terminals", () => {
  it("that two lists give appear once, and keep one capacity", async () => {
    const products = await load("productTerminals"), crude = await load("crudeTerminals"), joined = joinTerminals(products, crude);
    expect(joined.length).toBeLessThan(products.length + crude.length);
    expect(joined.length).toBeGreaterThan(products.length + crude.length - 60);
    const both = joined.filter((t) => t.crude && t.product);
    expect(both.length).toBeGreaterThan(10);
    for (const t of both) expect(crude.some((f) => f.properties.capacity_bbl === t.bbl && Math.hypot(...project(...(pointOf(f) as [number, number])).map((v, i) => v - [t.x, t.y][i]!)) < 1e-6), t.name).toBe(true);
  });

  it("never carry the name of a refinery without saying that they are a terminal", () => {
    const refineries = new Set(plants.refineries.map((r) => r.name).filter((name) => !/\bTerminals?\b/.test(name)));
    expect([...new Set(sites.get("terminals")!.map((s) => s.name).filter((name) => refineries.has(name)))]).toEqual([]);
  });

  it("never stand twice under an old and a new name, and never hide a neighbour", async () => {
    const joined = joinTerminals(await load("productTerminals"), await load("crudeTerminals")), of = (name: RegExp) => joined.filter((t) => name.test(`${t.name} ${t.operator}`)).map((t) => siteName(t.name, t.operator)).sort();
    expect(of(/Kapolei/)).toEqual(["Island Energy Services Kapolei Refinery"]);
    expect(of(/East Hynes/)).toEqual(["Andeavor East Hynes"]);
    expect(of(/Westville|Eagle Point/)).toEqual(["Sunoco Eagle Point Terminal"]);
    expect(of(/Vopak/)).toEqual(expect.arrayContaining(["Vopak Long Beach", "Vopak Wilmington"]));
  });
});

describe("words", () => {
  it("are clean", () => {
    const bad = [...new Set(all.map(({ site }) => site.name))].filter((s) => /\s{2}|^\s|\s$|\s[,.;)]|\(\s|undefined|null|NaN/.test(s) || !s);
    expect(bad).toEqual([]);
  });

  it("are short on the map", () => {
    expect(all.map(({ site }) => brief(site.name)).filter((name) => name.length > 45)).toEqual([]);
    expect(brief("Tosco Refining Co., San Francisco Area Refinery at Avon, Barge Wharf")).toBe("Tosco Refining");
    expect(brief("Brownsville Navigation District, Oil Dock No. 5 Trans Montaigne Terminals")).toBe("Brownsville Navigation District");
    expect(brief("Kinder Morgan Liquids Terminal Carteret Dock No. 1 North Berth")).toBe("Kinder Morgan Liquids Terminal Carteret\u2026");
    expect(brief("Magellan Cushing")).toBe("Magellan Cushing");
  });

  it("give every card a period that reads well behind another word, a source and a value in each row", () => {
    const bad = all.filter(({ site }) => {
      const card = site.card([]);
      // The box of facts writes "Observed, " before the period and lowers its first letter, so a month may not come first.
      return !card.period || /^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/.test(card.period) || !card.source || !card.evidence || card.rows.some((row) => !row.value) || /undefined|NaN|null|\[object/.test(JSON.stringify(card));
    });
    expect(bad.map(({ site }) => site.name)).toEqual([]);
  });

  it("name an edition that the list of sources has", () => {
    const files: Record<string, string[]> = {
      platforms: ["offshore_platforms"], ports: ["principal_ports", "petroleum_docks"], terminals: ["product_terminals", "crude_terminals", "spr_sites"],
      rail: ["crude_rail_terminals"], biofuels: ["ethanol_plants", "biodiesel_plants", "renewable_diesel_plants"],
    };
    const old = [...sites].flatMap(([layer, list]) => {
      const known = editionsOf(...files[layer]!), periods = new Set(list.map((site) => site.card([]).period!));
      return [...periods].filter((period) => !datesIn(period).length || !datesIn(period).every((date) => known.includes(date))).map((period) => `${layer}: ${period}`);
    });
    expect(old).toEqual([]);
  });

  it("say no data where a list gives nothing, and never zero", () => {
    const unknown = all.filter(({ site }) => site.kind === "terminal" && !site.detail);
    expect(unknown.length).toBeGreaterThan(500);
    expect(unknown.filter(({ site }) => site.card([]).rows[0]!.value !== "no data" || site.amount !== "capacity: no data")).toEqual([]);
    const silent = all.filter(({ site }) => (site.kind === "rail" || site.kind === "platform") && !site.card([]).rows.some((r) => r.value === "no data"));
    expect(silent.map(({ site }) => site.name)).toEqual([]);
  });

  it("name what else lies in the same place", () => {
    const [first, ...rest] = sites.get("terminals")!, card = first!.card(rest.slice(0, 6));
    expect(card.rows.at(-1)).toMatchObject({ name: "Also here", value: "6 more" });
    expect(card.rows.at(-1)!.detail).toMatch(/ and 2 others$/);
  });
});
