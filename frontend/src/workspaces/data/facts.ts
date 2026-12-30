import type { Schema } from "@/api/client";
import { SNAPSHOT } from "@/api/snapshot";
import type { Calculation } from "@/app/store";
import { atStart, day, delta, inSentence, month, num, period } from "@/ui/format";

export type Source = Schema<"Source">;
export type Collected = Schema<"CollectedFacts">;
export type Cell = Schema<"CoverageCell">;

const MINUTE = 60_000, HOUR = 60 * MINUTE, DAY = 24 * HOUR;
const plural = (n: number, one: string) => `${num(n, "", 0)} ${one}${n === 1 ? "" : "s"}`;

// --- ages and times -------------------------------------------------------------------

/** How old something is, in its largest useful unit. Of some sources only the day is known. */
export function age(iso: string, now: number): string {
  if (iso.length === 10) { const days = Math.floor((now - Date.parse(`${iso}T00:00:00`)) / DAY); return days < 1 ? "today" : `${days} d ago`; }
  const ms = now - Date.parse(iso);
  if (ms < HOUR) return `${Math.max(0, Math.floor(ms / MINUTE))} min ago`;
  if (ms < 2 * DAY) return `${Math.floor(ms / HOUR)} h ago`;
  return `${Math.floor(ms / DAY)} d ago`;
}

/** A length of time to the second: "12 s", "6 min 54 s". */
export function lasted(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}

// --- sources --------------------------------------------------------------------------

/** What brings new figures: a button on a computer, and a program that runs every day behind the public site. */
const REFRESH = SNAPSHOT ? "The daily update" : "A refresh";
/** How a source reaches the screen, in the order of the table. */
export const ROLES = {
  dataset: { name: "Dataset", about: `Its figures are in the dataset. ${REFRESH} asks for a newer copy.` },
  live: { name: "Live", about: SNAPSHOT ? "Only BARREL on your own computer asks for it. This public site loads nothing from other websites." : "BARREL asks for it while somebody looks at the map, at most once in 15 minutes." },
  map: { name: "Map", about: "It draws part of the map. This copy stays the same until somebody builds the map again." },
  reference: { name: "Reference", about: `An AI agent read values in it and wrote them into a reference file. ${REFRESH} does not change it.` },
  collected: { name: "By hand", about: `An AI agent read these facts on public pages and wrote them into a file. Each fact names its page, so you can check it. ${REFRESH} does not change them.` },
  optional: { name: "Optional", about: "BARREL works without it." },
  planned: { name: "Not used", about: "BARREL does not use it yet." },
  withheld: { name: "Not shown", about: "Its figures belong to somebody else, so this public edition leaves them out." },
  rejected: { name: "Left out", about: "BARREL looked at it and decided against it." },
} as const;
export type Role = keyof typeof ROLES;

/** Whether the data may be part of a product that is sold, and where that answer stands between free and unclear. */
export const RESALE: Record<string, [answer: string, rank: number, meaning: string]> = {
  yes: ["Yes", 0, "The terms allow it."],
  yes_with_attribution: ["With credit", 1, "The terms allow it if you name the source."],
  "without prices": ["In part", 2, "Only without the prices in it, which can belong to private services."],
  restricted: ["Restricted", 3, "Its owner limits what you may do with it. Read the licence before you pass it on."],
  unknown: ["Not clear", 4, "The publisher does not say. Ask before you pass it on."],
  no: ["No", 5, "It belongs to somebody else."],
};

export type Mark = "ok" | "partial" | "down" | "none";

/** The status word of a source with the colour of its mark. Only a source that can go out of date gets one. */
export function standing(s: Source, isLate: boolean): { word: string; mark: Mark; isDue?: boolean } {
  if (s.problem) return { word: "Older copy", mark: "partial" };
  if (s.id === "eia_pet" && isLate) return { word: "Update due", mark: "partial", isDue: true };
  return { word: atStart(s.status), mark: s.role === "dataset" || (s.role === "live" && !SNAPSHOT) ? "ok" : "none" };
}

const editionsOf = (s: Source) => [...new Set(s.map_layers.flatMap((l) => (l.edition ? [l.edition] : [])))];

/** What time the content of a source describes: the newest figure in the dataset, the editions on the map, or else what its entry says. */
export const covers = (s: Source): string => s.newest ?? (editionsOf(s).join("; ") || (s.historical_coverage ?? ""));

/** The first statement of a text. In a table, "1895 to last month. BARREL uses it from 1991." needs only its first four words. */
export const first = (text: string) => /^.*?[a-z0-9)](?=[.;] )/.exec(text)?.[0] ?? text;

