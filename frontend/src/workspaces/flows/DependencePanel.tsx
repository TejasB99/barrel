import { useMemo } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { usePeriod, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { LineChart, type LineSeries } from "@/charts";
import { atStart, cx, DataTable, Empty, ErrorNote, month, num, Panel, Segmented, Skeleton, useSize, type Column } from "@/ui";
import { useNames, usePickMonth, type Dependency, type Flows } from "./data";
import { percent, shareOf, sumOf } from "./facts";
import s from "./flows.module.css";

type Row = Dependency["regions"][number];
type Show = "shares" | "cover" | "sources" | "regions";
/** The same colours as in the diagram: the region itself, other regions, other countries. */
const LINES: Record<Exclude<Show, "regions">, { unit: string; lines: Record<string, { name: string; colour: LineSeries["colour"] }> }> = {
  shares: { unit: "% of supply", lines: { production_share: { name: "Own production", colour: "--ink-2" }, ethanol_share: { name: "Ethanol blended", colour: "--p-ethanol" }, receipts_share: { name: "Other US regions", colour: "--p-distillate" }, imports_share: { name: "Imports", colour: "--p-jet" } } },
  cover: { unit: "%", lines: { production_cover: { name: "Own production as a share of demand", colour: "--current" } } },
  sources: { unit: "Herfindahl index", lines: { hhi_outside: { name: "Outside sources", colour: "--p-distillate" }, hhi: { name: "All sources", colour: "--ink-2" } } },
};

/** How much each region depends on others, now and over ten years. */
export function DependencePanel({ flows }: { flows: Flows }) {
  const { product, region, at, pick } = flows, names = useNames(), { shown: now } = usePeriod(), start = now && `${Number(now.slice(0, 4)) - 10}-01-01`;
  const whole = useVocab().product(product)?.no_split ?? null, query = useApi("/api/flows/dependency", { product, region, at, start }, { enabled: !!start && !whole }), data = whole ? undefined : query.data, { error } = query, place = names.region(useLabel(query, region));
  const [choice, setChoice] = useParam<Show>("dependence", "shares"), [measure, body] = useSize<HTMLDivElement>();
  const both = body.height >= 168 + 170, show = both && choice === "regions" ? "shares" : choice, pickMonth = usePickMonth();
  const options = [{ value: "shares" as const, label: "Shares" }, { value: "cover" as const, label: "Own cover" }, { value: "sources" as const, label: "Concentration" }, ...(both ? [] : [{ value: "regions" as const, label: "All regions" }])];
  const lines = useMemo(() => (!data || show === "regions" ? [] : data.history.flatMap((l): LineSeries[] => { const as = LINES[show].lines[l.id]; return as ? [{ ...l, ...as }] : []; })), [data, show]);
  // A share cannot pass 100%, nor the index 10,000, so the axis must not either.
  const top = show === "shares" ? 100 : show === "sources" ? 10_000 : null, scale: [number, number] | undefined = top && lines.some((l) => l.values.some((v) => (v ?? 0) > 0.9 * top)) ? [0, top] : undefined;
  // Without a list of countries there is no concentration. The panel says so in place of the chart.
  const unknown = show === "sources" && !!data && !lines.length;
  // The diagram above has said already where supply came from. Beside the table the figures speak for themselves, except for the largest
  // source, for which it has a column only when it is wide. The footer names it then.
  const text = !data ? null : show === "cover" ? (data.text.cover ?? data.production_cover.note)
    : show === "sources" ? (data.equal_sources ? `Outside supply ${data.equal_sources < 1.05 ? "came from one source, or nearly so" : `is as concentrated as if it came from ${num(data.equal_sources, "", 1)} equal sources`}. The index is 10,000 for a single source.` : null) : both ? null : [data.text.cover, data.text.source].filter(Boolean).join(" ") || data.text.split;

  return (
    <Panel title={`Supply dependence, ${place}`} unit={whole ? undefined : show === "regions" ? "% of supply" : LINES[show].unit} classes={data && !error ? "DERIVED" : []} note={data && names.product(data.product)} stale={!whole && query.isPlaceholderData} source="EIA" date={data && month(data.period)} footer={(both && body.width < NAMED && !unknown && data?.text.source) || undefined}
      tools={!error && !whole && <Segmented small label="View of dependence" value={show} onChange={setChoice} options={options} />}>
      {whole ? <Empty title="Supply cannot be split">{whole}</Empty> : error ? (error.status === 422 || error.status === 404 ? <Empty title={error.status === 404 ? "No supply to show for this month" : "Supply cannot be split"}>{error.message}</Empty> : <ErrorNote error={error} onRetry={() => void query.refetch()} />) : !data ? <Skeleton rows={9} /> : (
        <div ref={measure} className={s.dependence}>
          {(both || show === "regions") && <Regions of={data} onPick={pick} width={body.width} whole={both} />}
          {unknown ? <Empty title="Concentration is not known">{data.notes[0]}</Empty> : show !== "regions" && body.height > 0 && <>
            {text && <p className={s.say}>{text}</p>}
            <LineChart label={`${names.product(data.product)}, ${place}: ${options.find((o) => o.value === show)!.label.toLowerCase()}`} lines={lines} zero scale={scale} at={data.period} onPickDate={pickMonth} empty={`EIA has no figures for this view in the ten years to ${month(data.period)}.`} />
          </>}
        </div>
      )}
    </Panel>
  );
}

/** From this width on, the table has room to name the largest source of each region. */
const NAMED = 560;
/** The whole country receives nothing from other regions. */
const inside = (r: Row, column: string) => r.region === "US" && column === "regions";
/** Own production has nothing to cover: EIA's figures leave no demand, or less than none. */
const unmatched = (r: Row) => r.production_cover === null && r.demand !== null && r.demand <= 0;

/** Every region in one table. The largest source is a corridor, so it can be chosen. */
function Regions({ of, onPick, width, whole }: { of: Dependency; onPick: Flows["pick"]; width: number; /** Something stands below the table, and it must not take rows from it. */ whole: boolean }) {
  const region = useApp((a) => a.region), pointed = useApp((a) => a.hoverRegion), { set, hover } = useApp.getState();
  const columns = useMemo((): Column<Row>[] => {
    // Every share opens the published lines behind it, also for the regions that are not on screen.
    const part = (r: Row, label: string, source: Row["lines"][number]["source"], value: number | null) => ({ label, value, ref: sumOf(`${r.name}: ${label.toLowerCase()}`, r.lines.filter((l) => l.source === source)) });
    const supply = (r: Row) => ({ label: "Supply", value: r.supply, ref: sumOf(`${r.name}: supply before shipments and stock changes`, r.lines.filter((l) => l.source !== "demand")) });
    const share = (id: string, header: string, about: string, name: string, source: Row["lines"][number]["source"], value: (r: Row) => number | null): Column<Row> => ({
      id, header, about, group: "Share of supply, %", width: 62, grow: 1, value, text: (r) => (value(r) === null && inside(r, id) ? "" : num(value(r), "%")),
      tip: (r) => (value(r) !== null ? undefined : inside(r, id) ? "Movements between regions cancel out for the whole country." : "EIA did not report this source for the month."),
      lineage: (r) => { const v = value(r); return v === null || r.supply === null ? null : shareOf(`${r.name}: ${name.toLowerCase()}, share of supply`, part(r, name, source, (v * r.supply) / 100), supply(r)); },
    });
    const ethanol = of.regions.some((r) => r.ethanol_share !== null);
    return [
      { id: "name", header: "Region", width: 104, value: (r) => (r.region === "US" ? "United States" : r.name) },
      share("own", "Own", "Own production", "Own production", "production", (r) => r.production_share), ...(ethanol ? [share("ethanol", "Ethanol", "Ethanol blended into gasoline", "Ethanol blended", "ethanol", (r) => r.ethanol_share)] : []),
      share("regions", "Regions", "Received from other US regions", "Other US regions", "receipts", (r) => r.receipts_share), share("imports", "Imports", "From other countries", "Imports", "imports", (r) => r.imports_share),
      { id: "cover", header: "Own cover", unit: "%", about: `Own production as a percentage of ${of.demand_name}`, width: 86, grow: 1, value: (r) => r.production_cover, text: (r) => (unmatched(r) ? "" : num(r.production_cover, "%")),
        tip: (r) => (unmatched(r) ? `EIA's figures put ${of.demand_name} at zero or below for the month, so there is nothing to compare production with.` : r.production_cover === null ? "EIA did not report both production and demand for the month." : undefined), lineage: (r) => (r.production_cover === null || r.demand === null ? null : shareOf(`${r.name}: own production as a share of ${of.demand_name}`, part(r, "Own production", "production", (r.production_cover * r.demand) / 100), part(r, atStart(of.demand_name), "demand", r.demand))) },
      ...(width >= NAMED ? [{ id: "largest", header: "Largest outside source", about: "The largest corridor into the region, and its share of all supply", align: "left" as const, width: 168, grow: 2, value: (r: Row) => r.largest?.name ?? null, text: (r: Row) => (r.largest ? `${r.largest.name}${r.largest.share === null ? "" : `, ${percent(r.largest.share)}`}` : "n/a"), onOpen: (r: Row) => onPick(r.largest!.id, { home: r.region }), canOpen: (r: Row) => !!r.largest && r.largest.kind !== "imports" }] : []),
    ];
  }, [of, width, onPick]);
  return <div className={cx(s.regions, whole && s.whole)}><DataTable label={`Dependence by region, ${month(of.period)}`} columns={columns} rows={of.regions} rowKey={(r) => r.region} selected={region} onSelect={(r) => set({ region: r.region })} onHover={(r) => hover(r && r.region !== "US" ? r.region : null)} pointed={pointed} /></div>;
}
