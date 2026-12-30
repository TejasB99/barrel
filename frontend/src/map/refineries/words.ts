import { day, inSentence, month, num, publisher } from "../../ui/format";
import type { Card } from "../engine/types";
import { paddOf, REGIONS, isRegion } from "../flat/regions";
import type { ScenarioImpact } from "../inputs";
import { distils, type Refinery } from "./centres";
import { offline, type Runs } from "./light";
import { openOf, stillShare, type PlantReport, type Reports } from "./reports";
import type { Thing } from "./stands";

const NBSP = "\u00a0";
const whole = (value: number, unit: string) => `${num(value, "", 0)}${NBSP}${unit}`;
/** Capacity of one plant or of a small centre in full, of a large one in millions: "564,500 b/d", "2.6 MMb/d". */
export const amount = (bcd: number) => (bcd >= 1e6 ? `${num(bcd / 1e6, "", 1)}${NBSP}MMb/d` : whole(bcd, "b/d"));
const refineries = (n: number) => `${n} ${n === 1 ? "refinery" : "refineries"}`;

/** Line below a name on the map. A centre counts the refineries that have not closed. */
export function capacityLine(thing: Thing, reports: Reports): string {
  const { capacity, refineries: n } = openOf(thing, reports);
  if (thing.members.length > 1) return n ? `${amount(capacity)}, ${refineries(n)}` : "closed";
  return thing.capacity > 0 ? amount(thing.capacity) : "no crude unit";
}

/** The words of the refinery screen for the same states. */
const STATES = { normal: "Running normally", partial: "Partly shut", shutdown: "Shut" } as const;
/** "Closed Apr 2026", or "Closed by Nov 2026" where only the date of the report is known. */
const closing = ({ month: at, published }: PlantReport) => (at ? `Closed ${month(`${at}-01`)}` : published ? `Closed by ${month(published)}` : "Closed");
/** Line above the name of a plant that is known to be closed or in trouble: "Partly shut, 28 Dec 2026", with the date of the report. Null for one that runs normally. */
export function troubleLine(report: PlantReport): string | null {
  if (report.isClosed) return closing(report);
  return report.state === "normal" ? null : `${STATES[report.state]}${report.published ? `, ${day(report.published)}` : ""}`;
}

/** "Scenario: 250,000 b/d offline". The reported capacity stays beside it. */
export const outageLine = (thing: Thing, outages: Record<string, number>) => `Scenario: ${whole(offline(thing, outages), "b/d")} offline`;

/** Reported units by the names of `/api/map/refineries`, in the order in which crude passes through them. */
export const UNITS: readonly { id: string; name: string; unit: string }[] = [
  { id: "crude", name: "Crude distillation", unit: "b/d" },
  { id: "vacuum", name: "Vacuum distillation", unit: "b/sd" },
  { id: "coking", name: "Coking", unit: "b/sd" },
  { id: "visbreaking", name: "Visbreaking", unit: "b/sd" },
  { id: "catalytic_cracking", name: "Catalytic cracking", unit: "b/sd" },
  { id: "hydrocracking", name: "Hydrocracking", unit: "b/sd" },
  { id: "desulfurization", name: "Desulfurization", unit: "b/sd" },
  { id: "reforming", name: "Catalytic reforming", unit: "b/sd" },
  { id: "alkylation", name: "Alkylation", unit: "b/sd" },
  { id: "isomerization", name: "Isomerization", unit: "b/sd" },
  { id: "aromatics", name: "Aromatics", unit: "b/sd" },
  { id: "lubricants", name: "Lubricants", unit: "b/sd" },
  { id: "asphalt", name: "Asphalt", unit: "b/sd" },
  { id: "hydrogen", name: "Hydrogen", unit: "MMcf/d" },
  { id: "sulfur", name: "Sulfur recovery", unit: "short tons/d" },
];
/** Units that turn heavy oil into light products. A trader asks for these first. */
const CONVERSION = ["coking", "catalytic_cracking", "hydrocracking"];

/** Reported capacity of one unit, or null. */
export function capacityOf(plant: Refinery, unit: string): number | null {
  const value = unit === "crude" ? plant.capacity_bcd : unit === "hydrogen" ? plant.hydrogen_mmcfd : unit === "sulfur" ? plant.sulfur_std : plant.units_bsd[unit];
  return value ? value : null;
}
export const unitAmount = (plant: Refinery, { id, unit }: (typeof UNITS)[number]) => { const value = capacityOf(plant, id); return value === null ? "no data" : whole(value, unit); };

export interface Facts {
  thing: Thing;
  names: ReadonlyMap<string, string>;
  /** Capacity of the whole country, without plants that have closed. */
  total: number;
  source: string;
  runs: Runs;
  reports: Reports;
  scenario: ScenarioImpact | null;
  /** The server's remark on the list, for a view from before EIA published it. */
  note?: string | null;
}

