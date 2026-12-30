/**
 * What the process diagram draws and in which order.
 *
 * The model names every stream. The diagram draws one pipe for all streams that run between the same two places, and one
 * tank for gasoil, because the model shares each source out in the same proportions. Hydrogen, fuel gas and sulfur touch
 * every unit and are thin, so they stay out of the picture: the panel of a unit lists them.
 *
 * The orders below are the result of a search over 288 real runs: every refinery, every region, and outages of eight
 * units. They leave the fewest crossings while the cuts of the crude tower keep their boiling order. Crossings are left
 * in three places: beside the coker, where gasoil rises to the crackers, and where cracked products join gasoline. The few
 * plants that turn treated diesel into jet fuel have one more.
 */

/** Unit ids are those of the model. The two towers draw their cuts at their side, and the pool is the gasoil tank. */
export const TOWERS = ["CDU", "VDU"] as const;
export const POOL = "POOL";
export type Colour = "crude" | "light" | "naphtha" | "gasoline" | "jet" | "distillate" | "gasoil" | "residue" | "coke";

export interface Pipe {
  id: string;
  from: string;
  to: string;
  colour: Colour;
  /** Streams of the model, by id. */
  streams: string[];
  /** Columns of the two ends. */
  start: number;
  end: number;
}

/** Column 0 holds the towers and column 7 the products. */
const COLUMN: Record<string, number> = {
  CDU: 0, VDU: 0, COKER: 1, POOL: 2, HDT_GASOIL: 3, FCC: 3, HCU: 3, ISOM: 4, HDT_NAPHTHA: 4, HDT_KERO: 4, HDT_DIESEL: 4, REFORMER: 5, ALKY: 6, GAS: 6,
  GASOLINE: 7, LPG: 7, PETCHEM_NAPHTHA: 7, JET: 7, DISTILLATE: 7, GASOIL_SALES: 7, RESID: 7, ASPHALT: 7, COKE: 7, OTHER: 7,
};
export const LAST = 7;
export const columnOf = (place: string): number => COLUMN[place] ?? 0;

/** Products from top to bottom, which is also the order of the table beside the diagram. */
export const PRODUCTS = ["GASOLINE", "LPG", "PETCHEM_NAPHTHA", "JET", "DISTILLATE", "GASOIL_SALES", "RESID", "ASPHALT", "COKE", "OTHER"] as const;
export const UNITS = ["CDU", "VDU", "COKER", "HDT_GASOIL", "FCC", "HCU", "ISOM", "HDT_NAPHTHA", "HDT_KERO", "HDT_DIESEL", "REFORMER", "ALKY"] as const;
/** Boxes that are not units of EIA's list. Nobody can switch them off. */
export const JUNCTIONS = ["GAS"] as const;

const pipe = (id: string, colour: Colour, ...streams: string[]): Pipe => {
  const [from, to] = id.replace(/~.*/, "").split(">") as [string, string];
  return { id, from, to, colour, streams: streams.map((s) => (s.includes(">") ? s : `${from}>${to}:${s}`)), start: columnOf(from), end: columnOf(to) };
};
const CRACKERS = ["HCU", "HDT_GASOIL", "FCC", "GASOIL_SALES"];
/** Gasoil runs from its sources to the tank, and from the tank to its users. Each stream of the model is part of one pipe on either side. */
const into = (from: string) => pipe(`${from}>${POOL}`, "gasoil", ...CRACKERS.map((to) => `${from}>${to}:gasoil`));
const outOf = (to: string) => pipe(`${POOL}>${to}`, "gasoil", ...["CDU", "VDU", "COKER", "MARKET"].map((from) => `${from}>${to}:gasoil`));

