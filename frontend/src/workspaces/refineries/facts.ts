import type { PanelData } from "@/ui";
import type { Result } from "./data";
import { nameOf } from "./diagram/names";
import { POOL } from "./diagram/plan";

/** One stream at a place of the plant, seen from that place. */
export interface Flow { id: string; way: "In" | "Out"; name: string; /** The place at the other end. */ place: string; placeName: string; now: number; usual: number; /** Percent of everything that goes the same way. */ share: number }

const LEAST = 0.05;
/** Everything that runs into a place and out of it, also the thin streams that the diagram leaves out. The largest come first. */
export function flowsAt(result: Result, place: string): Flow[] {
  const isPool = place === POOL, gasoil = (x: Result["streams"][number]) => x.material === "gasoil";
  const rows = result.streams.flatMap((x): Omit<Flow, "share">[] => {
    const make = (way: Flow["way"], other: string) => ({ id: `${way} ${x.id}`, way, name: x.name, place: other, placeName: nameOf(result, other), now: x.kbd, usual: x.base_kbd });
    if (isPool) return gasoil(x) ? [make("In", x.source), make("Out", x.target)] : [];
    return [...(x.target === place ? [make("In", x.source)] : []), ...(x.source === place ? [make("Out", x.target)] : [])];
  });
  // Streams of one material between the same two places are one line. The tank mixes its sources, so there they add up.
  const merged = new Map<string, Omit<Flow, "share">>();
  for (const r of rows) {
    const key = `${r.way} ${r.name} ${r.place}`, old = merged.get(key);
    merged.set(key, old ? { ...old, now: old.now + r.now, usual: old.usual + r.usual } : { ...r, id: key });
  }
  const shown = [...merged.values()].filter((r) => r.now >= LEAST || r.usual >= LEAST), total = (way: string) => shown.reduce((sum, r) => sum + (r.way === way ? r.now : 0), 0);
  return shown.map((r) => ({ ...r, share: total(r.way) ? (100 * r.now) / total(r.way) : 0 })).sort((a, b) => a.way.localeCompare(b.way) || Math.max(b.now, b.usual) - Math.max(a.now, a.usual));
}

/** Volume that the diagram does not draw: hydrogen, fuel gas, sulfur and the thin streams of the treaters. */
export const undrawn = (result: Result, drawn: ReadonlySet<string>) => result.streams.reduce((sum, x) => sum + (drawn.has(x.id) ? 0 : x.kbd), 0);

/** The three tables behind the diagram. */
export function tablesOf(result: Result): PanelData[] {
  const kbd = "kb/d";
  return [
    {
      name: `Products of ${result.plant.name}`, columns: [{ label: "Product" }, { label: "Usual run", unit: kbd }, { label: "Now", unit: kbd }, { label: "Change", unit: kbd }, { label: "Usual, of crude", unit: "%" }, { label: "Now, of crude", unit: "%" }, { label: "From your settings", unit: kbd }, { label: "From units that are out", unit: kbd }, { label: "From crude not run", unit: kbd }],
      rows: () => [...result.products, result.total].map((p) => [p.name, p.base_kbd, p.kbd, p.change_kbd, p.base_pct_of_crude, p.pct_of_crude, p.from_settings_kbd, p.from_units_kbd, p.from_crude_kbd]),
    },
    {
      name: "Units", columns: [{ label: "Unit" }, { label: "Capacity", unit: kbd }, { label: "Running", unit: "%" }, { label: "Highest rate", unit: kbd }, { label: "Usual charge", unit: kbd }, { label: "Charge now", unit: kbd }, { label: "Load now", unit: "%" }, { label: "Feed without room", unit: kbd }, { label: "Volume gain", unit: kbd }],
      rows: () => result.units.filter((u) => u.exists).map((u) => [u.name, u.capacity_kbd, u.running_pct, u.limit_kbd, u.base_charge_kbd, u.charge_kbd, u.load_pct, u.waiting_kbd, u.gain_kbd]),
    },
    {
      name: "Streams", columns: [{ label: "Stream" }, { label: "From" }, { label: "To" }, { label: "Usual run", unit: kbd }, { label: "Now", unit: kbd }],
      rows: () => result.streams.filter((x) => x.kbd >= LEAST || x.base_kbd >= LEAST).map((x) => [x.name, nameOf(result, x.source), nameOf(result, x.target), x.base_kbd, x.kbd]),
    },
  ];
}
