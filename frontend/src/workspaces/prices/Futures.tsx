import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { DataTable, day, ordinal, Panel, type Column } from "@/ui";

type Curve = Schema<"PriceFutures">;
interface Contracts { product: string; unit: string; points: Map<number, Curve["curve"][number]> }

const NAMES: Record<string, string> = { WTI: "WTI crude", RBOB: "RBOB gasoline", HEATING_OIL: "Heating oil", ULSD: "Heating oil (HO), ULSD since 2013", PROPANE: "Propane" };

/** NYMEX settlements for a past date. EIA stopped publishing them in April 2024, so there is no such table for later dates. */
export function Futures({ data }: { data: Curve }) {
  const rows = useMemo(() => {
    const all = new Map<string, Contracts>();
    for (const p of data.curve) all.set(p.product, { product: p.product, unit: p.unit, points: new Map([...(all.get(p.product)?.points ?? []), [p.contract, p]]) });
    return [...all.values()];
  }, [data.curve]);
  const columns = useMemo((): Column<Contracts>[] => [
    { id: "product", header: "Futures", width: 220, grow: 1, value: (r) => NAMES[r.product] ?? r.product },
    { id: "unit", header: "Unit", width: 56, align: "left", value: (r) => r.unit },
    ...[...new Set(data.curve.map((p) => p.contract))].sort((a, b) => a - b).map((n): Column<Contracts> => ({ id: String(n), header: `${ordinal(n)} month`, width: 84, unit: (r) => r.unit, hideUnit: true, value: (r) => r.points.get(n)?.value, lineage: (r) => r.points.get(n)?.ref })),
  ], [data.curve]);
  return (
    <Panel title="NYMEX futures" classes={data.data_class} hug source="EIA, from CME Group" date={data.last_date ? day(data.last_date) : undefined} footer={data.text}>
      <DataTable label="NYMEX futures" columns={columns} rows={rows} rowKey={(r) => r.product} />
    </Panel>
  );
}
