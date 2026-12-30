import type { DataClass, TagClass } from "./figures";

/** One column of a table that can be shown, sorted or exported. */
export interface DataColumn {
  label: string;
  unit?: string;
  /** Print as a date for this frequency instead of a figure. */
  freq?: string;
  /** What its figures are, such as `FORECAST`. In a file whose columns differ, each heading says it. */
  data_class?: DataClass;
}
/** `null` is a value that was not reported. `undefined` is a place where no value can be, such as a forecast for last year, and stays blank. */
export type DataCell = string | number | null | undefined;

/** Anything a panel can turn into a table or a CSV file. Rows are built only when somebody asks for them. */
export interface PanelData {
  name: string;
  columns: DataColumn[];
  rows: () => DataCell[][];
}

/** How to print each column of the figures behind a chart: words on the left, counts without decimals, and room for the longest entry. */
export function columnStyles(data: PanelData, rows = data.rows()): { words: boolean; digits?: number; width: number }[] {
  return data.columns.map((c, i) => {
    const cells = rows.map((r) => r[i]).filter((x) => x !== null && x !== undefined), texts = cells.filter((x): x is string => typeof x === "string");
    const words = !!c.freq || (texts.length > 0 && texts.length === cells.length && texts.some((x) => !/^[+\u2212-]?[\d.,]+%?$/.test(x)));
    const longest = Math.max(c.label.length + (c.unit ? c.unit.length + 1 : 0), ...(c.freq ? [11] : texts.map((x) => x.length)));
    return { words, digits: !c.unit && cells.length > 0 && cells.every((x) => Number.isInteger(x)) ? 0 : undefined, width: Math.min(i ? 210 : 270, Math.max(i ? 76 : 96, 22 + Math.ceil(longest * 6.3))) };
  });
}

const cell = (x: DataCell): string => {
  if (x === null || x === undefined || (typeof x === "number" && !Number.isFinite(x))) return "";       // missing stays blank, never zero
  // Round off floating-point dust, then keep full precision. What is left of a difference between equal figures is dust as well.
  if (typeof x === "number") return Math.abs(x) < 1e-11 ? "0" : String(Number(x.toPrecision(12)));
  // A spreadsheet runs text that starts with one of these as a formula.
  const safe = /^[=+@\t\r]/.test(x) ? `'${x}` : x;
  return /[",\n\r]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
};

/**
 * Notes first, then each table with its units in the header. The tags of a panel do not travel with its file, so the file
 * says in words whether its figures are reported or, for example, a scenario. `classes` are those of the whole panel.
 */
export function toCsv(tables: PanelData[], notes: string[] = [], classes: TagClass[] = []): string {
  const found = [...new Set([...classes, ...tables.flatMap((t) => t.columns.flatMap((c) => c.data_class ?? []))])];
  const about = found.length ? `Data class${found.length > 1 ? "es" : ""}: ${found.map((c) => (c === "YOURS" ? "your file" : c.toLowerCase())).join(", ")}` : "";
  const heading = ({ label, unit, data_class }: DataColumn) => { const inside = [unit, found.length > 1 ? data_class?.toLowerCase() : ""].filter(Boolean).join(", "); return inside ? `${label} (${inside})` : label; };
  const lines = [...notes, about].filter(Boolean).map(cell);
  tables.forEach((t, i) => {
    if (lines.length) lines.push("");
    if (tables.length > 1 || i > 0) lines.push(cell(t.name));
    lines.push(t.columns.map((c) => cell(heading(c))).join(","));
    for (const row of t.rows()) lines.push(row.map(cell).join(","));
  });
  return `${lines.join("\n")}\n`;
}

export const fileName = (title: string) => `barrel_${title.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 80)}.csv`;

/** Save text as a file. The mark at the start tells Excel that it is UTF-8. */
export function saveCsv(name: string, text: string): void {
  const url = URL.createObjectURL(new Blob(["\ufeff", text], { type: "text/csv;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