export const PIPES: readonly Pipe[] = [
  pipe("CDU>GAS", "light", "light_ends"), pipe("CDU>ISOM", "naphtha", "light_naphtha"), pipe("CDU>GASOLINE", "naphtha", "light_naphtha", "heavy_naphtha"),
  pipe("CDU>HDT_NAPHTHA", "naphtha", "heavy_naphtha"), pipe("CDU>PETCHEM_NAPHTHA", "naphtha", "light_naphtha", "heavy_naphtha"),
  pipe("CDU>JET", "jet", "kerosene"), pipe("CDU>HDT_KERO", "jet", "kerosene"), pipe("CDU>DISTILLATE~kerosene", "jet", "kerosene"),
  pipe("CDU>HCU", "distillate", "distillate"), pipe("CDU>DISTILLATE", "distillate", "distillate"), pipe("CDU>HDT_DIESEL", "distillate", "distillate"),
  into("CDU"), pipe("CDU>FCC", "residue", "residue"), pipe("CDU>RESID", "residue", "residue"),
  into("VDU"), pipe("VDU>FCC", "residue", "residue"), pipe("VDU>COKER", "residue", "residue"), pipe("VDU>RESID", "residue", "residue"), pipe("VDU>ASPHALT", "residue", "residue"),
  into("COKER"), pipe("COKER>HDT_NAPHTHA", "naphtha", "heavy_naphtha"), pipe("COKER>PETCHEM_NAPHTHA", "naphtha", "heavy_naphtha"), pipe("COKER>HCU", "distillate", "distillate"),
  pipe("COKER>HDT_DIESEL", "distillate", "distillate"), pipe("COKER>DISTILLATE", "distillate", "distillate"), pipe("COKER>COKE", "coke", "petroleum_coke"),
  outOf("HDT_GASOIL"), outOf("FCC"), outOf("HCU"), outOf("GASOIL_SALES"),
  pipe("FCC>GASOLINE", "gasoline", "fcc_gasoline"), pipe("FCC>ALKY", "light", "olefins"), pipe("FCC>GAS", "light", "light_ends", "olefins"),
  pipe("FCC>HDT_DIESEL", "distillate", "light_cycle_oil"), pipe("FCC>DISTILLATE", "distillate", "light_cycle_oil"), pipe("FCC>RESID", "residue", "slurry_oil"), pipe("FCC>OTHER", "residue", "slurry_oil"),
  pipe("HCU>GASOLINE", "gasoline", "hydrocracked_light_naphtha", "heavy_naphtha"), pipe("HCU>HDT_NAPHTHA", "naphtha", "heavy_naphtha"), pipe("HCU>PETCHEM_NAPHTHA", "naphtha", "heavy_naphtha"),
  pipe("HCU>GAS", "light", "light_ends"), pipe("HCU>JET", "jet", "kerosene"), pipe("HCU>DISTILLATE", "distillate", "distillate", "kerosene"),
  pipe("ISOM>GASOLINE", "gasoline", "isomerate"), pipe("HDT_NAPHTHA>REFORMER", "naphtha", "treated_naphtha"),
  pipe("HDT_KERO>JET", "jet", "kerosene"), pipe("HDT_KERO>DISTILLATE", "jet", "kerosene"), pipe("HDT_DIESEL>DISTILLATE", "distillate", "distillate"), pipe("HDT_DIESEL>JET", "distillate", "distillate"),
  pipe("REFORMER>GASOLINE", "gasoline", "reformate"), pipe("REFORMER>GAS", "light", "light_ends"),
  pipe("ALKY>GASOLINE", "gasoline", "alkylate"), pipe("GAS>GASOLINE", "light", "normal_butane"), pipe("GAS>LPG", "light", "light_ends"),
];

/** Short pipes from a box straight to the one above or below it. */
export const LINKS: readonly Pipe[] = [pipe("CDU>VDU", "residue", "residue"), pipe("HDT_GASOIL>FCC", "gasoil", "treated_gasoil"), pipe("FCC>HCU", "distillate", "light_cycle_oil"), pipe("GAS>ALKY", "light", "isobutane")];

/** Feeds that the plant buys, each shown as a short pipe into the place that takes it. */
export const INLETS: readonly Pipe[] = [
  pipe(`MARKET>${POOL}`, "gasoil", ...CRACKERS.map((to) => `MARKET>${to}:gasoil`)), pipe("MARKET>COKER", "residue", "residue"), pipe("MARKET>HDT_NAPHTHA", "naphtha", "heavy_naphtha"),
  pipe("MARKET>GAS", "light", "isobutane", "normal_butane"), pipe("MARKET>GASOLINE", "gasoline", "natural_gasoline", "heavy_naphtha"),
];
export const FEED = pipe("CRUDE>CDU", "crude", "crude");

export const DRAWN: ReadonlySet<string> = new Set([...PIPES, ...LINKS, ...INLETS, FEED].flatMap((p) => p.streams));

/**
 * What stands in each column from top to bottom. An id with ">" is a pipe that passes the column in a lane of its own, so
 * no pipe ever runs behind a box.
 */
