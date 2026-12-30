import { useMemo, useState } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { LineChart, type LineSeries } from "@/charts";
import { Button, DataTable, Empty, ErrorNote, month, Panel, Segmented, seriesColour, Skeleton, some, useSize } from "@/ui";
import { againstNormal, useRoom, type Ranked } from "./columns";
import { inText, useNames, usePickMonth, type Flows, type Trade } from "./data";
import { classesIn, shareOf, tradeOf } from "./facts";
import { partnerRows, rowOf, type PartnerRow } from "./partners";
import { WorldMap } from "./WorldMap";
import s from "./flows.module.css";

type Side = "map" | "history";

/** Imports by origin or exports by destination, for the region on screen or that of the chosen corridor. */
export function TradePanel({ flows }: { flows: Flows }) {
  const { product, at, net, corridor, pick, clear } = flows, names = useNames(), trade = corridor ? tradeOf(corridor) : null, region = trade?.home ?? flows.region, set = useApp((a) => a.set);
  // Without a choice, show the larger of the two.
  const node = net?.nodes.find((n) => n.id === region), larger = (node?.exports?.value ?? 0) > (node?.imports?.value ?? 0) || (region === "US" && us(net, "exports") > us(net, "imports")) ? "exports" : "imports";
  const [asked, setAsked] = useParam<"" | "imports" | "exports">("trade", ""), direction = trade?.direction ?? (asked || larger);
  const query = useApi("/api/flows/trade", { product, region, direction, at, top: 6 }, { enabled: !!net || !!flows.error }), { data, error } = query, shown = useLabel(query, { place: names.region(region) });
  // Until the figures are here nobody knows which is larger, so the title does not guess.
  const way = data?.direction ?? (trade || asked || net ? direction : null);
  const [side, setSide] = useParam<Side>("beside", "map"), [measure, body] = useSize<HTMLDivElement>(), beside = body.width >= 900 && body.height < TALL;

  const rows = useMemo(() => (data ? partnerRows(data) : []), [data]), known = !!data?.partners.length, date = data && month(data.period), name = data ? names.product(data.product) : names.product(product);
  const turn = (d: "imports" | "exports") => { setAsked(d); if (trade) clear(); };
  const picture = data && (side === "map" ? <WorldMap of={data} net={net} corridor={corridor} onPick={pick} /> : <History of={data} place={shown.place} chosen={corridor && (rows.find((r) => r.id === corridor)?.alone ?? corridor)} />);
  return (
    <Panel title={`${name} ${way ? `${way} by ${way === "imports" ? "origin" : "destination"}` : "trade with other countries"}, ${shown.place}`} unit="kb/d" classes={data && !error && known ? classesIn([data.total, ...data.trade_regions.map((g) => g.volume), ...data.partners.map((p) => p.volume)]) : []} stale={query.isPlaceholderData} source="EIA" date={date}
      tools={!error && way && <><Segmented small label="Direction" value={direction} onChange={turn} options={[{ value: "imports", label: "Imports" }, { value: "exports", label: "Exports" }]} />{known && <Segmented small label="Beside the table" value={side} onChange={setSide} options={[{ value: "map", label: "Map" }, { value: "history", label: "History" }]} />}</>}
      footer={data && !error && known && <div className={s.sum}>{data.reconciliation?.text && <span>{data.reconciliation.text}</span>}{data.notes.map((n) => <span key={n}>{n}</span>)}</div>}>
      {error ? (error.status === 422 || error.status === 404 ? <Empty title="No trade by country">{error.message}</Empty> : <ErrorNote error={error} onRetry={() => void query.refetch()} />) : !data ? <Skeleton rows={9} />
        : !known ? <Empty title={data.total?.value ? "No list of countries for this region" : `No ${data.direction}`} action={!!data.total?.value && region !== "US" && <Button small onClick={() => set({ region: "US" })}>Show the United States</Button>}>{data.total?.value ? `${data.headline} ${data.notes[0] ?? ""}` : (data.headline ?? `EIA reports no ${inText(name)} ${data.direction} here for ${date}.`)}</Empty> : (
        <div ref={measure} className={beside ? s.across : s.down} style={beside ? undefined : { gridTemplateRows: `minmax(0, 1fr) ${mapHeight(body, rows.length)}px` }}>
          <Partners rows={rows} of={data} corridor={corridor} onPick={pick} width={beside ? body.width * 0.55 : body.width} />
          {body.height > 0 && <div className={s.inset}>{(beside || body.height >= 300) && picture}</div>}
        </div>
      )}
    </Panel>
  );
}

