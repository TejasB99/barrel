import type { Schema } from "@/api/client";
import type { Scenario } from "@/app/scenario";
import { addDays } from "@/app/periods";
import { atStart, inSentence as lower, shortDay, shortSpan, withUnit } from "@/ui/format";

export type Shock = NonNullable<Scenario["shocks"]>[number];
export type Response = NonNullable<Scenario["responses"]>[number];
export type Options = Schema<"ScenarioOptions">;
export type ShockType = Shock["type"];
/** Any field of any shock or response. The form is drawn from the server's list, so it reads them by name. */
export type Fields = Record<string, unknown>;

export const FUEL: Record<string, string> = { GASOLINE: "gasoline", DISTILLATE: "distillate", JET: "jet fuel", CRUDE: "crude" };
export const PLACE: Record<string, string> = { US: "United States", P1: "East Coast", P2: "Midwest", P3: "Gulf Coast", P4: "Rocky Mountain", P5: "West Coast", ANY: "Other regions" };

/** "East Coast distillate". */
export const title = ({ region, product }: { region: string; product: string }) => `${PLACE[region] ?? region} ${FUEL[product] ?? product}`;

/** Decimals of an input. What the reader typed keeps its own. A longer figure was worked out, such as the answer of a reverse test, and gets the decimals that its unit has on screen. */
export const inputDigits = (value: number): number | undefined => { const n = (String(Math.round(Math.abs(value) * 1e4) / 1e4).split(".")[1] ?? "").length; return n > 2 ? undefined : n; };
/** A figure as the user entered it: "300 kb/d" and "2.5%", with no decimals added. */
export const entered = (value: number, unit: string) => withUnit(value, unit, inputDigits(value));

/** "Other regions to East Coast" goes on in small letters after a size. Names of places keep their capitals. */
const inSentence = (place: string) => (/^(Other|Every|Chosen) /.test(place) ? lower(place) : place);

/** How large a shock is, in one figure. `plant` gives the capacity of a refinery by its id, if the list is here. */
export function sizeText(s: Shock, plant: (id: string) => number | undefined = () => undefined): string {
  const kbd = "refinery_id" in s && s.refinery_id ? plant(s.refinery_id) : undefined;
  switch (s.type) {
    case "refinery_outage": return kbd ? entered(Math.round((kbd * s.share_pct) / 100), "kb/d") : s.refinery_id ? (s.share_pct === 100 ? "All of it" : `${entered(s.share_pct, "%")} of it`) : s.capacity_kbd ? entered((s.capacity_kbd * s.share_pct) / 100, "kb/d") : "No size yet";
    case "unit_outage": return s.capacity_kbd ?? kbd ? `${entered(Math.round((s.capacity_kbd ?? kbd)!), "kb/d")} plant` : s.refinery_id ? "Real plant" : "No plant yet";
    case "utilization_cut": return `${entered(s.points, "")} points`;
    case "import_delay": return `${entered(s.delay_days, "days")} late`;
    case "cold_snap": return `${entered(s.degrees, "")} °F colder`;
    case "hurricane": return s.refinery_ids?.length ? `${s.refinery_ids.length} ${s.refinery_ids.length === 1 ? "plant" : "plants"}` : `${entered(s.refining_pct, "%")} of runs`;
    case "spec_transition": return `${entered(s.output_pct, "%")} of output`;
    case "corridor_cut": case "import_cut": return `\u2212${entered(s.size, s.unit)}`;
    default: return `${s.size > 0 ? "+" : ""}${entered(s.size, s.unit)}`;
  }
}

/** Where it happens, and to which product. */
export function placeText(s: Shock, plant: (id: string) => string | undefined = () => undefined): string {
  switch (s.type) {
    case "refinery_outage": case "unit_outage": return (s.refinery_id && (plant(s.refinery_id) ?? "Chosen refinery")) || PLACE[s.region]!;
    case "corridor_cut": return `${PLACE[s.origin]} to ${PLACE[s.destination]}, ${FUEL[s.product]}`;
    case "utilization_cut": case "hurricane": return PLACE[s.region]!;
    case "spec_transition": return `${PLACE[s.region]}, gasoline`;
    default: return `${PLACE[s.region]}, ${FUEL[s.product]}`;
  }
}

