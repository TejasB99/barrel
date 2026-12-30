import type { Schema } from "@/api/client";
import type { Band, LineSeries } from "@/charts";
import { day, delta, NOT_AVAILABLE, NOT_REPORTED, num, shortDay } from "@/ui/format";

/** What the autopsy draws and lists. The server did the work: here its answer is only put in order. */

export type Report = Schema<"AutopsyReport">;
export type Step = Report["steps"][number];
export type Point = Step["data"][number];
export type Entry = Report["timeline"][number];
export type StepTable = Step["tables"][number];
type DataClass = Schema<"DataClass">;
type Values = readonly (number | null)[];

/** One figure around the event, ready to draw, with what it is compared with. */
export interface Figure {
  id: string;
  name: string;
  unit: string;
  data_class: DataClass;
  source: string;
  group: string;
  lines: LineSeries[];
  bands: Band[];
  values: Values;
  /** The expected path, or the last price before the event. */
  against: Values;
  /** In a few words: how far it went from there. */
  status: string;
}

const GROUPS: Record<string, string> = { stocks: "Stocks", production: "Production", utilization: "Refinery utilization", imports: "Imports", exports: "Exports", outflow: "Demand and outflow", demand: "Demand and outflow" };
const PRICES = "Prices";

function statusOf({ expected, judged, first, back }: Report["lines"][number]): string {
  if (!expected) return "Has no expected path";
  if (first) return `Left its path ${shortDay(first)}${back ? `, back ${shortDay(back)}` : ""}`;
  return judged ? "Stayed near its path" : "Shown, not judged";
}

/** The largest change of a price, as the step about prices gives it. */
function priceStatus(report: Report, id: string): string {
  const table = report.steps.find((s) => s.id === "prices")?.tables[0], row = table?.rows.find((r) => r.line === id);
  const column = table?.columns.findIndex((c) => c.label.startsWith("Largest change") && !c.unit) ?? -1, value = row?.cells[column]?.value ?? null;
  return value === null ? "Shown, not judged" : `Largest change ${delta(value, row!.unit ?? "")} ${row!.unit ?? ""}`;
}

/** Every figure of the report by its id: the weekly ones first, then the prices. */
export function figuresOf(report: Report): Map<string, Figure> {
  const all = new Map<string, Figure>(), { dates } = report;
  for (const l of report.lines) {
    const own: LineSeries = { id: "value", name: l.label, unit: l.unit, dates, values: l.values, colour: "--current", width: 2, data_class: l.data_class };
    all.set(l.id, {
      id: l.id, name: l.label, unit: l.unit, data_class: l.data_class, source: "EIA", group: GROUPS[l.measure] ?? "Other", values: l.values, against: l.expected ?? [], status: statusOf(l),
      lines: l.expected ? [{ id: "path", name: "Expected path", unit: l.unit, dates, values: l.expected, colour: "--ink-2", dash: true, width: 1.25 }, own] : [own],
      bands: l.low && l.high ? [{ id: "band", name: "80% range of the path", dates, low: l.low, high: l.high }] : [],
    });
  }
  for (const p of report.price_lines) {
    const before = p.values[p.base_index] ?? null, level = p.values.map((_, i) => (i >= p.base_index ? before : null)), base = p.days[p.base_index]!;
    all.set(p.id, {
      id: p.id, name: p.name, unit: p.unit, data_class: p.data_class, source: "EIA", group: PRICES, values: p.values, against: level, status: priceStatus(report, p.id), bands: [],
      lines: [{ id: "before", name: `${num(before, p.unit)} on ${day(base)}`, unit: p.unit, dates: p.days, values: level, colour: "--ink-2", dash: true, width: 1.25 }, { id: "value", name: p.name, unit: p.unit, dates: p.days, values: p.values, colour: "--current", width: 2, data_class: p.data_class }],
    });
  }
  return all;
}

/** The figure that a finding names first, or the first one of its step. The step opens with it, so that the chart shows what the words say. */
export function leadOf(finding: string, own: readonly Figure[]): Figure | null {
  const text = finding.toLowerCase(), named = own.map((f) => ({ f, at: text.indexOf(f.name.toLowerCase()) })).filter((x) => x.at >= 0);
  return named.sort((a, b) => a.at - b.at || b.f.name.length - a.f.name.length)[0]?.f ?? own[0] ?? null;
}

