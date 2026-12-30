import { FROM } from "../engine/detail";
import { project, SEA_Z } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import type { Card } from "../engine/types";
import type { World } from "../engine/world";
import { aside, FIRM, inland, type Land } from "./aside";
import { load, pointOf, type Feature, type PlantFields, type PlatformFields, type RailFields } from "./files";
import { clean, perDay, siteName, whole } from "./names";
import { alsoHere, dice, paced, slug, type Site, type SiteGroup, type SitePart } from "./points";
import { loadRivers } from "./rivers";
import { wetAt } from "./shore";
import { plate } from "./tanks";

/** Offshore platforms, rail terminals for crude, and plants for biofuels. */

const at = (f: Feature<unknown>) => { const [lon, lat] = pointOf(f); return project(lon!, lat!); };
const placeId = (name: string, x: number, y: number) => `${slug(name)}-${Math.round(x * 10)}-${Math.round(y * 10)}`;

// Platforms

/** Structures closer together than this share one miniature: bridges join many of them. */
const COMPLEX_KM = 1;
/** Water depth in feet from which the industry speaks of deep water. */
export const DEEP = 1000;

interface Platform extends PlatformFields { x: number; y: number }

/** Each group is one place at sea: the structure in the deepest water first, floating before fixed. */
export function complexes(platforms: readonly Platform[]): Platform[][] {
  const order = [...platforms].sort((a, b) => Number(b.floating ?? false) - Number(a.floating ?? false) || b.water_depth_ft - a.water_depth_ft || (a.id < b.id ? -1 : 1)), groups: Platform[][] = [];
  for (const p of order) {
    const group = groups.find(([first]) => Math.abs(first!.x - p.x) < COMPLEX_KM && Math.hypot(first!.x - p.x, first!.y - p.y) < COMPLEX_KM);
    if (group) group.push(p); else groups.push([p]);
  }
  return groups;
}

/** Kilometres round a platform that must be water on the large hexagons. Close to the coast these show land where the small ones show sea. */
const ROOM = 3;
const isAfloat = ({ coarse }: World, x: number, y: number) => [[0, 0], [ROOM, 0], [-ROOM, 0], [0, ROOM], [0, -ROOM]].every(([dx, dy]) => wetAt(coarse, x + dx!, y + dy!));

function platformSite(group: readonly Platform[], world: World): Site {
  const [first, ...rest] = group as [Platform, ...Platform[]], { x, y, floating = false, water_depth_ft: depth } = first, roll = dice(first.id), isDeep = floating || depth >= DEEP;
  const name = clean(first.name), where = `${first.area_name ?? "Offshore"} ${first.block}`, from = isDeep ? FROM.deepPlatforms : FROM.platforms;
  const rows: Card["rows"] = [
    { name: "Kind", value: first.type }, { name: "Water depth", value: `${whole(depth)} feet` }, { name: "Installed", value: String(first.installed) },
    { name: "Block", value: where }, { name: "Production", value: "no data", detail: "Not published by platform in this list" },
  ];
  if (rest.length) rows.push({ name: "Beside it", value: `${rest.length} more ${rest.length > 1 ? "structures" : "structure"}`, detail: rest.slice(0, 4).map((p) => clean(p.name)).join(", ") + (rest.length > 4 ? ` and ${rest.length - 4} others` : "") });
  return {
    id: first.id, kind: "platform", x, y, ground: { z0: SEA_Z, z1: SEA_Z }, size: floating ? 0.33 : isDeep ? 0.25 : 0.18, tall: 1.1, glow: floating ? 0.5 : 0.35, turn: -0.5 + roll(),
    parts: [{ model: floating ? "floater" : "platform", x: 0, y: 0, size: 1, beacon: true }],
    from: Math.max(from, isAfloat(world, x, y) ? 0 : FROM.docks), markFrom: from, rank: 100 + (floating ? 500 : 0) + depth / 100,
    mark: { shape: "triangle", size: floating ? 9 : 6.5, fill: floating ? "#9fb6bf" : "#6f858f", fillOpacity: 0.9, outline: floating ? "#d3dfe4" : null, width: 1 },
    name, amount: `${whole(depth)} ft of water`, weight: depth,
    label: floating ? { kind: "note", priority: PRIORITY.minor + 60 + depth / 300, from: 2 } : { kind: "note", priority: PRIORITY.minor + Math.min(50, depth / 40), from: isDeep ? 3.4 : 9 },
    card: (also) => ({
      title: name, subtitle: first.operator ? `Offshore platform, ${clean(first.operator)}` : "Offshore platform", evidence: "observed", rows: [...rows, ...alsoHere(also)], period: "Structures standing on 29 December 2026",
      source: "U.S. Bureau of Ocean Energy Management", note: "The list does not say whether a platform produces today. Platforms in state waters are not in it.",
    }),
  };
}

export const platformGroups = (world: World): SiteGroup[] => [{
  from: FROM.deepPlatforms * 0.8,
  read: async () => complexes((await load("platforms")).map((f) => { const [x, y] = at(f); return { ...f.properties, x, y }; })).map((group) => platformSite(group, world)),
}];

// Rail

const STATION: Record<string, string> = { origin: "Oil leaves here", destination: "Oil arrives here", transload: "Oil changes between rail and another way of transport" };