/** When it happens, and how the flow comes back. */
export function timeText(s: Shock): string {
  const days = s.start ? shortSpan(s.start, addDays(s.start, s.days - 1)) : `${s.days} days`;
  return s.recovery === "immediate" || !s.recovery_days ? days : `${days}, then ${s.recovery_days} days to recover`;
}

/** Everything that goes wrong in a scenario, in one line. One shock is told in full, several are named. */
export function shocksText(spec: Scenario): string {
  const on = (spec.shocks ?? []).filter((x) => x.enabled !== false), [first] = on;
  if (!first) return "No shock";
  if (on.length === 1) return `${sizeText(first)}, ${inSentence(placeText(first))}, ${timeText(first)}`;
  const starts = on.flatMap((x) => (x.start ? [x.start] : [])).sort();
  return `${on.length} shocks${starts[0] ? ` from ${shortDay(starts[0])}` : ""}: ${on.map((x) => x.label || placeText(x)).join(", ")}`;
}

/** Does this region send more of a product to the other one than it gets? Then a response keeps barrels at home instead of bringing more in. */
export function shipsOut(options: Options | undefined, region: string, partner: string, product: string): boolean {
  const rate = (from: string, to: string) => options?.corridors.find((c) => c.origin === from && c.destination === to && c.product === product)?.rate ?? 0;
  return rate(region, partner) > rate(partner, region);
}

/** What a response does, in the words that the server uses. */
export function responseText(r: Response, options?: Options): string {
  const fuel = FUEL[r.product]!, here = PLACE[r.region]!, there = r.partner && r.partner !== r.region ? PLACE[r.partner]! : null, isLess = !!r.partner && shipsOut(options, r.region, r.partner, r.product);
  const the = (place: string) => `the ${place}${place === "Rocky Mountain" ? " region" : ""}`;
  if (r.type === "receipts") return !there ? `More ${fuel} from another region to ${the(here)}` : isLess ? `Less ${fuel} from ${the(here)} to ${the(there)}` : `More ${fuel} from ${the(there)} to ${the(here)}`;
  if (r.type === "runs") return !there ? `Higher ${here} refinery runs, for ${fuel}` : isLess ? `Higher ${there} refinery runs, so that ${the(here)} ships less ${fuel} there` : `Higher ${there} refinery runs, to send more ${fuel} to ${the(here)}`;
  return atStart(r.type === "imports" ? `more ${here} ${fuel} imports` : r.type === "exports" ? `fewer ${here} ${fuel} exports` : `lower ${here} ${fuel} demand`);
}

/** Baseline flow behind a size in kb/d, so that a share and a rate can be compared. Null when nothing is known. */
export function flowBehind(s: Shock, options: Options | undefined): number | null {
  if (!options) return null;
  if (s.type === "corridor_cut") {
    const lanes = options.corridors.filter((c) => c.destination === s.destination && c.product === s.product && (s.origin === "ANY" || c.origin === s.origin));
    return lanes.reduce((sum, c) => sum + c.rate * (s.mode === "all" ? 1 : (c[s.mode] ?? 0) / 100), 0) || null;
  }
  if (s.type !== "import_cut" && s.type !== "export_change" && s.type !== "demand_change" && s.type !== "supply_change") return null;
  const f = options.flows.find((x) => x.region === s.region && x.product === s.product);
  if (!f) return null;
  const all = s.type === "import_cut" ? f.imports : s.type === "export_change" ? f.exports : s.type === "demand_change" ? f.demand : s.line === "all" ? f.production + f.imports + f.receipts : f[s.line];
  return all > 0 ? all : null;
}
export const FLOW_NAME: Partial<Record<ShockType, string>> = { corridor_cut: "movement on this route", import_cut: "imports", export_change: "exports", demand_change: "demand", supply_change: "supply" };