/** From this height on, the map goes under the table, so that both can have the full width. */
const TALL = 420;
/** The map under the table gets what the rows leave, but never less than two fifths of the panel. Its shape limits it at the other end. */
const mapHeight = ({ width, height }: { width: number; height: number }, rows: number) => (height < 300 ? 0 : Math.round(Math.min(width * 0.6, Math.max(height * 0.4, height - 46 - 24 * rows))));
const changed = (r: PartnerRow) => (r.average === null || r.before === null ? null : r.average - r.before);
const us = (net: Flows["net"], side: "imports" | "exports") => (net?.nodes ?? []).reduce((n, x) => n + (x.kind === "region" ? (x[side]?.value ?? 0) : 0), 0);

function Partners({ rows, of, corridor, onPick, width }: { rows: PartnerRow[]; of: Trade; corridor: string | null; onPick: (corridor: string) => void; width: number }) {
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set()), place = corridor ? rowOf(rows, corridor) : null;
  // A country chosen on the map opens its trade region, so that its row is on screen.
  const all = useMemo(() => (place?.parent && !open.has(`shut:${place.parent}`) ? new Set([...open, place.parent]) : open), [open, place?.parent]);
  const change = (next: Set<string>) => { if (place?.parent) { if (next.has(place.parent)) next.delete(`shut:${place.parent}`); else next.add(`shut:${place.parent}`); } setOpen(next); };
  const columns = useMemo((): Ranked<PartnerRow>[] => {
    const what = of.direction, now = { group: month(of.period), grow: 1 }, year = { group: "Twelve months", grow: 1 }, kbd = { unit: "kb/d", hideUnit: true };
    return [
      { id: "name", need: 0, header: what === "imports" ? "From" : "To", width: 196, value: (r) => r.name },
      { id: "now", need: 0, header: "Volume", ...now, ...kbd, width: 74, strong: true, value: (r) => r.volume?.value, text: (r) => some(r.volume?.value), lineage: (r) => r.volume?.ref, tip: (r) => r.volume?.note ?? undefined },
      { id: "share", need: 2, header: "Share", unit: "%", about: `Share of all ${what} in the month`, ...now, width: 68, value: (r) => r.share, lineage: (r) => (r.share === null || r.kind === "total" ? null : shareOf(`${r.name}, share of all ${what}`, { label: r.name, value: r.volume?.value ?? null, ref: r.volume?.ref }, { label: `All ${what}`, value: of.total?.value ?? null, ref: of.total?.ref })) },
      { ...againstNormal<PartnerRow>((r) => r.volume, (r) => `${r.name}, ${what}`), ...now, need: 3 },
      { id: "average12", need: 1, header: "Average", about: "Average of the last twelve months, kb/d", ...year, ...kbd, width: 72, value: (r) => r.average, text: (r) => some(r.average) },
      { id: "share12", need: 4, header: "Share", unit: "%", about: `Share of all ${what} over the last twelve months`, ...year, width: 68, value: (r) => r.share12 },
      { id: "change12", need: 5, header: "Change", about: "The last twelve months minus the twelve before them, kb/d", ...year, ...kbd, width: 62, change: true, value: changed,
        lineage: (r) => (changed(r) === null ? null : () => ({ title: `${r.name}, ${what}: change over twelve months`, value: changed(r), unit: "kb/d", change: true, formula: "The average of the last twelve months minus the average of the twelve before them", inputs: [{ label: `Twelve months to ${month(of.period)}`, value: r.average, unit: "kb/d" }, { label: "The twelve months before", value: r.before, unit: "kb/d" }] })) },
      { id: "active", need: 6, header: "Months", about: `Months with ${what} in the last twelve`, ...year, width: 58, value: (r) => r.months, text: (r) => (r.months === null ? "" : String(r.months)) },
    ];
  }, [of]);
  return <div className={s.partners}><DataTable label={`${of.direction === "imports" ? "Imports by origin" : "Exports by destination"}, ${month(of.period)}`} {...useRoom(columns, width)} rows={rows} rowKey={(r) => r.id} childrenOf={(r) => (r.kind === "region" && r.countries.length ? r.countries : undefined)}
    open={all} onOpenChange={change} sortable selected={place ? (place.parent && !all.has(place.parent) ? place.parent : place.id) : null} onSelect={(r) => { if (r.kind !== "total") onPick(r.id); }} weight={(r) => (r.kind === "total" ? "total" : undefined)} rowTip={(r) => r.note} /></div>;
}

/** The largest partners over time. The chosen one stands out, if it is among them. */
function History({ of, place, chosen }: { of: Trade; place: string; chosen: string | null }) {
  const pickMonth = usePickMonth();
  const lines = useMemo(() => of.history.filter((l) => l.id !== "total").map((l, i): LineSeries => ({ ...l, colour: l.id === "other" ? "--ink-3" : seriesColour(i) })), [of]);
  return <LineChart label={`Largest partners over time, ${place} ${of.direction}`} lines={lines} focus={lines.some((l) => l.id === chosen) ? chosen : null} zero at={of.period} onPickDate={pickMonth} />;
}
