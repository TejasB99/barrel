import { project, projectMain, type XY } from "../engine/geo";

/** Reporting regions as EIA defines them. P1 is the whole East Coast; its three parts report stocks of their own. */
export type RegionCode = "P1" | "P1A" | "P1B" | "P1C" | "P2" | "P3" | "P4" | "P5";
/** The finest regions. Together they cover the country once. */
export const FINEST = ["P1A", "P1B", "P1C", "P2", "P3", "P4", "P5"] as const satisfies readonly RegionCode[];
export type FineRegion = (typeof FINEST)[number];

interface Region {
  name: string;
  /** Where its name stands on the map. */
  at: XY;
  /** Where its figures stand while the region is too small to hold them: over Canada, joined to it by a hairline. */
  aside?: XY;
}
/** Below these scales the figures are short, and those of the smallest regions stand beside them. */
export const SHORT_UNTIL = 0.17, ASIDE_UNTIL = 0.5;

export const REGIONS: Record<RegionCode, Region> = {
  P1: { name: "East Coast", at: project(-79.2, 37.4) },
  P1A: { name: "New England", at: project(-69.9, 44.9), aside: projectMain(-73.9, 48.9) },
  P1B: { name: "Central Atlantic", at: project(-77.2, 41.8), aside: projectMain(-80.6, 46.1) },
  P1C: { name: "Lower Atlantic", at: project(-81.6, 33.9) },
  P2: { name: "Midwest", at: project(-93.4, 42.6) },
  P3: { name: "Gulf Coast", at: project(-98.6, 31.6) },
  P4: { name: "Rocky Mountain", at: project(-108.9, 43.6) },
  P5: { name: "West Coast", at: project(-118.2, 40.9) },
};

/** "PADD 1B" for "P1B". */
export const paddOf = (code: string) => `PADD ${code.slice(1)}`;
/** True when `code` is the region itself or a part of it: P1B lies in P1. */
export const within = (code: string, region: string) => code.startsWith(region);
export const partsOf = (region: string) => FINEST.filter((code) => within(code, region));
export const isRegion = (code: string): code is RegionCode => code in REGIONS;

const PARTS: Record<string, FineRegion> = {};
for (const s of ["CT", "ME", "MA", "NH", "RI", "VT"]) PARTS[s] = "P1A";
for (const s of ["DE", "DC", "MD", "NJ", "NY", "PA"]) PARTS[s] = "P1B";
for (const s of ["FL", "GA", "NC", "SC", "VA", "WV"]) PARTS[s] = "P1C";
/** The finest region of a state, from its postal code and its PADD. */
export const regionOfState = (postal: string, padd: string) => (PARTS[postal] ?? padd) as FineRegion;
