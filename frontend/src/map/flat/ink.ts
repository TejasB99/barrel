/** Colours of the flat map: `docs/DESIGN.md`, sections 3 and 8. The hexagon world keeps its own in `map/palette.ts`. */
export const INK = {
  water: "#0a0c0e",
  /** Water over the continental shelf. */
  shelf: "#10171c",
  /** Lines of longitude and latitude at sea. */
  net: "#171d21",
  land: "#14181b",
  /** Canada, Mexico and the islands: there to give the country its place, no more. */
  abroad: "#0e1113",
  coast: "#4a5760",
  farCoast: "#232b30",
  shore: "#2f3a41",
  state: "#2d363d",
  region: "#5b6973",
  country: "#3f4a52",
  county: "#20262b",
  /** The selected region, and nothing else. */
  chosen: "#e0a33a",
  /** The region under the pointer. */
  lit: "#d5dfe5",
  /** A region whose stocks fall in a scenario. */
  warned: "#e5484d",
  /** Region without data: these lines, on this ground. Neither is a colour of a scale. */
  hatch: "#3b454c",
  blank: "#15191c",
} as const;

/** The same borders where they run over hexagons: pale and see-through, so the ground stays the picture. */
export const RAISED = { state: "#aebbc4", region: "#d3dce1", country: "#c3ccd2" } as const;

/** Distance from normal, far below to far above. Low stocks are red, high stocks are teal, and the middle is grey. */
export const DEVIATION = ["#b5443e", "#8c3f3b", "#5c3836", "#2a3036", "#24505a", "#2a7684", "#38a3b5"] as const;
/** Small to large. */
export const MAGNITUDE = ["#1a2a30", "#1e4350", "#246272", "#2c8496", "#46a9ba", "#86cdd8"] as const;

/** Colour for a distance from normal. `limit` is where the strongest colour starts, for example 30 for 30%. */
export function deviationColour(value: number, limit: number): string {
  const step = Math.round(Math.max(-1, Math.min(1, value / limit)) * 3) + 3;
  return DEVIATION[step]!;
}

/** Colour for a size between 0 and `max`. */
export function magnitudeColour(value: number, max: number): string {
  return MAGNITUDE[Math.max(0, Math.min(5, Math.floor((Math.abs(value) / Math.max(max, 1e-9)) * 6)))]!;
}
