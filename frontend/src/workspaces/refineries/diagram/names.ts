import type { Result } from "../data";
import { POOL } from "./plan";

/** Names that fit a box. The panel below the diagram and every list use the full name from the server. */
export const SHORT: Record<string, string> = {
  CDU: "Crude unit", VDU: "Vacuum unit", COKER: "Coker", HDT_GASOIL: "Gasoil treater", FCC: "Cat cracker", HCU: "Hydrocracker", ISOM: "Isomerization", HDT_NAPHTHA: "Naphtha treater", HDT_KERO: "Kerosene treater",
  HDT_DIESEL: "Diesel treater", REFORMER: "Reformer", ALKY: "Alkylation", GAS: "Gas plant", [POOL]: "Gasoil",
};

/** The one product whose name is too long for a column. The tooltip has the server's own. */
export const productName = (id: string, name: string) => (id === "LPG" ? "LPG (propane, butanes)" : name);

/** The full name of any place of the model or of the drawing. */
export function nameOf(result: Result, place: string): string {
  if (place === POOL) return "Gasoil tanks";
  if (place === "MARKET") return "Bought";
  return result.nodes.find((n) => n.id === place)?.name ?? SHORT[place] ?? place;
}
