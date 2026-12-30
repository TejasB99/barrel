/**
 * What appears at which scale, in pixels per km at the centre of the view. One table for every layer, so the map gains
 * detail as a whole. `HEX_WORLD_SPEC.md`, section 4, describes each step.
 */
export const FROM = {
  /** Soft canopies grow into tree clumps. The home view of a whole window has them, a small frame shows canopies only. */
  trees: 0.24,
  fields: 0.7,
  /**
   * Large plants leave their refining centre and stand alone; the smallest follow last. The home view of a wide screen has
   * a scale of 0.48, so centres open above it.
   */
  largeRefineries: 0.6,
  allRefineries: 0.9,
  largePorts: 0.35,
  pipelines: 0.3,
  /** Crude terminals of 5 million barrels or more, such as Cushing and LOOP. Like single pumpjacks, they wait until just above the home view of a wide screen. */
  hubs: 0.56,
  /** The four sites of the Strategic Petroleum Reserve. */
  reserve: 0.6,
  /** Each of the four has its name, and one that a refinery covers stands beside it. */
  reserveNames: 1,
  /** All other terminals, ports, rail racks and biofuel plants. At 0.85, in the view of the Midwest, they already stand: half risen, a tank looks like a coin. */
  sites: 0.8,
  /** The shorter pipelines. */
  shortPipelines: 0.9,
  /** Terminals below 300,000 barrels, and those without a reported capacity: from farther away they are only specks. */
  smallTerminals: 1.6,
  /** The small hexagons have taken over. Sites take their near pose, and those whose place is covered step aside. */
  closeUp: 2.8,
  /** Single docks. They need the small hexagons, which show the coast closely enough. */
  docks: 3,
  /** Single pumpjacks. Farther away, and so in every home view, each oil field shows one small group. */
  pumpjacks: 0.56,
  /** Offshore: platforms in deep water first, then all of them. */
  deepPlatforms: 0.45,
  platforms: 1.5,
  smallRivers: 0.8,
  counties: 2.2,
  stateNames: 0.35,
  /**
   * Refineries change from a few tall blocks to the full plan of their units, all at this one scale: at any moment every
   * plant in view is drawn the same way, so the reader can compare them. Units get their names right after.
   */
  fullPlans: 8,
  /** Units inside a plant get names. */
  unitNames: 9,
  steam: 6,
} as const;

/** Footprint in km, at a scale, of a plant with 300,000 barrels a day. Every miniature is a fixed ratio of it. */
export const unitKm = (scale: number) => (30 * (scale / 0.24) ** 0.43) / scale;

export const REFERENCE_KBD = 300;
/** Size of a refinery against the reference plant. Its area follows reported crude capacity. */
export const refinerySize = (kbd: number) => Math.min(1.5, Math.max(0.42, Math.sqrt(kbd / REFERENCE_KBD)));
/** Size of a refining centre: the same rule without an upper limit, so its area is the area of its plants together. */
export const centreSize = (kbd: number) => Math.max(0.42, Math.sqrt(kbd / REFERENCE_KBD));

/**
 * Footprint in km of a refinery with 300,000 barrels a day. Refineries crowd along a few coasts, so from far away they are
 * drawn smaller than `unitKm`. All of them shrink alike: at any scale, area still follows capacity.
 */
export function refineryKm(scale: number): number {
  const t = Math.min(1, Math.max(0, Math.log(scale / 0.5) / Math.log(10)));
  return unitKm(scale) * (0.62 + 0.38 * t * t * (3 - 2 * t));
}

/**
 * Width in km of the tank group that stands for the stocks of a whole region. It is an instrument and not a plant, so it
 * keeps nearly the same size on screen: 86 pixels at the home view, and a little more as the reader comes closer. Where the
 * map is only a part of the screen, the whole country is small, and the groups shrink with it: they stay as far apart.
 */
export const groupKm = (scale: number) => { const at = Math.max(scale, 0.2); return (86 * (at / 0.36) ** 0.27) / at; };
/**
 * Texts beside the groups. Only a small map ever has a scale below `whole`: there they are shorter, and below `short` they
 * have two lines. In Fundamentals a figure has a plate to itself, so it is large from `large` on.
 */
export const GROUP_TEXTS = { whole: 0.165, short: 0.112, large: 0.2 } as const;
/** From this scale on, the group of a region would look like one real site, so it sinks away. */
export const GROUPS_UNTIL = 2.4;

/** Rises from 0 to 1 as the scale passes `from`, over a range of about a third. Use it to grow or fade things in. */
export function appear(scale: number, from: number): number {
  const t = Math.min(1, Math.max(0, Math.log(scale / (from * 0.87)) / Math.log(1.32)));
  return t * t * (3 - 2 * t);
}
