import { useEffect, useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { parseRef } from "@/app/lineage";
import { balanceGap, laterDate, useVocab } from "@/app/meta";
import { useApp, type Freq } from "@/app/store";
import { FanChart, SeasonalChart } from "@/charts";
import { useErrand } from "@/map/hud/errand";
import { sumOf } from "@/map/hud/flow";
import { STATES } from "@/map/hud/states";
import { Button, DataTable, Empty, Loaded, Panel, Tabs, day, delta, month, num, period, shortPeriod, type Column } from "@/ui";
import { OnMap } from "@/workspaces/scenarios/OnMap";
import s from "./map.module.css";

export type DrawerTab = "stocks" | "balance" | "moves" | "forecast" | "scenario";
const TABS: { value: DrawerTab; label: string }[] = [{ value: "stocks", label: "Stocks" }, { value: "balance", label: "Balance" }, { value: "moves", label: "Movements" }, { value: "forecast", label: "Forecast" }, { value: "scenario", label: "Scenario" }];

const WEEKLY = "EIA, Weekly Petroleum Status Report", MONTHLY = "EIA, Petroleum Supply Monthly";

/** The region on the map, in charts and tables. */
export default function Drawer({ tab, onTab, onPoint }: { tab: DrawerTab; onTab: (tab: DrawerTab) => void; /** Lights a movement on the map. */ onPoint: (edge: string | null) => void }) {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), vocab = useVocab();
  const title = [vocab.region(region)?.name ?? region, vocab.product(product)?.name.toLowerCase()].filter(Boolean).join(", ");
  useEffect(() => () => onPoint(null), [tab, onPoint]);
  const props = { product, region, title };
  return (
    <>
      <div className={s.tabs}><Tabs label="Charts of the region" value={tab} onChange={onTab} options={TABS} /></div>
      <div className={s.body}>
        {tab === "stocks" ? <Stocks {...props} /> : tab === "balance" ? <Balance {...props} /> : tab === "moves" ? <Moves {...props} onPoint={onPoint} /> : tab === "scenario" ? <OnMap /> : <Forecast {...props} />}
      </div>
    </>
  );
}

interface Props { product: string; region: string; title: string }

function Stocks({ product, region, title }: Props) {
  const at = useApp((a) => a.at), regions = useApi("/api/regions", { product, at }), here = regions.data?.regions.find((r) => r.id === region)?.stocks;
  const key = here?.ref ? parseRef(here.ref)?.body : undefined, query = useApi("/api/seasonal", { key: key ?? "", at }, { enabled: !!key }), shown = useLabel(query, title);
  const states = useApi("/api/map/states", { product, at }, { enabled: !!useVocab().product(product)?.state_stocks }), held = useLabel(states, title), inside = useMemo(() => states.data?.states.filter((x) => region === "US" || x.region.startsWith(region)) ?? [], [states.data, region]);
  if (regions.data && !key) return <Empty title="No stocks here">EIA reports no stocks of this product for the region.</Empty>;
  const chart = (
    <Panel title="Stocks through the year" unit="MMbbl" classes="REPORTED" note={shown} stale={query.isPlaceholderData} source={WEEKLY} date={query.data && day(query.data.at)}>
      <Loaded query={query}>{(d) => <SeasonalChart label={`Stocks, ${shown}`} data={d} onPickDate={(date) => useApp.getState().set({ at: date })} />}</Loaded>
    </Panel>
  );
  // EIA has no such figures for some products and dates. The chart then takes all the room.
  if (states.error || !states.data || !inside.length) return chart;
  return (
    <div className={s.columns}>
      {chart}
      <Panel title="By state" unit="MMbbl" classes={inside[0]!.stock.data_class} note={<span data-tip={states.data.note}>on land, end of {month(states.data.period)}</span>} stale={states.isPlaceholderData} source={MONTHLY} hideFooter>
        <DataTable label={`Stocks by state, ${held}, ${month(states.data.period)}`} columns={BY_STATE} rows={inside} rowKey={(x) => x.id} sortable onSelect={showState} />
      </Panel>
    </div>
  );
}

