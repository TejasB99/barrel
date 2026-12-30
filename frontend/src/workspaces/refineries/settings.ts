import type { PostBody } from "@/api/client";

/** One plant for the process model and its margin: a refinery, all refineries of a region added together, or the average US plant of a type. */
export interface Subject { kind: "refinery" | "region" | "type"; id: string }
export type TypeId = NonNullable<PostBody<"/api/refining/run">["type"]>;

/** What the reader changed in a run. Anything absent keeps the usual value. */
export interface Run {
  /** Crude run in percent of calendar-day capacity, or in thousand barrels a day. */
  rate?: { unit: "pct" | "kbd"; value: number };
  crude?: string;
  /** Percent of a unit that still runs. */
  running: Record<string, number>;
  /** The reader's own highest rate of a unit, thousand barrels a day. */
  limits: Record<string, number>;
  /** From -100, the most gasoline, to 100, the most diesel. */
  shift: number;
  /** Extra volume gain in percent of crude. */
  gain: number;
  /** Values of single assumptions of the model. */
  own: Record<string, number>;
}

export const COSTS = ["transport", "gas", "power", "operating", "variable_pct", "turnaround", "credits"] as const;
export type CostId = (typeof COSTS)[number];
/** The reader's own prices, yields and costs. */
export interface Money { prices: Record<string, number>; yields: Record<string, number>; costs: Partial<Record<CostId, number>>; days: number }

export const USUAL: Run = { running: {}, limits: {}, shift: 0, gain: 0, own: {} };
export const NO_MONEY: Money = { prices: {}, yields: {}, costs: {}, days: 1 };

/** How many things differ from the usual run. */
export const changesIn = (r: Run) => Number(!!r.rate) + Number(!!r.crude) + Number(r.shift !== 0) + Number(r.gain !== 0) + Object.keys(r.running).length + Object.keys(r.limits).length + Object.keys(r.own).length;
export const editsIn = (m: Money) => Object.keys(m.prices).length + Object.keys(m.yields).length + Object.keys(m.costs).length + Number(m.days !== 1);

// The address bar. A star separates the parts, because ids of the model contain dots, dashes and underscores.

const text = (value: number) => String(Number(value.toFixed(5)));
const pairs = (letter: string, values: Record<string, number>) => Object.keys(values).sort().map((id) => `${letter}.${id}-${text(values[id]!)}`);
const PART = /^([a-z]+)(?:\.([A-Za-z0-9_.]+))?-(-?\d*\.?\d+|[a-z0-9_]+)$/;

function* partsOf(source: string): Generator<{ name: string; id: string | undefined; raw: string; value: number }> {
  for (const part of source.split("*")) {
    const [, name, id, raw] = PART.exec(part) ?? [];
    if (name && raw) yield { name, id, raw, value: Number(raw) };
  }
}

export function formatRun(r: Run): string {
  return [
    ...(r.rate ? [`${r.rate.unit}-${text(r.rate.value)}`] : []), ...(r.crude ? [`crude-${r.crude}`] : []), ...pairs("on", r.running), ...pairs("max", r.limits),
    ...(r.shift ? [`shift-${text(r.shift)}`] : []), ...(r.gain ? [`gain-${text(r.gain)}`] : []), ...pairs("set", r.own),
  ].join("*");
}

/** Parts that make no sense are left out. The server checks the values and says what is wrong with them. */
export function parseRun(source: string): Run {
  const r: Run = { running: {}, limits: {}, shift: 0, gain: 0, own: {} };
  for (const { name, id, raw, value } of partsOf(source)) {
    if (name === "crude" && !id) { r.crude = raw; continue; }
    if (!Number.isFinite(value)) continue;
    if ((name === "pct" || name === "kbd") && !id) r.rate = { unit: name, value };
    else if (name === "shift" && !id) r.shift = value;
    else if (name === "gain" && !id) r.gain = value;
    else if (name === "on" && id) r.running[id] = value;
    else if (name === "max" && id) r.limits[id] = value;
    else if (name === "set" && id) r.own[id] = value;
  }
  return r;
}