/** The same in a few words, for a table. Layers of several ages say from when to when. */
export function coversInShort(s: Source): string {
  if (s.newest) return s.newest.replace(/\bWeek to\b/, "Week").replace(/\bmonth of\b/, "month");
  const editions = [...new Set(editionsOf(s).map(first))];
  if (editions.length < 2) return first(editions[0] ?? covers(s));
  const years = editions.map((e) => (e.match(/\b(?:19|20)\d\d\b/g) ?? []).map(Number)), from = Math.min(...years.flat()), to = Math.max(...years.flat());
  return years.some((y) => !y.length) ? `${editions.length} editions, by layer` : from === to ? `${to}, by layer` : `${from} to ${to}, by layer`;
}

const OWNERS: [name: string, short: string][] = [
  ["U.S. Energy Information Administration", "EIA"], ["National Oceanic and Atmospheric Administration", "NOAA"], ["U.S. Geological Survey", "USGS"], ["U.S. Census Bureau", "Census Bureau"], ["U.S. Army Corps of Engineers", "Army Corps"],
  ["U.S. Department of Transportation", "DOT"], ["U.S. Department of Energy", "DOE"], ["U.S. Department of the Treasury", "Treasury"], ["U.S. Department of Agriculture", "USDA"], ["U.S. Environmental Protection Agency", "EPA"],
];
/** A publisher by the name that the trade uses, without its divisions and remarks. */
export const owner = (name: string) => first(OWNERS.reduce((text, [long, short]) => text.replaceAll(long, short), name)).split(", ")[0]!;

/** Sizes of files in one unit. Thousands of bytes serve a list of small ones better than "0.0". */
export function sizes(megabytes: (number | null)[]): { unit: string; text: (mb: number | null) => string } {
  const known = megabytes.filter((x) => x !== null), isSmall = Math.max(0, ...known) < 1, digits = isSmall ? 0 : known.some((x) => x < 0.1) ? 2 : 1;
  return { unit: isSmall ? "kB" : "MB", text: (mb) => (mb === null ? "" : num(isSmall ? Math.max(1, mb * 1000) : mb, "", digits)) };
}

/** What the last retrieval of a source means. */
export const RETRIEVED: Record<string, string> = { download: "This was its newest copy.", map: "The map was built from it on that day." };

// --- coverage -------------------------------------------------------------------------

const START = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);

/** The first and last day of a reporting period, as times. A week ends on its date, and so does a month. */
export function extent(iso: string, freq: string): [from: number, to: number] {
  const end = START(iso), d = new Date(end);
  return [freq === "M" ? Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1) : end - 6 * DAY, end + DAY];
}

/** Where the shared time axis starts: a five-year mark before the first regional series. The US goes back much further. */
export function axisStart(cells: Cell[]): number {
  const years = (all: Cell[]) => all.flatMap((c) => (c.start ? [Number(c.start.slice(0, 4))] : [])), regional = years(cells.filter((c) => c.region !== "US")), any = regional.length ? regional : years(cells);
  return any.length ? Math.floor(Math.min(...any) / 5) * 5 : 1980;
}

export interface Axis { from: number; to: number }

/** The bar of a cell, the holes in it, and the dates on which EIA changed what the line holds, in pixels of a track that is `width` wide. A hole is at least one pixel, or nobody would see it. */
export function bar(cell: Cell, freq: string, axis: Axis, width: number): { start: number; end: number; holes: [x: number, width: number][]; changes: number[] } {
  const at = (t: number) => Math.min(1, Math.max(0, (t - axis.from) / (axis.to - axis.from))) * width;
  if (!cell.start || !cell.end) return { start: 0, end: 0, holes: [], changes: [] };
  const holes = (cell.gaps ?? []).map((g): [number, number] => { const a = at(extent(g.start, freq)[0]); return [a, Math.max(1, at(extent(g.end, freq)[1]) - a)]; });
  return { start: at(extent(cell.start, freq)[0]), end: at(extent(cell.end, freq)[1]), holes, changes: cell.changes.map((c) => at(START(c.date))) };
}

export interface Tile { iso: string; year: number; slot: number; state: "figure" | "blank" | "silent" }

/** Every period from the first figure to the newest period, one tile each. Months have 12 places in a year and weeks have 53. */
export function tiles(cell: Cell, freq: string, latest: string): Tile[] {
  if (!cell.start || !cell.end) return [];
  const blanks = (cell.gaps ?? []).map((g) => [g.start, g.end] as const), out: Tile[] = [];
  for (let iso = cell.start; iso <= latest; iso = next(iso, freq)) {
    const d = new Date(START(iso)), year = d.getUTCFullYear();
    out.push({ iso, year, slot: freq === "M" ? d.getUTCMonth() : Math.floor((START(iso) - Date.UTC(year, 0, 1)) / (7 * DAY)), state: iso > cell.end ? "silent" : blanks.some(([a, b]) => iso >= a && iso <= b) ? "blank" : "figure" });
  }
  return out;
}