/** Regional figure, clearly marked as one. It is what the lamps follow, where there are any. */
function runsRow(region: string, { percent, week }: Runs, isLit: boolean): Card["rows"][number] {
  const name = isRegion(region) ? REGIONS[region].name : region;
  return {
    name: `Utilization, ${name}`, value: percent === null ? "no data" : `${num(percent, "%")}%`,
    detail: `${week ? `Week of ${week}. ` : ""}Figure of the whole region${isLit ? ", and the brightness of its lamps" : ""}. EIA reports none for single plants.`,
  };
}

/** What a public report says about one plant since EIA made its list, in the words of the source. */
function statusRow(report: PlantReport): Card["rows"][number] {
  const { isClosed, state, text, publisher: by, published } = report, source = [by && publisher(by), published && day(published)].filter(Boolean).join(", ");
  // "Closed." says no more than the figure beside it.
  const said = isClosed ? "The plant stands dark, and no total counts it." : text ?? "";
  return { name: "Status", value: isClosed ? closing(report) : STATES[state], detail: `${said}${source && ` Source: ${source}`}`.trim() };
}

export function cardOf(facts: Facts): Card {
  const { thing, total, source, runs, reports, scenario } = facts, { members, capacity, idle } = thing, first = members[0]!, rows: Card["rows"] = [], report = members.length > 1 ? undefined : reports.get(first.id);
  const open = openOf(thing, reports), share = (bcd: number) => `${num((bcd / total) * 100, "%")}% of U.S. crude capacity`;
  if (members.length > 1) {
    const own = members.filter((m) => distils(m) && !open.closed.includes(m)), others = members.filter((m) => !distils(m)), shown = own.length > 6 ? own.slice(0, 5) : own, rest = own.slice(shown.length);
    rows.push({ name: "Crude capacity", value: amount(open.capacity), detail: share(open.capacity) });
    for (const m of shown) rows.push({ name: facts.names.get(m.id)!, value: whole(m.capacity_bcd, "b/d") });
    if (rest.length) rows.push({ name: `${rest.length} more`, value: whole(rest.reduce((sum, m) => sum + m.capacity_bcd, 0), "b/d"), detail: rest.map((m) => facts.names.get(m.id)!).join(", ") });
    if (open.closed.length) rows.push({ name: "Closed", value: whole(capacity - open.capacity, "b/d"), detail: `${open.closed.map((m) => `${facts.names.get(m.id)!}: ${inSentence(closing(reports.get(m.id)!))}`).join("; ")}. Not counted above` });
    if (others.length) rows.push({ name: "Also here", value: `${others.length} without a crude unit`, detail: others.map((m) => facts.names.get(m.id)!).join(", ") });
  } else {
    rows.push(capacity > 0 ? { name: "Crude capacity", value: whole(capacity, "b/d"), detail: report?.isClosed ? "Before it closed" : share(capacity) } : { name: "Crude capacity", value: "none", detail: "The report lists other units only" });
    for (const unit of UNITS) if (CONVERSION.includes(unit.id) && capacityOf(first, unit.id)) rows.push({ name: unit.name, value: unitAmount(first, unit) });
    if (report) rows.push(statusRow(report));
    else if (first.eia_class === "idle" && !idle) rows.push({ name: "In EIA's list", value: "idle" });
  }
  if (idle > 0) rows.push({ name: "Idle", value: idle >= capacity ? "all of it" : whole(idle, "b/d"), detail: idle >= capacity ? "The plant stands dark on the map" : undefined });
  rows.push(runsRow(thing.region, runs, stillShare(thing, reports) < 1));
  if (scenario && offline(thing, scenario.outages) > 0) {
    rows.push({ name: "Scenario", value: `${whole(offline(thing, scenario.outages), "b/d")} offline`, detail: `${scenario.name}. An assumption, not an observation` });
  }
  const region = isRegion(thing.region) ? `${paddOf(thing.region)} ${REGIONS[thing.region].name}` : thing.region;
  const drawing = members.length > 1 ? "One miniature for the units of all plants together. The arrangement, tanks and flares are illustrative." : "The units are as reported. Their arrangement, the tanks and the flare are illustrative.";
  return {
    title: members.length > 1 ? thing.name : first.name,
    subtitle: members.length > 1 ? `Refining centre, ${region}` : `${first.operator}, ${first.site}, ${first.state}`,
    evidence: "observed",
    note: facts.note ? `${facts.note} ${drawing}` : drawing,
    rows,
    period: `Capacity on ${day(first.capacity_date)}`,
    source: `${source}, released ${day(first.released)}`,
    action: members.length > 1 ? "Zoom to its refineries" : "Open refinery",
    ...(report?.url && { link: { name: report.publisher ? publisher(report.publisher) : "Source of the status", url: report.url } }),
  };
}
