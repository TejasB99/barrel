import { NOT_REPORTED, num } from "@/ui/format";
import type { Token } from "@/ui/colour";

export interface TipRow { name: string; value?: number | null; /** Used instead of the formatted value. */ text?: string; unit?: string; colour?: Token; digits?: number; dashed?: boolean }

const safe = (text: string) => text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** The box beside the pointer: a heading, then one line for each series with its figures lined up. */
export function tip(heading: string, rows: TipRow[], note?: string): string {
  const line = (r: TipRow) => {
    const mark = r.colour ? `<i style="background:${r.dashed ? `repeating-linear-gradient(90deg,var(${r.colour}) 0 4px,transparent 4px 6px)` : `var(${r.colour})`}"></i>` : "";
    const text = r.text ?? num(r.value, r.unit, r.digits);
    return `<tr><td>${mark}${safe(r.name)}</td><td>${safe(text)}</td><td class="unit">${text === NOT_REPORTED ? "" : safe(r.unit ?? "")}</td></tr>`;
  };
  return `<div class="tip"><table><caption>${safe(heading)}</caption>${rows.map(line).join("")}</table>${note ? `<p>${safe(note)}</p>` : ""}</div>`;
}