export const ORDER: readonly (readonly string[])[] = [
  ["CDU", "VDU"],
  ["CDU>GAS", "CDU>ISOM", "CDU>GASOLINE", "CDU>HDT_NAPHTHA", "CDU>PETCHEM_NAPHTHA", "CDU>JET", "CDU>HDT_KERO", "CDU>DISTILLATE~kerosene", "CDU>HCU", "CDU>DISTILLATE", "CDU>HDT_DIESEL", "CDU>POOL", "CDU>FCC",
    "CDU>RESID", "VDU>POOL", "VDU>FCC", "COKER", "VDU>RESID", "VDU>ASPHALT"],
  ["CDU>GAS", "CDU>ISOM", "CDU>GASOLINE", "CDU>HDT_NAPHTHA", "CDU>PETCHEM_NAPHTHA", "CDU>JET", "CDU>HDT_KERO", "CDU>DISTILLATE~kerosene", "CDU>HCU", "CDU>DISTILLATE", "CDU>HDT_DIESEL", "COKER>HDT_NAPHTHA",
    "COKER>PETCHEM_NAPHTHA", "POOL", "CDU>FCC", "VDU>FCC", "COKER>HCU", "COKER>HDT_DIESEL", "COKER>DISTILLATE", "CDU>RESID", "VDU>RESID", "VDU>ASPHALT", "COKER>COKE"],
  ["CDU>GAS", "CDU>ISOM", "CDU>GASOLINE", "CDU>HDT_NAPHTHA", "CDU>PETCHEM_NAPHTHA", "COKER>PETCHEM_NAPHTHA", "CDU>JET", "COKER>HDT_NAPHTHA", "CDU>HDT_KERO", "CDU>DISTILLATE~kerosene", "HDT_GASOIL", "FCC", "HCU",
    "CDU>DISTILLATE", "CDU>HDT_DIESEL", "COKER>HDT_DIESEL", "COKER>DISTILLATE", "POOL>GASOIL_SALES", "CDU>RESID", "VDU>RESID", "VDU>ASPHALT", "COKER>COKE"],
  ["CDU>GAS", "ISOM", "CDU>GASOLINE", "HDT_NAPHTHA", "FCC>GASOLINE", "HCU>GASOLINE", "FCC>ALKY", "FCC>GAS", "HCU>GAS", "CDU>PETCHEM_NAPHTHA", "COKER>PETCHEM_NAPHTHA", "HCU>PETCHEM_NAPHTHA", "CDU>JET", "HCU>JET",
    "HDT_KERO", "CDU>DISTILLATE~kerosene", "HCU>DISTILLATE", "FCC>DISTILLATE", "CDU>DISTILLATE", "HDT_DIESEL", "COKER>DISTILLATE", "POOL>GASOIL_SALES", "FCC>RESID", "CDU>RESID", "VDU>RESID", "VDU>ASPHALT",
    "COKER>COKE", "FCC>OTHER"],
  ["CDU>GAS", "ISOM>GASOLINE", "CDU>GASOLINE", "REFORMER", "FCC>GASOLINE", "HCU>GASOLINE", "FCC>ALKY", "FCC>GAS", "HCU>GAS", "CDU>PETCHEM_NAPHTHA", "COKER>PETCHEM_NAPHTHA", "HCU>PETCHEM_NAPHTHA", "CDU>JET", "HCU>JET",
    "HDT_KERO>JET", "HDT_DIESEL>JET", "HDT_KERO>DISTILLATE", "CDU>DISTILLATE~kerosene", "HCU>DISTILLATE", "FCC>DISTILLATE", "CDU>DISTILLATE", "HDT_DIESEL>DISTILLATE", "COKER>DISTILLATE", "POOL>GASOIL_SALES",
    "FCC>RESID", "CDU>RESID", "VDU>RESID", "VDU>ASPHALT", "COKER>COKE", "FCC>OTHER"],
  ["ISOM>GASOLINE", "CDU>GASOLINE", "REFORMER>GASOLINE", "FCC>GASOLINE", "HCU>GASOLINE", "ALKY", "GAS", "CDU>PETCHEM_NAPHTHA", "COKER>PETCHEM_NAPHTHA", "HCU>PETCHEM_NAPHTHA", "CDU>JET", "HCU>JET", "HDT_KERO>JET",
    "HDT_DIESEL>JET", "HDT_KERO>DISTILLATE", "CDU>DISTILLATE~kerosene", "HCU>DISTILLATE", "FCC>DISTILLATE", "CDU>DISTILLATE", "HDT_DIESEL>DISTILLATE", "COKER>DISTILLATE", "POOL>GASOIL_SALES", "FCC>RESID",
    "CDU>RESID", "VDU>RESID", "VDU>ASPHALT", "COKER>COKE", "FCC>OTHER"],
  PRODUCTS,
];

/** A cut that leaves the side of a tower. All its pipes start there side by side, so their width together is the size of the cut. */
export interface Cut { id: string; tower: string; name: string; pipes: string[] }
export const CUTS: readonly Cut[] = [
  { id: "light", tower: "CDU", name: "Light ends", pipes: ["CDU>GAS"] },
  { id: "naphtha", tower: "CDU", name: "Naphtha", pipes: ["CDU>ISOM", "CDU>GASOLINE", "CDU>HDT_NAPHTHA", "CDU>PETCHEM_NAPHTHA"] },
  { id: "kerosene", tower: "CDU", name: "Kerosene", pipes: ["CDU>JET", "CDU>HDT_KERO", "CDU>DISTILLATE~kerosene"] },
  { id: "diesel", tower: "CDU", name: "Diesel", pipes: ["CDU>HCU", "CDU>DISTILLATE", "CDU>HDT_DIESEL"] },
  { id: "gasoil", tower: "CDU", name: "Gasoil", pipes: ["CDU>POOL"] },
  { id: "residue", tower: "CDU", name: "Residue", pipes: ["CDU>FCC", "CDU>RESID"] },
  { id: "vacuum-gasoil", tower: "VDU", name: "Gasoil", pipes: ["VDU>POOL"] },
  { id: "vacuum-residue", tower: "VDU", name: "Residue", pipes: ["VDU>FCC", "VDU>COKER", "VDU>RESID", "VDU>ASPHALT"] },
];