function railSite(f: Feature<RailFields>, land: Land): Site {
  const [x, y] = at(f), size = 0.3, shift = inland(land, x, y, size, FROM.sites), { name: raw, town, state, handling, station_type, facility } = f.properties, name = clean(raw), roll = dice(raw + town), capital = handling.charAt(0).toUpperCase() + handling.slice(1);
  return {
    id: placeId(name, x, y), kind: "rail", x, y, ground: land.world.ground(x, y), ...(shift && { shift, follows: true }), size, tall: 0.35, glow: 0.45, turn: -0.45 + 0.9 * roll(),
    parts: [{ model: "railRack", x: 0, y: 0, size: 1, beacon: true }], from: FROM.sites, rank: 280, others: aside(land, x, y, raw, size),
    mark: { shape: "bar", size: 3.6, stretch: 3, fill: "#a89c88", outline: null },
    name, detail: `Rail ${handling.replace(", ", " and ")}`, amount: capital, weight: 500, label: { kind: "note", priority: PRIORITY.minor + 35, from: 2.8 },
    card: (also) => ({
      title: name, subtitle: `Rail terminal for crude oil, ${town}, ${state}`, evidence: "observed",
      rows: [{ name: "Handling", value: capital }, { name: "Role", value: STATION[station_type] ?? station_type }, { name: "Site", value: facility.charAt(0).toUpperCase() + facility.slice(1) }, { name: "Capacity", value: "no data", detail: "EIA publishes none" }, ...alsoHere(also)],
      period: "2017 to 2018", source: "U.S. Energy Information Administration, crude oil rail terminals", note: `EIA has published no newer list. Many of these sites may be idle today.${shift ? ` ${FIRM}` : ""}`,
    }),
  };
}

export const railGroups = (world: World): SiteGroup[] => [{
  from: FROM.sites * 0.8, read: async () => { const [sites, rivers] = await Promise.all([load("rail"), loadRivers(world)]); return paced(sites, (f) => railSite(f, { world, rivers })); },
}];

// Biofuels

type Fuel = "ethanol" | "biodiesel" | "renewable diesel";
const FUELS: Record<Fuel, { title: string; fill: string; parts: SitePart[] }> = {
  ethanol: { title: "Fuel ethanol plant", fill: "#93996a", parts: [{ model: "ethanol", x: 0, y: 0, size: 1, beacon: true }] },
  biodiesel: { title: "Biodiesel plant", fill: "#7f8f63", parts: [
    plate(-0.72, -0.5, 0.72, 0.5), { model: "isom", x: 0.26, y: -0.02, z: 0.014, size: 0.6, beacon: true },
    { model: "coneTank", x: -0.46, y: 0.22, z: 0.014, size: 0.34 }, { model: "coneTank", x: -0.46, y: -0.24, z: 0.014, size: 0.3 },
  ] },
  "renewable diesel": { title: "Renewable diesel plant", fill: "#6f9a86", parts: [
    plate(-0.8, -0.56, 0.8, 0.56), { model: "hydro", x: 0.22, y: 0.16, z: 0.014, size: 0.64, beacon: true },
    { model: "coneTank", x: -0.56, y: 0.26, z: 0.014, size: 0.32 }, { model: "tank", x: -0.56, y: -0.22, z: 0.014, size: 0.32 }, { model: "coneTank", x: -0.08, y: -0.34, z: 0.014, size: 0.25 },
  ] },
};

function plantSite(f: Feature<PlantFields>, fuel: Fuel, land: Land): Site {
  const [x, y] = at(f), p = f.properties, { title, fill, parts } = FUELS[fuel], name = siteName(p.name, p.operator);
  const kbd = p.capacity_mbd ?? 0, size = Math.min(0.5, Math.max(0.22, 0.42 * Math.sqrt(kbd / 26))), shift = inland(land, x, y, size, FROM.sites);
  return {
    id: placeId(name, x, y), kind: "plant", x, y, ground: land.world.ground(x, y), ...(shift && { shift, follows: true }), size, tall: 0.7, glow: 0.55, turn: -0.25 + 0.5 * dice(name + x)(), parts, from: FROM.sites, rank: 150 + kbd, others: aside(land, x, y, name, size),
    mark: { shape: "diamond", size: 5.5 + 9 * size, fill, fillOpacity: 0.85, outline: "#c9cfb2", width: 1 },
    name, detail: kbd ? perDay(kbd) : undefined, amount: kbd ? perDay(kbd) : "no capacity reported", weight: kbd * 100, label: { kind: "note", priority: PRIORITY.minor + 20 + Math.min(60, kbd), from: kbd >= 15 ? 2.2 : 4 },
    card: (also) => ({
      title: name, subtitle: `${title}, ${clean(p.town)}, ${p.state}`, evidence: "observed",
      rows: [
        { name: "Capacity", value: kbd ? perDay(kbd) : p.capacity_mbd === 0 ? "0 b/d, as published" : "no data", detail: p.capacity_mmgal_y ? `${whole(p.capacity_mmgal_y)} million gallons a year` : undefined },
        ...(p.position === "town" ? [{ name: "Position", value: "Approximate", detail: "Only the town is known" }] : p.note ? [{ name: "Position", value: "Checked", detail: p.note }] : []), ...alsoHere(also),
      ],
      period: "1 January 2026", source: "U.S. Energy Information Administration, U.S. biofuels operable production capacity", ...(shift && { note: FIRM }),
    }),
  };
}

export const biofuelGroups = (world: World): SiteGroup[] => (["ethanol", "biodiesel", "renewable diesel"] as const).map((fuel) => ({
  from: FROM.sites * 0.8,
  read: async () => { const [plants, rivers] = await Promise.all([load(fuel === "renewable diesel" ? "renewableDiesel" : fuel), loadRivers(world)]); return paced(plants, (f) => plantSite(f, fuel, { world, rivers })); },
}));
