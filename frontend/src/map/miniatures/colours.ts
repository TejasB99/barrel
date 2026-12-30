/**
 * Paint and light for everything men built. The sun, the sky and the haze come from `engine/shading.ts`.
 *
 * Gloss runs from 0 (concrete) to 1 (polished steel) and decides how much evening sky a surface mirrors. Every paint is
 * greyed down on purpose: at dusk only lamps have colour.
 */
export interface Paint { color: string; gloss: number }

const paint = (color: string, gloss: number): Paint => ({ color, gloss });

export const PAINT = {
  // Ground works
  plate: paint("#35383a", 0.05),
  road: paint("#4a4d4e", 0.07),
  concrete: paint("#4b4e4d", 0.06),
  kerb: paint("#5c605f", 0.06),
  bund: paint("#565650", 0.04),
  gravel: paint("#403e38", 0),

  // Steel
  clad: paint("#a3abaf", 0.62),
  cladDim: paint("#8b9498", 0.5),
  steel: paint("#7c868d", 0.42),
  iron: paint("#5c646a", 0.34),
  dark: paint("#33393e", 0.28),
  pipe: paint("#737c82", 0.45),
  pipeWarm: paint("#8a7f70", 0.4),
  pipePale: paint("#a9ada8", 0.45),
  /** The shade between pipes that lie side by side. */
  pipeBed: paint("#4c5358", 0.2),
  grate: paint("#4b5257", 0.2),
  rail: paint("#948358", 0.2),
  rust: paint("#4d4642", 0.12),

  // Vessels and buildings
  tank: paint("#a3a59e", 0.28),
  tankWarm: paint("#8c8779", 0.2),
  tankCool: paint("#838d92", 0.28),
  /** Aluminium dome. */
  alu: paint("#848b8d", 0.32),
  roof: paint("#7c8180", 0.24),
  seal: paint("#3c4144", 0.15),
  sphere: paint("#adb0aa", 0.45),
  furnace: paint("#6e6660", 0.22),
  stack: paint("#80847f", 0.2),
  reactor: paint("#8f979a", 0.46),
  hot: paint("#6b6f70", 0.34),
  wall: paint("#8e918b", 0.14),
  wallDark: paint("#4d5254", 0.12),
  slate: paint("#474c50", 0.12),
  coke: paint("#101214", 0.1),
  sulfur: paint("#887b4f", 0.05),
  asphalt: paint("#4a4540", 0.2),
  glass: paint("#0c1216", 0.95),
  brine: paint("#1d3440", 0.9),

  // Afloat and on rails
  hull: paint("#262c33", 0.3),
  hullRed: paint("#4e3230", 0.22),
  hullBlue: paint("#2b3d4d", 0.3),
  boot: paint("#55302b", 0.2),
  deckRed: paint("#57423b", 0.12),
  deckGreen: paint("#3d4a45", 0.12),
  deckGrey: paint("#66767c", 0.12),
  house: paint("#b3b6b1", 0.28),
  funnel: paint("#3a4650", 0.3),
  lampBand: paint("#b9bab2", 0.3),
  yellow: paint("#7d6f4b", 0.2),
  car: paint("#1b1e21", 0.5),
  jacket: paint("#6d6249", 0.2),
  pump: paint("#8a8a7d", 0.28),
} as const satisfies Record<string, Paint>;

/** Light sources. `core` is the lamp itself, `lamp` the air around it. */
export const LIGHT = {
  lamp: "#ffb454",
  core: "#ffe2b0",
  flare: "#ff8a3c",
  alarm: "#e5484d",
  /** Edge of a hovered or selected miniature. */
  edge: "#e8eef2",
  /** Planned or removed plant. */
  ghost: "#8fb3c7",
  foam: "#9db4c2",
} as const;