/** First and last date that a figure has within the weeks of the report. The chart runs from one to the other. */
export function spanOf(figure: Figure, report: Report): [string, string] {
  const from = report.dates[0]!, to = report.dates.at(-1)!, inside = figure.lines[0]!.dates.filter((d) => d >= from && d <= to);
  return [inside[0] ?? from, inside.at(-1) ?? to];
}

// Timeline

export type Lane = Entry["lane"];
/** The rows of the timeline, in the order in which news usually travels. */
export const LANES: { id: string; name: string; of: Lane[] }[] = [
  { id: "event", name: "Event", of: ["event", "source"] }, { id: "price", name: "Prices", of: ["price"] }, { id: "data", name: "Figures", of: ["data"] },
  { id: "signal", name: "Signals", of: ["signal"] }, { id: "recovery", name: "Recovery", of: ["recovery"] }, { id: "other", name: "Other news", of: ["other"] },
];
const NAMES: Record<Lane, string> = { event: "Event", source: "Source", data: "Figure", price: "Price", signal: "Signal", recovery: "Recovery", other: "Other news" };
export const laneName = (lane: Lane) => NAMES[lane];

/** Entries of one row and one day share a mark. The numbers point into the timeline. */
export interface Mark { date: string; entries: number[] }
export function marksOf(timeline: readonly Entry[]): { id: string; name: string; marks: Mark[] }[] {
  return LANES.flatMap(({ id, name, of }) => {
    const marks: Mark[] = [];
    timeline.forEach((e, i) => {
      if (!of.includes(e.lane)) return;
      const same = marks.find((m) => m.date === e.date);
      if (same) same.entries.push(i); else marks.push({ date: e.date, entries: [i] });
    });
    return marks.length ? [{ id, name, marks }] : [];
  });
}

/** The figure that an entry talks about: the one with the longest name in its text. */
export function figureOf(entry: Entry, figures: ReadonlyMap<string, Figure>): string | null {
  const text = entry.text.toLowerCase(), named = [...figures.values()].filter((f) => text.includes(f.name.toLowerCase()));
  return named.sort((a, b) => b.name.length - a.name.length)[0]?.id ?? null;
}

// Tables

/** Whether a column holds changes or distances, which carry a sign. */
export const isSigned = (step: string, label: string, unit: string | null) =>
  step === "comparison" ? unit !== null : unit === "times the usual" ? false : /^(Change|Difference|Gap|After \d+ days?|Largest change|Widest gap|Contribution)\b/.test(label) && !/week to$/.test(label);

/** The units of the columns that name none: one for the whole table, or some rows have another one. */
export const unitsOf = (t: StepTable): string[] => [...new Set(t.rows.flatMap((r) => (r.unit && t.columns.some((c, i) => !c.unit && typeof r.cells[i]?.value === "number") ? [r.unit] : [])))];
/** Dates as the rest of the tables write them: "22 Sep 2017" for "22 September 2017". */
export const shortDates = (text: string) => text.replace(/\b(January|February|March|April|June|July|August|September|October|November|December)(?= \d{4}\b)/g, (m) => m.slice(0, 3));

/** What an empty cell says, and why it is empty. Null for a cell that holds something. */
export function blankOf(label: string, cell: StepTable["rows"][number]["cells"][number] | undefined): { text: string; tip: string } | null {
  if (!cell || cell.value !== null || cell.text) return null;
  if (cell.data_class === "REPORTED") return { text: NOT_REPORTED, tip: "EIA did not report this figure." };
  return { text: NOT_AVAILABLE, tip: label === "Weeks open" ? "The gap was still open in the last week covered here." : "There is too little earlier data to work this out." };
}
/** Letters in the longer line of a heading on two lines, broken where that takes the least room. The unit stays in one piece. */
export function headLength(label: string, unit: string | null): number {
  const parts = [...label.split(" "), ...(unit ? [unit] : [])], size = (some: string[]) => some.join(" ").length;
  return Math.min(...parts.map((_, i) => Math.max(size(parts.slice(0, i)), size(parts.slice(i)))));
}

const DIGITS: Record<string, number> = { percentile: 0, days: 0, weeks: 0, times: 1, "times the band": 1, "times the usual": 1, points: 1 };
/** Decimals for units that only a report uses. */
export const digitsOf = (unit: string | null, value: number | null) => (unit === null || !(unit in DIGITS) ? undefined : Math.abs(value ?? 0) >= 100 ? 0 : DIGITS[unit]);
