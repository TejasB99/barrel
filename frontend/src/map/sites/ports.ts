import { FROM, unitKm } from "../engine/detail";
import { EXTENT, project, SEA_Z, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import type { Card, Ground } from "../engine/types";
import type { Level, World } from "../engine/world";
import { aside, type Land } from "./aside";
import { linesOf, load, pointOf, type DockFields, type Feature, type PortFields } from "./files";
import { clean, portName, whole } from "./names";
import { alsoHere, dice, paced, slug, type Pose, type Site, type SiteGroup, type SitePart } from "./points";
import { Courses, loadRivers, type Bank } from "./rivers";
import { facing, shoreAt, shoresNear, wetAt, type Shore } from "./shore";

/**
 * Ports that matter for petroleum, and the single docks that handle it.
 *
 * The Army Corps gives all cargo by port, and petroleum only by stretch of water. So the petroleum of a port is at most the
 * smaller of the two figures. The map uses that for size and order, and the card gives both figures as published.
 */

const CORPS = "U.S. Army Corps of Engineers";
const tons = (mst: number) => `${mst >= 100 ? whole(mst) : mst.toFixed(1)} million short tons`;

export const petroleumOf = (p: PortFields) => Math.min(p.total_mst, p.petroleum_channel_mst ?? 0);
/** Ports with this many million tons of petroleum show on the map of the whole country. */
export const LARGE_PORT = 10;

/** Ground on the land side and on the water side of a shore. */
function sides(world: World, { x, y, dx, dy }: Shore, km: number): { land: Ground; sea: Ground } {
  return { land: world.ground(x - dx * km, y - dy * km), sea: world.ground(x + dx * km, y + dy * km) };
}

/** Where the water begins in the plan below, measured from the middle of the site. */
const EDGE = 0.2;
/** A paved quay with sheds and a crane, tanks behind it, and jetties for tankers where there is open water. The parts are the same in every pose of a port, so without open water the jetties are only hidden. */
function harbour(id: string, size: number, sea: Ground | null): SitePart[] {
  const roll = dice(id), tanks = size > 0.4 ? 5 : size > 0.3 ? 4 : 3, step = 1.24 / tanks, quarter = () => (Math.floor(roll() * 4) * Math.PI) / 2;
  const parts: SitePart[] = [{ model: "quay", x: 0, y: 0.04, size: 0.63, beacon: true }];
  for (let i = 0; i < tanks; i++) parts.push({ model: roll() < 0.6 ? "tank" : "coneTank", x: -0.62 + step * (i + 0.5), y: 0.28 + (step * 0.98) / 2, size: (step * (0.42 + 0.06 * roll())) / 0.7, turn: quarter(), fill: 0.4 + 0.5 * roll() });
  const berths = size > 0.4 ? [-0.46, 0.46] : [roll() < 0.5 ? -0.3 : 0.3];
  for (const x of berths) parts.push({ model: "jetty", x, y: -EDGE - 0.27, size: 0.44, ...(sea ? { ground: sea, between: [0, 1e9] } : { between: [1e9, 1e9] }) });
  return parts;
}

/**
 * Ranges of the scale in which a port at the sea keeps one place. From far away the coast follows the large hexagons, and
 * close up the small ones. Refineries cover much of a coast from far away, so in each range the port moves only as far
 * along the shore as it must, and closer to its real place.
 */
const FAR = [0, 0.6, 1.2, FROM.closeUp], NEAR = [FROM.closeUp, 6, 14, Infinity];
/**
 * Farthest a port looks for its shore, in km, on large and on small hexagons. The map draws no narrow bays or ship channels,
 * so a sea port such as Houston, deep in its bay, stands where its ships come in from the sea.
 */
const COAST = { coastal: [55, 20], internal: [26, 9] } as const;
/** A port or dock this close to a river of the map, in km, belongs to it: New Orleans and Memphis do. Freeport and Brownsville, a little farther from theirs, belong to the sea. */
const RIVER = 4;
/** Ground and water round the ports: hexagons, the rivers that the map draws, and the channels that ships use, most of which it does not draw. */
interface Water extends Land { channels: Courses }
const KINDS: Record<PortFields["type"], string> = { coastal: "Sea port", internal: "River port", "great lakes": "Great Lakes port" };
/** Farthest it moves along the shore, in half-widths of the 300,000 b/d plant. It has a pose for each range, so it moves at once instead of waiting. */
const ALONG = 2, PATIENCE = 1.05;

function portSites(f: Feature<PortFields>, id: string, water: Water): Site[] {
  const { world, rivers, channels } = water, [lon, lat] = pointOf(f), at = project(lon!, lat!), p = f.properties, name = portName(p.name), petroleum = petroleumOf(p);
  if (!petroleum || at[0] < EXTENT.x0 || at[0] > EXTENT.x1 || at[1] < EXTENT.y0 || at[1] > EXTENT.y1) return [];
  const isLarge = petroleum >= LARGE_PORT, size = Math.min(0.62, 0.2 + 0.42 * Math.sqrt(petroleum / 200)), docks = p.petroleum_docks ?? 0;
  const rows: Card["rows"] = [
    { name: "All cargo", value: tons(p.total_mst) },
    { name: "Petroleum on its busiest channel", value: tons(p.petroleum_channel_mst!), detail: "Includes cargo that only passes through" },
    { name: "Imports, all cargo", value: p.imports_mst === undefined ? "no data" : tons(p.imports_mst) },
    { name: "Exports, all cargo", value: p.exports_mst === undefined ? "no data" : tons(p.exports_mst) },
    { name: "Docks for petroleum", value: String(docks) },
  ];
  const base = {
    id, kind: "port" as const, tall: 0.4, glow: 0.6, size, rank: isLarge ? 700 + petroleum : 280 + petroleum * 10, real: at,
    name, amount: `${tons(petroleum)} at most`, weight: petroleum * 1000,
    label: isLarge ? { kind: "asset" as const, priority: PRIORITY.city - 40 + Math.min(80, petroleum / 2.5), from: 3.2 } : { kind: "note" as const, priority: PRIORITY.minor + 40 + petroleum * 4, from: 4.5 },
    card: (also: readonly Site[]): Card => ({
      title: name, subtitle: `${KINDS[p.type]}, ${p.state}`, evidence: "observed", rows: [...rows, ...alsoHere(also)], period: "Calendar year 2023",
      source: `${CORPS}, principal ports and tonnage by waterway link`, note: "This map simplifies coasts and rivers, so the drawing stands at the nearest water that it shows. Quay and tanks are illustrative.",
    }),
  };
  const mark: Site["mark"] = { shape: "dock", size: 9 + 12 * size, fill: "#c3ced3", width: isLarge ? 1.7 : 1.3 };
  const first = isLarge ? FROM.largePorts : FROM.sites, poses: Site[] = [];
  const add = (pose: Pose & Pick<Site, "follows">, from: number, to: number, others: Site["others"]) =>
    poses.push({ ...base, ...pose, from, ...(Number.isFinite(to) && { to }), others, patience: PATIENCE, mark: poses.length ? null : mark });
  const atShore = (level: Level, shore: Shore): Pose => {
    const { land, sea } = sides(world, shore, level.grid.radius * 0.35);
    return { x: shore.x, y: shore.y, ground: land, parts: harbour(id, size, sea), turn: facing(shore.dx, shore.dy), shift: [-shore.dx * EDGE * size, -shore.dy * EDGE * size] };
  };
  const ashore = harbour(id, size, null), channel = channels.towards(...at, 12), inland: Pose = { x: at[0], y: at[1], ground: world.ground(...at), parts: ashore, turn: channel ? facing(channel.dx, channel.dy) : 0 };
  /** Along a river. It has no ground of its own: the layer reads that where the port stands. */
  const atBank = ({ x, y, dx, dy }: Bank) => ({ x, y, parts: ashore, turn: facing(dx, dy), shift: [-dx * EDGE * size, -dy * EDGE * size] as const });
  const river = rivers.bank(...at, RIVER);

  const [far, near] = COAST[p.type === "coastal" ? "coastal" : "internal"];
  for (const [level, ranges, most] of [[world.coarse, FAR, far], [world.fine, NEAR, near]] as const) {
    // From far away only the large ports step aside. The small ones wait until the reader is close.
    const start = Math.max(first, ranges[0]!), moves = isLarge || level === world.fine, isDry = ({ x, y }: { x: number; y: number }) => !wetAt(level, x, y);
    const bank = river && isDry(river) ? river : null, shores = shoresNear(level, ...at, most + (ALONG * unitKm(start)) / 2), hasShore = shores.length > 0 && shores[0]!.km <= most;
    if (!bank && !hasShore) {
      // A port on a small island waits for the small hexagons: the large ones show open sea there.
      if (!wetAt(level, ...at)) add(inland, start, ranges.at(-1)!, aside(water, ...at, id, size, isLarge ? start : FROM.closeUp));
      continue;
    }
    for (let i = 1; i < ranges.length; i++) {
      const from = Math.max(first, ranges[i - 1]!), to = ranges[i]!, along = (ALONG * unitKm(from)) / 2;
      if (to <= first) continue;
      let others: ReturnType<NonNullable<Site["others"]>> | null = null;
      // Up and down the river first. The coast is the last resort of a river port, and the first of a sea port.
      const elsewhere = () => (others ??= [
        ...(bank ? rivers.along(...at, bank.km + along, (size * unitKm(from)) / 6).filter(isDry).map(atBank) : []),
        ...(hasShore ? shores.slice(bank ? 0 : 1).filter((s) => s.km < shores[0]!.km + along).map((s) => atShore(level, s)) : []),
      ]);
      add(bank ? { ...atBank(bank), ground: world.ground(bank.x, bank.y), follows: true } : atShore(level, shores[0]!), from, to, moves ? elsewhere : undefined);
    }
  }
  return poses;
}

/** Shares of a jetty's size: from its middle to the shore at its land end, and to the front of its loading platform. */
const ROOT = 0.6, FRONT = 0.34;
/**
 * A dock at the sea or a lake is a jetty that reaches into the water. At a river the platform stands on the bank, because the
 * map draws the water over everything low. A dock on a channel that the map does not show is a small quay.
 */
function berthOf(at: XY, size: number, { world, rivers, channels }: Water): Pick<Site, "x" | "y" | "ground" | "turn" | "shift" | "parts"> {
  const { fine } = world, isWet = wetAt(fine, ...at), sea = shoreAt(fine, ...at, isWet ? 30 : 9), bank = isWet ? null : rivers.bank(...at, RIVER), jetty: SitePart[] = [{ model: "jetty", x: 0, y: 0, size: 1, beacon: true }];
  if (bank && (!sea || bank.km < sea.km) && !wetAt(fine, bank.x, bank.y)) {
    const { x, y, dx, dy } = bank;
    return { x, y, ground: world.ground(x - dx * 2, y - dy * 2), turn: facing(dx, dy), shift: [-dx * FRONT * size, -dy * FRONT * size], parts: jetty };
  }
  if (sea) return { x: sea.x, y: sea.y, ground: { z0: SEA_Z, z1: sides(world, sea, 2.8).sea.z1 }, turn: facing(sea.dx, sea.dy), shift: [sea.dx * ROOT * size, sea.dy * ROOT * size], parts: jetty };
  const channel = channels.towards(...at, 8);
  return { x: at[0], y: at[1], ground: world.ground(...at), turn: channel ? facing(channel.dx, channel.dy) : 0, parts: isWet ? jetty : [{ model: "quay", x: 0, y: 0, size: 1, beacon: true }] };
}

function dockSite(f: Feature<DockFields>, water: Water): Site | null {
  const [lon, lat] = pointOf(f), at = project(lon!, lat!), p = f.properties, name = clean(p.name);
  if (at[0] < EXTENT.x0 || at[0] > EXTENT.x1 || at[1] < EXTENT.y0 || at[1] > EXTENT.y1) return null;
  const id = `${slug(name)}-${Math.round(at[0] * 10)}-${Math.round(at[1] * 10)}`, berth = p.berth_ft ?? 0, size = Math.min(0.26, Math.max(0.16, 0.14 + berth / 9000));
  const pose = berthOf(at, size, water), isMoved = pose.x !== at[0] || pose.y !== at[1];
  const feet = (v: number | null | undefined) => (v ? `${whole(v)} feet` : "no data");
  return {
    id, kind: "port", ...pose, real: at, size, tall: 0.4, from: FROM.docks, rank: 200 + (p.crude ? 40 : 0) + Math.min(berth / 40, 40),
    mark: { shape: "dock", size: p.crude ? 9 : 8, fill: p.crude ? "#c08e6c" : "#8fa0a8", width: 1.1 },
    name, amount: p.trade, weight: 1 + berth / 100, label: { kind: "note", priority: PRIORITY.minor + (p.crude ? 30 : 10) + Math.min(berth / 100, 20), from: p.crude ? 9 : 14 },
    card: (also) => ({
      title: name, subtitle: [p.town, p.state].filter(Boolean).join(", "), evidence: "observed",
      rows: [
        { name: "Trade", value: p.trade }, { name: "Depth at the berth", value: feet(p.depth_ft) }, { name: "Length of the berth", value: feet(p.berth_ft) },
        { name: "Port", value: p.port ? portName(p.port) : "Outside port limits" }, { name: "Throughput", value: "no data", detail: "Not published by dock" }, ...alsoHere(also),
      ],
      period: "Edition of November 2026, records of mixed age", source: `${CORPS}, navigation facilities`,
      note: `${isMoved ? "Drawn at the nearest water that this map shows. " : ""}Some records still name a former owner.`,
    }),
  };
}

/** Two ports in different states can share a name. Their ids then end with the state: "portland-or". */
function withOwnIds(ports: readonly Feature<PortFields>[]) {
  const idOf = ({ properties: p }: Feature<PortFields>) => slug(portName(p.name).replace(/^Port of (the )?/, "")), ids = ports.map(idOf);
  return ports.map((f, i) => ({ f, id: ids.indexOf(ids[i]!) === ids.lastIndexOf(ids[i]!) ? ids[i]! : `${ids[i]!}-${f.properties.state.toLowerCase()}` }));
}

/** Two lists were joined for the docks, and three docks are in both. The entry with the depth and length of the berth stays. */
function once(docks: readonly Site[], detail: ReadonlyMap<Site, number>): Site[] {
  const best = new Map<string, Site>();
  for (const dock of docks) {
    const other = best.get(dock.id);
    if (!other || detail.get(dock)! > detail.get(other)!) best.set(dock.id, dock);
  }
  return [...best.values()];
}

export function portGroups(world: World): SiteGroup[] {
  let ready: Promise<Water> | null = null;
  const water = () => (ready ??= Promise.all([load("waterways"), loadRivers(world)]).then(([lines, rivers]) => ({
    world, rivers, channels: new Courses(lines.filter((l) => l.properties.kind !== "sea lane").flatMap((l) => linesOf(l).map((line) => line.map((p) => project(p[0]!, p[1]!))))),
  })));
  return [
    { from: 0, read: async () => { const [ports, all] = await Promise.all([load("ports"), water()]); return (await paced(withOwnIds(ports), ({ f, id }) => portSites(f, id, all))).flat(); } },
    { from: FROM.docks * 0.8, read: async () => {
      const [docks, all] = await Promise.all([load("docks"), water()]), detail = new Map<Site, number>();
      await paced(docks, (f) => { const site = dockSite(f, all); if (site) detail.set(site, (f.properties.berth_ft ?? 0) + (f.properties.depth_ft ?? 0)); });
      return once([...detail.keys()], detail);
    } },
  ];
}
