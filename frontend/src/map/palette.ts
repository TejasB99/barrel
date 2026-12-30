/**
 * Colours of the map picture, as sRGB hex. Panels, controls and charts keep the tokens of `DESIGN.md`.
 *
 * They are muted on purpose. The map is a dark scale model at dusk, and on it strong colour belongs to light and to
 * product that moves. Give them to three.js as `new Color(hex)`, which turns them into the linear values that
 * `shade()` expects.
 */

export const SEA = {
  deep: "#0b192c",
  shelf: "#10273f",
  shallow: "#162f48",
  /** Fine line along the coast. */
  foam: "#93abb6",
  lake: "#132b42",
  river: "#24485c",
  bank: "#0b1316",
} as const;

/** Ground, by land cover. The names match `COVER` in `engine/world.ts`. */
export const LAND = {
  crop: "#46443e",
  grass: "#373d3a",
  shrub: "#3b3e3e",
  desert: "#585047",
  deciduous: "#2a4230",
  evergreen: "#1f382e",
  mixed: "#263e31",
  wetland: "#273b39",
  urban: "#3a3e43",
  ice: "#8e9ba4",
  /** Canada and Mexico: part of the model, but nobody's market here. */
  foreign: "#22262b",
} as const;

export const ROCK = {
  slate: "#50565b",
  /** Dry ranges of the south-west. */
  sandstone: "#5e5347",
  snow: "#9ea9b2",
} as const;

export const PLANT = {
  broadleaf: "#354839",
  conifer: "#2f4738",
  scrub: "#4c4f3d",
  cactus: "#4d5d44",
  boulder: "#645b50",
} as const;

/** Lamps. The miniatures keep their own paints in `miniatures/colours.ts`. */
export const GLOW = { lamp: "#ffb454" } as const;

export const FLOW = {
  product: "#35d0e6",
  crude: "#c4683a",
} as const;

/** Only for outages in a scenario. */
export const ALARM = "#e5484d";
