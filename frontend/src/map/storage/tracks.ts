import { day, shortDay } from "../../ui/format";
import { project, type XY } from "../engine/geo";
import { curve } from "../engine/lines";
import type { StormTrack } from "../inputs";

/** Storm tracks as numbers: categories, lines and distances. Nothing here draws. */

/** Saffir-Simpson category by wind in knots. 0 is a tropical storm, and -1 is anything weaker. */
export function categoryOf(wind: number): number {
  return wind >= 137 ? 5 : wind >= 113 ? 4 : wind >= 96 ? 3 : wind >= 83 ? 2 : wind >= 64 ? 1 : wind >= 34 ? 0 : -1;
}
export const rankName = (category: number) => (category > 0 ? `category ${category}` : category === 0 ? "tropical storm" : "tropical depression");

/** What the file of past storms knows about a track beyond its positions. */
export interface StormFacts {
  max_category: number | null;
  min_pressure_mb: number | null;
  landfalls: { time: string; wind_kt: number; category: number | null; state: string | null }[];
  times: string[];
  /** Codes of the National Hurricane Center: HU, TS and TD for tropical systems, EX for one that has changed its nature. */
  status: string[];
}

/** One report: the centre of the storm at a time. */
export interface Fix { at: XY; wind: number; time: string; category: number }

const TROPICAL = new Set(["HU", "TS", "SS", "TD", "SD"]);

/** The reports of a storm. The scale counts for tropical systems only, so a storm that has changed its nature has no category. */
export function fixesOf({ points }: Pick<StormTrack, "points">, facts?: StormFacts): Fix[] {
  const status = new Map(facts?.times.map((time, i) => [time, facts.status[i]]));
  return points.map(([lon, lat, wind, time]) => ({ at: project(lon, lat), wind, time, category: TROPICAL.has(status.get(time) ?? "TS") ? categoryOf(wind) : -1 }));
}

/** Two reports lie at most a few hundred km apart. A longer way only means that the map jumps to the frame of Alaska or Hawaii. */
const JUMP = 1200;

export interface Run { category: number; points: XY[] }

/** The track as smooth lines, one for each stretch of equal category. A category holds until the next report. */
export function runsOf(fixes: readonly Fix[]): Run[] {
  const parts: Fix[][] = [[]];
  for (const fix of fixes) {
    const last = parts.at(-1)!.at(-1);
    if (last && Math.hypot(fix.at[0] - last.at[0], fix.at[1] - last.at[1]) > JUMP) parts.push([]);
    // A storm that stands still reports the same place twice, and a line needs two different ones.
    if (!last || last.at[0] !== fix.at[0] || last.at[1] !== fix.at[1]) parts.at(-1)!.push(fix);
    else if (fix.category > last.category) parts.at(-1)![parts.at(-1)!.length - 1] = fix;
  }
  return parts.flatMap((part) => {
    if (part.length < 2) return [];
    const runs: Run[] = [{ category: part[0]!.category, points: [] }];
    let next = 0;
    for (const p of curve(part.map(({ at }) => at), 12)) {
      runs.at(-1)!.points.push(p);
      if (p !== part[next]?.at) continue;
      const { category } = part[next++]!;
      if (category !== runs.at(-1)!.category && next < part.length) runs.push({ category, points: [p] });
    }
    return runs.filter(({ points }) => points.length > 1);
  });
}

/** The reports at midnight UTC: one dot for each day. */
export const daysOf = (fixes: readonly Fix[]) => fixes.filter(({ time }) => time.slice(11, 16) === "00:00");

export const strongest = (fixes: readonly Fix[]): Fix | undefined => fixes.reduce<Fix | undefined>((a, b) => (!a || b.wind > a.wind ? b : a), undefined);

/** True where a track falls to the right on a screen that is turned by `bearing` degrees, seen over the day around one report. */
export function fallsAt(fixes: readonly Fix[], fix: Fix, bearing: number): boolean {
  const i = fixes.indexOf(fix), [ax, ay] = fixes[Math.max(i - 2, 0)]!.at, [bx, by] = fixes[Math.min(i + 2, fixes.length - 1)]!.at, a = (bearing * Math.PI) / 180;
  const right = (bx - ax) * Math.cos(a) - (by - ay) * Math.sin(a), up = (bx - ax) * Math.sin(a) + (by - ay) * Math.cos(a);
  return right * up <= 0;
}

const hour = (iso: string) => `${new Date(iso).toISOString().slice(11, 16)} UTC`;
/** "29 Aug, 12:00 UTC", and the same with its year. */
export const clock = (iso: string) => `${shortDay(iso)}, ${hour(iso)}`, stamp = (iso: string) => `${day(iso)}, ${hour(iso)}`;

export interface Near<T> { site: T; /** Distance from the track. */ km: number; /** Time of the report closest to that point. */ time: string }

/**
 * Sites within `km` of a track, nearest first. It says how close the centre of the storm came and nothing else: not
 * whether a site was hit, damaged or shut. Distances are right to about one percent.
 */
export function sitesNear<T extends { lon: number; lat: number }>({ points }: Pick<StormTrack, "points">, sites: readonly T[], km = 100): Near<T>[] {
  const rad = Math.PI / 180;
  return sites.flatMap((site): Near<T>[] => {
    // A flat map around the site. The site is its origin.
    const east = 111.32 * Math.cos(site.lat * rad), flat = points.map(([lon, lat]): XY => [(lon - site.lon) * east, (lat - site.lat) * 110.95]);
    let least = Infinity, time = "";
    flat.forEach(([x, y], i) => {
      const [u, v] = flat[i + 1] ?? [x, y], dx = u - x, dy = v - y, t = Math.min(1, Math.max(0, -(x * dx + y * dy) / (dx * dx + dy * dy || 1)));
      const away = Math.hypot(x + dx * t, y + dy * t);
      if (away < least) { least = away; time = points[t > 0.5 ? i + 1 : i]![3]; }
    });
    return least <= km ? [{ site, km: least, time }] : [];
  }).sort((a, b) => a.km - b.km);
}