const next = (iso: string, freq: string) => {
  const d = new Date(START(iso));
  return new Date(freq === "M" ? Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 2, 0) : START(iso) + 7 * DAY).toISOString().slice(0, 10);
};

/** What a cell of the matrix says: when the line starts, or from when to when it ran. */
export function span(c: Cell): string {
  if (c.status === "none" || !c.start || !c.end) return "n/a";
  const [from, to] = [c.start.slice(0, 4), c.end.slice(0, 4)];
  return c.status !== "ended" ? month(c.start) : from === to ? `${from} only` : `${from} to ${to}`;
}

const word = (freq: string) => (freq === "M" ? "month" : "week");
/** The first period of a new definition, as people name it. */
export const since = (iso: string, freq: string) => (freq === "M" ? month(iso) : day(iso));

/** One cell in a sentence, for the tooltip and for a screen reader. */
export function inWords(c: Cell, freq: string): string {
  if (c.status === "none" || !c.start || !c.end) return c.reason ?? "EIA does not publish this combination.";
  const holes = c.missing ? ` ${atStart(plural(c.missing, word(freq)))} without a figure.` : ` No ${word(freq)} is missing.`;
  const changes = c.changes.length ? ` EIA changed what it holds ${freq === "M" ? "in" : "on"} ${c.changes.map((x) => since(x.date, freq)).join(" and ")}.` : "";
  return `${period(c.start, freq)} to ${period(c.end, freq)}.${holes}${changes}`;
}

/** The gaps of a line, longest first: "Oct 1990 to Feb 1992, 17 months". */
export function longest(c: Cell, freq: string, most: number): string[] {
  return [...(c.gaps ?? [])].sort((a, b) => b.periods - a.periods || (a.start < b.start ? 1 : -1)).slice(0, most)
    .map((g) => (g.periods === 1 ? period(g.start, freq) : `${period(g.start, freq)} to ${period(g.end, freq)}, ${plural(g.periods, word(freq))}`));
}

/** From so many blanks on, a line has a hole that matters. */
export const MANY = 12;

/** Crude oil and blending components have no demand of their own. EIA gives them a line for it all the same, and most of its figures are zero. */
const isEmptyDemand = (c: Cell) => c.component === "product_supplied" && c.zeros > c.observations / 2;

/**
 * The cell to show before the reader has chosen one: the line with the most blanks in this region, or else the first that exists.
 * Of a product with parts, such as gasoline, it is a line of the first part with a real hole, so it stands near the top of the table.
 */
export function firstCell(cells: Cell[], region: string): Cell | undefined {
  const real = cells.filter((c) => c.status !== "none" && !isEmptyDemand(c)), here = real.filter((c) => c.region === region), all = here.length ? here : real;
  const product = (all.find((c) => c.missing >= MANY) ?? all[0])?.product;
  return all.filter((c) => c.product === product).sort((a, b) => b.missing - a.missing || b.silent - a.silent)[0];
}

export const cellId = (c: Pick<Cell, "product" | "component" | "region">) => `${c.product}.${c.component}.${c.region}`;

// --- the refresh -----------------------------------------------------------------------

/** What to say about a group that this run did not finish. The groups are built in one order, so one that the run has passed had nothing new. */
export const unfinished = (isRunning: boolean, hasFailed: boolean, isPassed: boolean) => (isPassed || (!isRunning && !hasFailed) ? "unchanged" : isRunning ? "to do" : "not reached");

// --- checks and revisions --------------------------------------------------------------

/** The names that the build gives its checks. One is a word of programmers, and the reader may still look for it. */
const PLAIN: Record<string, string> = { "no schema drift": "No change in the structure of EIA's file (schema drift)" };
export const checkName = (name: string) => PLAIN[name] ?? atStart(name).replace(/ \(W\)$/, ", weekly").replace(/ \(M\)$/, ", monthly");