export const formatMoney = (m: Money): string => [...pairs("p", m.prices), ...pairs("y", m.yields), ...pairs("c", m.costs as Record<string, number>), ...(m.days === 1 ? [] : [`days-${m.days}`])].join("*");
export function parseMoney(source: string): Money {
  const m: Money = { prices: {}, yields: {}, costs: {}, days: 1 };
  for (const { name, id, value } of partsOf(source)) {
    if (!Number.isFinite(value)) continue;
    if (name === "p" && id) m.prices[id] = value;
    else if (name === "y" && id) m.yields[id] = value;
    else if (name === "c" && id && (COSTS as readonly string[]).includes(id)) m.costs[id as CostId] = value;
    else if (name === "days" && !id && Number.isInteger(value) && value > 0) m.days = value;
  }
  return m;
}

/** One value in the address holds 300 characters. Longer text continues in "run2", "run3" and so on, cut between two parts. */
const ROOM = 280;
export function chunks(source: string): string[] {
  const out: string[] = [];
  for (const part of source ? source.split("*") : []) {
    const last = out.at(-1);
    if (last !== undefined && last.length + part.length + 1 <= ROOM) out[out.length - 1] = `${last}*${part}`; else out.push(part);
  }
  return out;
}
const isPieceOf = (name: string, key: string) => key === name || (key.startsWith(name) && /^\d+$/.test(key.slice(name.length)));
export const readLong = (params: Record<string, string>, name: string): string =>
  Object.keys(params).filter((k) => isPieceOf(name, k)).sort((a, b) => a.length - b.length || (a < b ? -1 : 1)).map((k) => params[k]!).join("*");
export function writeLong(params: Record<string, string>, name: string, source: string): Record<string, string> {
  const rest = Object.fromEntries(Object.entries(params).filter(([k]) => !isPieceOf(name, k)));
  return { ...rest, ...Object.fromEntries(chunks(source).map((c, i) => [i ? `${name}${i + 1}` : name, c])) };
}

/** What still means the same at another plant. Barrels a day belong to one plant, and percentages fit all of them. */
export const portable = ({ rate, limits: _, ...rest }: Run): Run => ({ ...rest, limits: {}, ...(rate?.unit === "pct" && { rate }) });

// The questions for the server

/** The plant as the "plant" part of the address: "bayway-nj", "RD_3B" or "type-complex". */
export const subjectText = (s: Subject) => (s.kind === "type" ? `type-${s.id}` : s.id);
export function parseSubject(source: string): Subject | null {
  if (!source) return null;
  if (source.startsWith("type-")) return { kind: "type", id: source.slice(5) };
  return /^(US|P\d|RD_[A-Z0-9]+)$/.test(source) ? { kind: "region", id: source } : { kind: "refinery", id: source };
}

/** The size of a type of plant until the reader gives one, in thousand barrels a day. */
export const TYPE_SIZE = 100;
const plantOf = (s: Subject, size: number) => ({ size_kbd: s.kind === "type" ? size : TYPE_SIZE, ...(s.kind === "refinery" ? { refinery: s.id } : s.kind === "region" ? { region: s.id } : { type: s.id as TypeId }) });

export const runBody = (s: Subject, size: number, r: Run): PostBody<"/api/refining/run"> => ({
  ...plantOf(s, size), ...(r.rate && (r.rate.unit === "pct" ? { utilization_pct: r.rate.value } : { crude_kbd: r.rate.value })), ...(r.crude && { crude: r.crude }),
  running_pct: r.running, limits_kbd: r.limits, shift_pct: r.shift, extra_gain_pct: r.gain, overrides: r.own,
});

export const moneyBody = (s: Subject, size: number, r: Run, { prices, yields, costs, days }: Money): PostBody<"/api/refining/economics"> => ({ ...runBody(s, size, r), prices, yields, turnaround: 0, ...costs, days });