type StateRow = Schema<"StateStock">;
/** EIA gives one stock figure for a single state: what stands at refineries, terminals and gas plants on the last day of the month. */
const BY_STATE: Column<StateRow>[] = [
  { id: "state", header: "State", width: 110, grow: 1, value: (x) => x.name },
  { id: "stock", header: "Stocks", unit: "MMbbl", hideUnit: true, width: 66, value: (x) => x.stock.value, lineage: (x) => x.stock.ref },
  { id: "change", header: "Month", unit: "MMbbl", hideUnit: true, about: "Change on the month, in MMbbl", width: 62, change: true, value: (x) => x.stock.change },
  { id: "normal", header: "vs 5-yr", unit: "%", about: "Against the average of the same month in the last five years", width: 74, change: true, value: (x) => x.stock.deviation_pct },
];

/** The map above goes to the state. */
function showState({ id, name }: StateRow) {
  const [, ...box] = STATES[id] ?? [];
  if (box.length === 4) useErrand.setState({ place: { value: `state/${id}`, label: name, box: box as [number, number, number, number] } });
}

type Row = Schema<"BalanceRow">;

function Balance({ product, region, title }: Props) {
  const at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), chosen = useApp((a) => a.freq), vocab = useVocab(), other: Freq = chosen === "M" ? "W" : "M";
  // The map does not care whether months or weeks were chosen elsewhere, so it shows whichever exists.
  const freq = balanceGap(vocab, product, region, chosen) && !balanceGap(vocab, product, region, other) ? other : chosen, gap = balanceGap(vocab, product, region, freq);
  const query = useApi("/api/balance", { product, region, freq, at, periods: 14 }, { enabled: !gap && vocab.products.length > 0 }), shown = useLabel(query, title), later = laterDate(at, asOf, freq);
  const columns = useMemo((): Column<Row>[] => [
    { id: "line", header: "Line", width: 250, value: (r) => r.label },
    { id: "unit", header: "Unit", width: 54, align: "left", value: (r) => r.unit },
    ...(query.data?.periods ?? []).map((p, i, all): Column<Row> => ({
      id: p, header: shortPeriod(p, freq), group: p.slice(0, 4), about: period(p, freq), width: 62, unit: (r) => r.unit, strong: i === all.length - 1, value: (r) => r.values[i], lineage: (r) => `${r.ref}@${p}`,
    })),
  ], [query.data?.periods, freq]);
  if (gap) return <Empty title="No balance here" action={gap.fix && <Button onClick={() => useApp.getState().set(gap.fix!.patch)}>{gap.fix.label}</Button>}>{gap.reason}</Empty>;
  if (query.error && later) return <Empty title="No balance on this date" action={<Button onClick={() => useApp.getState().set(later.patch)}>{later.label}</Button>}>{query.error.message}</Empty>;
  return (
    <Panel title="Balance" classes={["REPORTED", "DERIVED"]} note={shown} stale={query.isPlaceholderData} source={freq === "M" ? MONTHLY : WEEKLY} date={query.data && period(query.data.at, freq)}>
      <Loaded query={query}>{(d) => <DataTable label={`Balance, ${shown}`} columns={columns} rows={d.rows} rowKey={(r) => r.id} startRight weight={(r) => (r.kind === "total" || r.id.startsWith("total") ? "total" : undefined)} />}</Loaded>
    </Panel>
  );
}

type Edge = Schema<"FlowEdge">;

