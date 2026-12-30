import { addDays } from "@/app/periods";
import { atStart, num, shortDay } from "@/ui";
import type { Bar, Grades, RegionGrades, Year, YearRow } from "./data";
import { levelName, type Level } from "./limits";

export type Grade = Grades["grades"][number];
export interface Part { start: string; end: string; share: number | null }

/** Days in a row on which a region needs the same number of grades. */
export interface Count { start: string; end: string; count: number; atLeast: boolean }
/** The server also cuts where only the shares of the grades move. For the number alone those days belong together. */
function countsOf(periods: RegionGrades["periods"]): Count[] {
  const out: Count[] = [];
  for (const { start, end, count, at_least: atLeast } of periods) {
    const last = out.at(-1);
    if (last && last.count === count && last.atLeast === atLeast) last.end = end; else out.push({ start, end, count, atLeast });
  }
  return out;
}

/** One line of the calendar: a region with the number of grades it needs, an area with its limits, or a grade with the days on which a region needs it. */
export type Node =
  | { kind: "region"; id: string; name: string; share: number | null; periods: Count[] }
  | { kind: "area"; id: string; name: string; share: number | null; row: YearRow }
  | { kind: "grade"; id: string; name: string; share: number | null; grade: Grade | null; region: string; parts: Part[] };

/** The two figures of a region that belong to no grade. */
const NOT_KNOWN = "not-known", OUTSIDE = "outside";

/** The grades that a region needs through the year, in the order of the server's table. Days in a row with the same share make one bar. */
export function gradesOf(region: RegionGrades, table: readonly Grade[]): Extract<Node, { kind: "grade" }>[] {
  const partsOf = (share: (p: RegionGrades["periods"][number]) => number | null | undefined) => {
    const parts: Part[] = [];
    for (const p of region.periods) {
      const now = share(p), last = parts.at(-1);
      if (now === undefined) continue;
      if (last && last.share === now && addDays(last.end, 1) === p.start) last.end = p.end; else parts.push({ start: p.start, end: p.end, share: now });
    }
    return parts;
  };
  const line = (id: string, name: string, grade: Grade | null, parts: Part[]) => ({ kind: "grade" as const, id: `${region.id}/${id}`, name, share: null, grade, region: region.id, parts });
  const found = table.map((g) => line(g.id, g.name, g, partsOf((p) => { const use = p.grades.find((x) => x.id === g.id); return use ? use.share.value : undefined; })));
  const open = line(NOT_KNOWN, "Not known", null, partsOf((p) => (p.at_least ? p.unknown.value : undefined))), outside = line(OUTSIDE, "Outside the federal rule", null, partsOf((p) => p.outside.value || undefined));
  return [...found, open, outside].filter((n) => n.parts.length);
}
export const isOpenQuestion = (n: Extract<Node, { kind: "grade" }>) => n.id.endsWith(`/${NOT_KNOWN}`);

const ORDER: Level[] = ["refinery", "terminal", "retail"];
/** Refiners have the dates of terminals unless they have a line of their own. */
export const hasOwnLine = (row: YearRow) => row.bars.some((b) => b.level === "refinery");
export const whoHas = (bar: Bar, row: YearRow) => atStart(bar.level === "terminal" && !hasOwnLine(row) ? "refineries, importers and terminals" : levelName(bar.level));
export const daysText = ({ start, end }: { start: string; end: string }) => (start === end ? shortDay(start) : `${shortDay(start)} to ${shortDay(end)}`);

/** The year of an area in words, for the file and for a reader who cannot see the bars. */
export const yearText = (row: YearRow) =>
  row.bars.length ? ORDER.flatMap((level) => { const own = row.bars.filter((b) => b.level === level); return own.length ? [`${whoHas(own[0]!, row)}: ${own.map((b) => `${daysText(b)}, ${b.text}`).join("; ")}`] : []; }).join(". ") : "No summer limit in this year";
export const countText = (n: number, atLeast: boolean) => `${atLeast ? "at least " : ""}${n} ${n === 1 ? "grade" : "grades"}`;
export const textOf = (n: Node): string => (n.kind === "area" ? yearText(n.row)
  : n.kind === "region" ? n.periods.map((p) => `${daysText(p)}: ${countText(p.count, p.atLeast)}`).join("; ") : n.parts.map((p) => `${daysText(p)}: ${num(p.share, "%")}%`).join("; "));

/** The regions as rows, with the demand of their areas. */
export function regionsOf(year: Year, grades: Grades | undefined, nameOf: (id: string) => string): Extract<Node, { kind: "region" }>[] {
  const own = [...new Set(year.areas.map((a) => a.padd))].sort(), shares = (padd: string | null) => year.areas.filter((a) => padd === null || a.padd === padd).map((a) => a.share.value);
  const total = (values: (number | null)[]) => (values.some((v) => v === null) ? null : values.reduce<number>((a, b) => a + b!, 0));
  return [null, ...own].map((padd) => {
    const id = padd ?? "US";
    return { kind: "region", id, name: nameOf(id), share: total(shares(padd)), periods: countsOf(grades?.regions.find((r) => r.id === id)?.periods ?? []) };
  });
}
/** The largest markets first. */
export const areasOf = (year: Year, region: string) => year.areas.filter((a) => a.padd === region).sort((a, b) => (b.share.value ?? 0) - (a.share.value ?? 0)).map((row): Node => ({ kind: "area", id: row.id, name: row.label, share: row.share.value, row }));

/** "3 grades on 15 July from 2021 to 2025, at least 2 in 2026 and 3 in 2027." Years in a row with one number are told once. */
export function historyText(history: Grades["history"], region: string, name: string): string {
  const runs: { from: number; to: number; count: number; atLeast: boolean }[] = [];
  for (const h of history.filter((x) => x.region === region).sort((a, b) => a.year - b.year)) {
    const last = runs.at(-1);
    if (last && last.count === h.count && last.atLeast === h.at_least) last.to = h.year; else runs.push({ from: h.year, to: h.year, count: h.count, atLeast: h.at_least });
  }
  if (!runs.length) return "";
  const said = runs.map((r, i) => `${i ? `${r.atLeast ? "at least " : ""}${r.count}` : countText(r.count, r.atLeast)} ${r.from === r.to ? `in ${r.from}` : `from ${r.from} to ${r.to}`}`);
  return `${name} on 15 July: ${said.length > 1 ? `${said.slice(0, -1).join(", ")} and ${said.at(-1)}` : said[0]}.`;
}
