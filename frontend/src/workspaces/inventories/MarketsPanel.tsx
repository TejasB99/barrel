import { useMemo, type ReactNode } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { shownPeriod } from "@/app/periods";
import { useApp } from "@/app/store";
import { Heatmap, type HeatRow } from "@/charts";
import { Button, delta, Empty, ErrorNote, num, Panel, period, Select, Skeleton, TextButton } from "@/ui";
import { RESERVE, reserveNote, sourced, SPAN, wider, windowEnd, type By, type Cell, type Choose, type Names, type Query } from "./data";
import { noun, spell } from "./facts";

interface Props { query: Query; names: Names; latest: string; by: By; /** The switch between regions, products and both. */ tools: ReactNode; /** BARREL shows its small reference set. */ few: boolean; onDate: Choose }

/** What a cell can hold, and the value that gets the strongest colour. */
const CELLS: Record<Cell, { label: string; unit: string; limit: number; middle?: number; digits?: number; hint: string }> = {
  deviation_pct: { label: "Against average", unit: "%", limit: 30, hint: "Percent above or below" },
  percentile: { label: "Percentile", unit: "", limit: 50, middle: 50, digits: 0, hint: "0 is the lowest, 100 the highest" },
  robust_z: { label: "Robust z-score", unit: "", limit: 3, digits: 1, hint: "Distance from the median" },
};

/** The tanks where the US crude future delivers. EIA has stocks for them and nothing else, so they are a row here and no region to choose. */
const HUB = "CUSHING";