/** What a check found, in the signs and names of the screen: "-32 kb/d in P1 by 2026-11" reads "−32 kb/d in PADD 1 by Nov 2026". */
export const tidy = (text: string) => text
  .replace(/\b\d{4}-\d{2}-\d{2}\b/g, (iso) => day(iso))
  .replace(/\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])\b(?!-)/g, (iso) => month(`${iso}-01`))
  .replace(/(^|[\s(])-(?=\d)/g, "$1−")
  .replace(/\bP([1-5][ABC]?)\b(?= \d)/g, "PADD $1:").replace(/\bP([1-5][ABC]?)\b/g, "PADD $1").replace(/\bRD_(?=\w)/g, "district ")
  .replace(/(?<![\w.,])\d{4,}(?!\w|[.,]\d)/g, (n) => (/^(19|20)\d\d$/.test(n) ? n : num(Number(n), "", 0)));

/** EIA's own name of a series, without what the table beside it says already. */
export const eiaName = (name: string) => name.replace(/, (?:Daily|Weekly|Monthly|Annual)$/, "").replace(/ \(PADD \d[A-C]?\)/g, "");

/** The direction of the weekly figures in words: "68.8 kb/d lower than". Close to nothing counts as neither. */
export function lean(value: number | null, typical: number | null, unit: string): string {
  if (value === null || typical === null) return "";
  if (Math.abs(value) < 0.1 * typical) return "It was too high about as often as too low.";
  return `On average it was ${num(Math.abs(value), unit)} ${unit === "%" ? "points" : unit} too ${value < 0 ? "low" : "high"}.`;
}

/** What stands behind a figure about the gap between the weekly and the monthly report: the formula, and the figures that went into it. */
export function gapOf(r: Schema<"WeeklyRow">, what: "typical" | "share" | "lean" | "largest", place: string, method: string): Calculation {
  const { unit } = r, i = r.periods.indexOf(r.largest_period), when = month(r.largest_period), months = `${num(r.periods.length, "", 0)} months`, size = r.monthly.reduce<number>((sum, x) => sum + Math.abs(x ?? 0), 0) / r.monthly.length;
  const title = (name: string) => `${name}, ${inSentence(r.component_name)}, ${place}`, basis = "BARREL's server calculates this from the figures below.", largest = { label: `Largest gap, ${when}`, value: r.largest, unit, ref: () => gapOf(r, "largest", place, method) };
  switch (what) {
    case "largest": return {
      title: title(`Weekly minus monthly report, ${when}`), value: r.largest, unit, change: true, basis, formula: `What the weekly report said about ${when}, minus the monthly figure`, note: method,
      inputs: [{ label: `Weekly report, ${when}`, value: r.weekly[i] ?? null, unit, ref: r.weekly_ref }, { label: `Monthly report, ${when}`, value: r.monthly[i] ?? null, unit, ref: r.monthly_ref }],
    };
    case "typical": return { title: title("Typical gap between the weekly and the monthly report"), value: r.typical, unit, basis, formula: `Average size of the gap over ${months}, whatever its sign`, note: method, inputs: [largest] };
    case "lean": return { title: title("Average of weekly minus monthly report"), value: r.lean, unit, change: true, basis, formula: `Average gap over ${months}, with its sign`, note: method, inputs: [largest] };
    case "share": return {
      title: title("Typical gap as a share of the monthly figure"), value: r.typical_pct, unit: "%", basis, formula: `Typical gap divided by the average monthly figure, over ${months}`, note: method,
      inputs: [{ label: "Typical gap", value: r.typical, unit, ref: () => gapOf(r, "typical", place, method) }, { label: "Average monthly figure", value: size, unit }],
    };
  }
}

/** What stands behind the change of a figure that moved far more than usual. */
export const moveOf = (f: Schema<"UnusualFigure">, name: string): Calculation => ({
  title: `Change, ${name}`, value: f.change, unit: f.unit, change: true, basis: "BARREL's server calculates this from the figures below.", formula: "The newest figure minus the one before it",
  inputs: [{ label: period(f.period, f.freq), value: f.value, unit: f.unit, ref: f.ref }, { label: `The ${f.freq === "M" ? "month" : f.freq === "W" ? "week" : "trading day"} before`, value: f.previous, unit: f.unit }],
  note: `Nine out of ten of ${num(f.earlier_changes, "", 0)} earlier changes at this time of year were between ${delta(f.usual_low, f.unit)} and ${delta(f.usual_high, f.unit)} ${f.unit}.`,
});

/** Ways to move oil from one region to another. The fifth part of such a key is the region that it came from. */
const MOVES: Record<string, string> = { move_all: "by any mode", move_pipeline: "by pipeline", move_marine: "by tanker and barge", move_rail: "by rail" };

/** "W.stocks_end.DISTILLATE.P1" in words. A key with a part that BARREL has no name for stays as it is. */
export function seriesName(key: string, name: { component: (id: string) => string | undefined; product: (id: string) => string | undefined; region: (id: string) => string | undefined }): string {
  const [, component = "", product = "", region = "", partner = ""] = key.split(".");
  const line = name.component(component), what = name.product(product), where = name.region(region), from = name.region(partner), mode = MOVES[component];
  if (!what || !where) return key;
  return mode && from ? `${from} to ${where} ${mode}, ${inSentence(what)}` : line && !partner ? `${line}, ${inSentence(what)}, ${where}` : key;
}
