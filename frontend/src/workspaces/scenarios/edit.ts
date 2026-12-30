import { daysBetween } from "@/app/periods";
import type { Scenario, ScenarioResult } from "@/app/scenario";
import { responsesOf } from "./data";
import type { Fields, Response, Shock } from "./words";

/**
 * Every change of the inputs. A figure has one home: the size of a shock lives in the shock and the delay of a response
 * in the response, also when the reader changes it in the table of assumptions. Only what has no field of its own, and
 * the range around a value, goes into `overrides`. So the list on the left and the table can never tell two stories.
 */
type Override = NonNullable<Scenario["overrides"]>[number];
export type Range = Partial<Record<"low" | "central" | "high", number | null>>;

/** The last part of an assumption's id, and the field behind it. */
const FIELDS: Record<string, string> = {
  days: "days", share: "share_pct", delay: "delay_days", recovery_days: "recovery_days", other_recovery_days: "other_recovery_days", refining: "refining_pct", imports: "imports_pct", exports: "exports_pct",
  demand: "demand_pct", field: "crude_output_pct", movements: "movements_pct", output: "output_pct", utilization: "utilization_pct", ramp: "ramp_days", limit: "limit_kbd",
};
/** The size of a shock has another field in some types. */
const SIZES = ["capacity_kbd", "size", "points", "degrees"];

export interface Home { list: "shock" | "response"; id: string; field: string; item: Shock | Response }

/** The field that holds the central value of an assumption. Null if it has none, such as a yield, or the published capacity of a chosen refinery. */
export function homeOf(id: string, spec: Scenario, result: ScenarioResult | null): Home | null {
  const [, list, owner, key] = /^(shock|response)\.(.+)\.([a-z_]+)$/.exec(id) ?? [];
  if (!list || !owner || !key) return null;
  const item = list === "shock" ? spec.shocks?.find((x) => x.id === owner) : responsesOf(spec, result).find((x) => x.spec.id === owner)?.spec;
  if (!item) return null;
  const all = item as unknown as Fields, field = key === "size" ? SIZES.find((f) => typeof all[f] === "number") : FIELDS[key];
  return field && field in all ? { list: list as Home["list"], id: owner, field, item } : null;
}

/** Keep fields that depend on each other in step: a recovery that takes time needs a length, and one at once has none. */
export function settle(shock: Shock, patch: Fields): Fields {
  if ("recovery" in patch) return { ...patch, recovery_days: patch.recovery === "immediate" ? 0 : shock.recovery_days || 14 };
  if (patch.destination && "origin" in shock && patch.destination === shock.origin) return { ...patch, origin: "ANY" };
  if (patch.origin && "destination" in shock && patch.origin === shock.destination) return {};
  return patch;
}

/** Days shown after the last recovery, and the most that BARREL can project. */
const AFTER = 30, MOST = 364;
/** The days shown reach past every shock and its recovery. The server would refuse a shock that starts after them. */
export function reach(spec: Scenario, origin: string): Scenario {
  const ends = (spec.shocks ?? []).flatMap((x) => (x.enabled !== false && x.start ? [daysBetween(origin, x.start) + x.days - 1 + x.recovery_days] : [])), last = Math.max(0, ...ends);
  return last > spec.horizon_days ? { ...spec, horizon_days: Math.min(last + AFTER, MOST) } : spec;
}

const isEmpty = (o: Override) => o.low == null && o.central == null && o.high == null;
const drop = (spec: Scenario, owner: string): Scenario => (spec.overrides?.some((o) => o.id.startsWith(owner)) ? { ...spec, overrides: spec.overrides.filter((o) => !o.id.startsWith(owner)) } : spec);

/** A range that the reader gave goes when the value moves out of it, or when the value now counts something else. */
function loosen(spec: Scenario, result: ScenarioResult | null, owner: string, patch: Fields): Scenario {
  if (!spec.overrides?.some((o) => o.id.startsWith(owner))) return spec;
  const fits = (o: Override) => {
    if (!o.id.startsWith(owner)) return true;
    const home = homeOf(o.id, spec, result), v = home && patch[home.field];
    if (!home || (home.field === "size" && "unit" in patch)) return false;
    return !(home.field in patch) || (typeof v === "number" && (o.low ?? v) <= v && v <= (o.high ?? v));
  };
  return { ...spec, overrides: spec.overrides.filter(fits) };
}

export const putShock = (spec: Scenario, result: ScenarioResult | null, id: string, patch: Fields): Scenario => {
  const all = Object.assign({}, ...(spec.shocks ?? []).filter((x) => x.id === id).map((x) => settle(x, patch))) as Fields;
  return loosen({ ...spec, shocks: spec.shocks?.map((x) => (x.id === id ? ({ ...x, ...all } as Shock) : x)) }, result, `shock.${id}.`, all);
};
export const takeShock = (spec: Scenario, id: string): Scenario => drop({ ...spec, shocks: spec.shocks?.filter((x) => x.id !== id) }, `shock.${id}.`);

/** Changing one suggestion makes the whole list the reader's own. */
export const putResponse = (spec: Scenario, result: ScenarioResult | null, id: string, patch: Fields): Scenario =>
  loosen({ ...spec, responses: responsesOf(spec, result).map(({ spec: r }) => (r.id === id ? ({ ...r, ...patch } as Response) : r)) }, result, `response.${id}.`, patch);
export const takeResponse = (spec: Scenario, result: ScenarioResult | null, id: string): Scenario => drop({ ...spec, responses: responsesOf(spec, result).flatMap(({ spec: r }) => (r.id === id ? [] : [r])) }, `response.${id}.`);

/** Change the low, central or high value of an assumption. `null` goes back to BARREL's own value. */
export function putAssumption(spec: Scenario, result: ScenarioResult | null, id: string, value: Range): Scenario {
  const home = "central" in value ? homeOf(id, spec, result) : null;
  if (home) return (home.list === "shock" ? putShock : putResponse)(spec, result, home.id, { [home.field]: value.central });
  const next: Override = { ...(spec.overrides?.find((o) => o.id === id) ?? { id }), ...value }, { central } = value;
  if (typeof central === "number") {
    if (typeof next.low === "number" && next.low > central) next.low = null;
    if (typeof next.high === "number" && next.high < central) next.high = null;
  }
  const others = (spec.overrides ?? []).filter((o) => o.id !== id);
  return { ...spec, overrides: isEmpty(next) ? others : [...others, next] };
}