/** Every region, every product or both at once, against normal. A cell opens the series behind it on the lead chart. */
export function MarketsPanel({ query, names, latest, by, tools, few, onDate }: Props) {
  const { product, region, freq, at, years, exclude_pandemic } = query, [cell, setCell] = useParam<Cell>("cell", "deviation_pct"), vocab = useVocab();
  const set = useApp((a) => a.set), explain = useApp((a) => a.explain), hover = useApp((a) => a.hover), hoverRegion = useApp((a) => a.hoverRegion);
  const market = by === "market", here = shownPeriod(at, latest, freq), end = windowEnd(at, latest, freq);
  // The side that does not matter stays fixed, so that a click on a row keeps the answer.
  const time = useApi("/api/inventory/timeline", { product: by === "product" ? "DISTILLATE" : product, region: by === "product" ? region : "US", freq, at: end, years, exclude_pandemic, by: by === "product" ? "product" : "region", measure: cell, periods: SPAN[freq].heatmap }, { enabled: !market });
  const grid = useApi("/api/inventory/heatmap", { freq, at, years, exclude_pandemic }, { enabled: market });
  const main = market ? grid : time, held = useLabel(main, { names, by, cell, years, freq }), look = CELLS[held.cell], normal = `${spell(held.years)}-year`;

  const short = useMemo(() => new Map([...vocab.regions, ...vocab.products].map((x) => [x.id, x.short])), [vocab]);
  const shown = useMemo((): { rows: HeatRow[]; columns: string[]; ids: string[]; levels: Map<string, (number | null)[]>; hub?: string } | null => {
    if (held.by === "market") {
      const d = grid.data;
      if (!d) return null;
      const cells = new Map(d.cells.map((c) => [`${c.product}/${c.region}`, c.stats])), of = (pick: "value" | Cell) => (p: string) => d.regions.map((r) => cells.get(`${p}/${r}`)?.[pick] ?? null);
      return { ids: d.regions, columns: d.regions.map((r) => short.get(r) ?? r), rows: d.products.map((p) => ({ id: p, label: short.get(p) ?? p, values: of(held.cell)(p) })), levels: new Map(d.products.map((p) => [p, of("value")(p)])) };
    }
    const d = time.data;
    return d ? { ids: d.dates, columns: d.dates, rows: d.rows.map((r) => ({ id: r.id, label: short.get(r.id) ?? r.name, values: r.values })), levels: new Map(d.rows.map((r) => [r.id, r.levels])), hub: d.rows.find((r) => r.id === HUB)?.key } : null;
  }, [held.by, held.cell, grid.data, time.data, short]);

  const chosen = useMemo(() => (held.by === "market" ? { row: product, column: short.get(region) ?? region } : { row: held.by === "product" ? product : region, column: here }), [held.by, product, region, here, short]);
  const pick = (row: string, column: string) => {
    if (held.by === "market") return set({ product: row, region: shown!.ids[shown!.columns.indexOf(column)] ?? region });
    if (row === HUB) return explain(`series:${shown!.hub}@${column}`);
    onDate(column, held.by === "product" ? { product: row } : { region: row });
  };
  const details = useMemo(() => {
    if (!shown) return undefined;
    return (row: string, column: string) => {
      const i = shown.columns.indexOf(column), value = shown.rows.find((r) => r.id === row)?.values[i], level = shown.levels.get(row)?.[i];
      if (held.by === "market" && typeof level !== "number") return [{ name: few ? "BARREL's small reference set leaves these stocks out." : "EIA does not publish these stocks.", text: "" }];
      return [{ name: "Stocks", text: num(level, "MMbbl"), unit: "MMbbl" }, { name: `${look.label}${held.cell === "deviation_pct" ? "" : `, ${normal}`}`, text: (look.middle === undefined ? delta : num)(value, look.unit, look.digits), unit: look.unit }];
    };
  }, [shown, look, held.by, held.cell, normal, few]);

  // One region alone gets a row of ordinary height, and the rest of the panel says why there is no other.
  const more = held.by === "region" ? wider(vocab, product, freq, few) : null, alone = held.by !== "market" && shown?.rows.length === 1, known = shown?.rows.some((r) => shown.levels.get(r.id)?.some((v) => v !== null));
  const reserve = held.by === "region" ? reserveNote(product) : RESERVE;
  const what = held.by === "market" ? "every product and region" : held.by === "product" ? held.names.place : held.names.short;
  return (
    <Panel title={held.by === "market" ? "Stocks across markets" : held.by === "product" ? "Stocks by product" : "Stocks by region"} unit={look.unit || undefined} classes="DERIVED" note={what} stale={main.isPlaceholderData}
      date={held.by === "market" ? grid.data && period(grid.data.at, held.freq) : shown ? `${period(shown.columns[0]!, held.freq)} to ${period(shown.columns.at(-1)!, held.freq)}` : undefined}
      source="EIA" footer={<>{sourced("EIA", reserve)}{more && !alone && <> <TextButton onClick={() => set(more.patch)}>{more.label}</TextButton></>}</>}
      tools={<>{tools}<Select small label="Figure in each cell" value={cell} onChange={(v) => setCell(v as Cell)} options={Object.entries(CELLS).map(([value, c]) => ({ value, label: c.label, hint: c.hint }))} /></>}>
      {main.error ? <ErrorNote error={main.error} onRetry={() => void main.refetch()} /> : !shown ? <Skeleton rows={8} />
        : <><Heatmap height={alone ? 124 : undefined} label={`${look.label}, ${what}, ${held.by === "market" ? period(grid.data!.at, held.freq) : `${noun(held.freq)} by ${noun(held.freq)}`}`} rows={shown.rows} columns={shown.columns} freq={held.by === "market" ? undefined : held.freq} unit={look.unit} scale="deviation" limit={look.limit} middle={look.middle} digits={look.digits}
            meaning={held.cell === "deviation_pct" ? `against the ${normal} average` : held.cell === "percentile" ? `percentile of the last ${spell(held.years)} years` : `robust z-score over ${spell(held.years)} years`}
            selected={chosen} beside={held.by === "market" ? undefined : here} onPick={pick} details={details} none={held.by === "market" ? "n/a" : undefined} empty={known ? "There are too few earlier years to compare with." : undefined} {...(held.by === "region" ? { onHoverRow: hover, highlight: hoverRegion } : {})} />
          {alone && held.by === "region" && (more
            ? <Empty title={`Only the ${shown.rows[0]!.id === "US" ? "United States" : shown.rows[0]!.label} by ${noun(held.freq)}`} action={<Button small onClick={() => set(more.patch)}>{more.label}</Button>}>{few ? "BARREL's small reference set has these stocks for more regions" : "EIA publishes these stocks for more regions"} by {freq === "M" ? "week" : "month"}.</Empty>
            : <Empty title="Only one region has figures for these dates">EIA's figures for the other regions start later.</Empty>)}</>}
    </Panel>
  );
}