/** Movements into, out of and past the region, largest first. Pointing at one lights it on the map. */
function Moves({ product, region, title, onPoint }: Props & { onPoint: (edge: string | null) => void }) {
  const at = useApp((a) => a.at), whole = region.length > 2 ? region.slice(0, 2) : region;
  const query = useApi("/api/flows/network", { product, at, scope: "all", by_mode: true }), shown = useLabel(query, title);
  const rows = useMemo(() => (query.data?.edges ?? []).filter((e) => whole === "US" || e.origin === whole || e.destination === whole).sort((a, b) => (b.volume.value ?? 0) - (a.volume.value ?? 0)), [query.data, whole]);
  const columns = useMemo((): Column<Edge>[] => [
    { id: "way", header: "Way", width: 52, align: "left", value: (e) => (e.destination === whole ? "In" : e.origin === whole ? "Out" : "") },
    { id: "from", header: "From", width: 150, grow: 1, align: "left", value: (e) => e.origin_name },
    { id: "to", header: "To", width: 150, grow: 1, align: "left", value: (e) => e.destination_name },
    { id: "mode", header: "By", width: 132, align: "left", value: (e) => e.mode_name },
    { id: "volume", header: "Volume", unit: "kb/d", hideUnit: true, width: 72, value: (e) => e.volume.value, lineage: (e) => { const sum = sumOf(e); return e.volume.ref ?? (sum && (() => sum)); } },
    { id: "yoy", header: "vs year ago", unit: "kb/d", hideUnit: true, about: "Against the same month a year earlier, in kb/d", width: 92, change: true, value: (e) => e.volume.yoy },
    { id: "avg", header: "vs 5-yr", unit: "kb/d", hideUnit: true, about: "Against the average of the same month in the five years before, in kb/d", width: 72, change: true, value: (e) => e.volume.deviation },
    { id: "share", header: "Share", unit: "%", about: "Part of all supply where the movement ends", width: 76, value: (e) => e.destination_share },
  ], [whole]);
  return (
    <Panel title="Movements" unit="kb/d" classes="REPORTED" note={whole === region ? shown : `${shown}. EIA reports movements for the whole East Coast.`} stale={query.isPlaceholderData} source={query.data?.source} date={query.data && month(query.data.period)}>
      <Loaded query={query} empty={() => !rows.length && <Empty title="No movements">EIA reports none for this region and month.</Empty>}>
        {() => <DataTable label={`Movements, ${shown}`} columns={columns} rows={rows} rowKey={(e) => e.id} sortable onHover={(e) => onPoint(e?.id ?? null)} />}
      </Loaded>
    </Panel>
  );
}

function Forecast({ product, region, title }: Props) {
  const query = useApi("/api/forecast/fan", { product, region }), shown = useLabel(query, title);
  const fan = useMemo(() => {
    const d = query.data;
    if (!d?.available || !d.history || !d.unit) return null;
    const { points, history, normal_low: low, normal_high: high } = d, from = Math.max(0, history.dates.length - 53), of = (k: "low80" | "high80" | "low95" | "high95") => points.map((p) => p[k]);
    return {
      unit: d.unit, history: { dates: history.dates.slice(from), values: history.values.slice(from) },
      forecast: { dates: points.map((p) => p.date), median: points.map((p) => p.value.value), low80: of("low80"), high80: of("high80"), low95: of("low95"), high95: of("high95") },
      season: low && high ? { dates: low.dates, low: low.values, high: high.values } : undefined,
    };
  }, [query.data]);
  return (
    <Loaded query={query} empty={(d) => !fan && <Empty title="No forecast here">{d.reason}</Empty>}>
      {(d) => fan && (
        <div className={s.columns}>
          <Panel title="Forecast of stocks" unit={fan.unit} classes="FORECAST" note={shown} stale={query.isPlaceholderData} source="BARREL, from EIA weekly reports" date={d.last?.period ? `Last report ${day(d.last.period)}` : undefined}>
            <FanChart label={`Forecast of stocks, ${shown}`} {...fan} />
          </Panel>
          <Panel title="In words" padded>
            <div className={s.words}><p>{d.summary}</p>{d.points.slice(0, 1).map((p) => <p key={p.horizon}>Next week: {num(p.value.value, fan.unit)} {fan.unit}, a change of {delta(p.change, fan.unit)}. {p.verdict}</p>)}</div>
          </Panel>
        </div>
      )}
    </Loaded>
  );
}
