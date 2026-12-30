import type { Schema } from "@/api/client";

type Trade = Pick<Schema<"FlowTrade">, "region" | "direction" | "total" | "average_12" | "previous_12" | "partners" | "trade_regions">;

/** A line of the trade table: all countries, a trade region, or one country. The id is the corridor that a click chooses. */
export interface PartnerRow {
  id: string;
  name: string;
  kind: "total" | "region" | "country";
  volume: Schema<"Seasonal"> | null;
  share: number | null;
  /** The last twelve months, and the twelve before them. */
  average: number | null;
  before: number | null;
  share12: number | null;
  months: number | null;
  note?: string;
  countries: PartnerRow[];
  /** The corridor of the country itself, where one row stands for a trade region and its only country. */
  alone?: string;
}

/** Trade regions with their countries, the largest first. A region that is one country of the same name is that country. */
export function partnerRows(t: Trade): PartnerRow[] {
  const country = (p: Trade["partners"][number]): PartnerRow => ({
    id: p.id, name: p.name, kind: "country", volume: p.volume, share: p.share, average: p.average_12.value, before: p.previous_12.value, share12: p.share_12, months: p.months_active, countries: [],
    note: [p.place && `On the map at ${p.place}.`, p.note].filter(Boolean).join(" ") || undefined,
  });
  const regions = t.trade_regions.map((g): PartnerRow => {
    const inside = t.partners.filter((p) => p.trade_region === g.name).map(country), [only] = inside, id = t.direction === "imports" ? `${g.id}>${t.region}` : `${t.region}>${g.id}`;
    if (only && inside.length === 1 && only.name === g.name) return { ...only, id, alone: only.id };
    return { id, name: g.name, kind: "region", volume: g.volume, share: g.share, average: g.average_12.value, before: g.previous_12.value, share12: g.share_12, months: g.months_active, countries: inside };
  });
  const size = (r: PartnerRow) => r.volume?.value ?? -1, sorted = regions.sort((a, b) => size(b) - size(a) || (b.average ?? 0) - (a.average ?? 0));
  const total: PartnerRow = { id: "total", name: "All countries", kind: "total", volume: t.total, share: t.total?.value ? 100 : null, average: t.average_12.value, before: t.previous_12.value, share12: t.average_12.value ? 100 : null, months: null, countries: [] };
  return [total, ...sorted];
}

/** The row of a corridor, and the trade region that has to be open for it to show. */
export function rowOf(rows: PartnerRow[], corridor: string): { id: string; parent: string | null } | null {
  for (const r of rows) {
    if (r.id === corridor) return { id: r.id, parent: null };
    const inside = r.countries.find((c) => c.id === corridor);
    if (inside) return { id: inside.id, parent: r.id };
  }
  const alone = rows.find((r) => r.alone === corridor);
  return alone ? { id: alone.id, parent: null } : null;
}
