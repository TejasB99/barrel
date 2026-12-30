import { useMemo, type ReactNode } from "react";
import { useApi } from "@/api/hooks";
import type { Schema } from "@/api/client";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { LineChart, SeasonalChart, type LineSeries } from "@/charts";
import { Button, DataTable, Empty, ErrorNote, month, NOT_AVAILABLE, num, Num, Panel, Segmented, Skeleton, some, TextButton, useSize } from "@/ui";
import { againstNormal, useRoom, type Ranked } from "./columns";
import { placeName, useNames, usePickMonth, type Corridor, type Flows } from "./data";
import { classesIn, compared, ends, onRecord, shareOf } from "./facts";
import s from "./flows.module.css";

type Mode = Schema<"FlowMode">;
type Way = Schema<"FlowRoute">;
type Chart = "season" | "history" | "share" | "route";
const MODES: Record<string, LineSeries["colour"]> = { all: "--ink-1", trade: "--current", pipeline: "--p-distillate", marine: "--p-jet", rail: "--p-gasoline", other: "--ink-3" };

/** One corridor in full: this month by kind of transport, its past, its season, and what is known about the way. */
export function CorridorPanel({ flows }: { flows: Flows }) {
  const { product, corridor, at, net, settled, clear } = flows, names = useNames(), e = corridor ? ends(corridor) : null;
  const query = useApi("/api/flows/corridor", { product, origin: e?.origin ?? "", destination: e?.destination ?? "", at }, { enabled: !!e && settled }), { error } = query;
  // Without the movements of the month nobody knows which corridor is the largest. The answer before it is about another product or month, so it goes too.
  const lost = !e && !net && flows.error, data = error || lost ? undefined : query.data;
  const [chart, setChart] = useParam<Chart>("chart", "season"), [measure, area] = useSize<HTMLDivElement>();
  const title = !data ? (e ? `${placeName(e.origin, net, names)} to ${placeName(e.destination, net, names)}` : "Corridor") : `${data.origin_name} to ${data.destination_name}`;
  // With room for two, the season stays and the choice below it changes.
  const two = area.height >= 430, shown = two && chart === "season" ? "history" : chart, options = [{ value: "season" as const, label: "Season" }, { value: "history" as const, label: "History" }, { value: "share" as const, label: "Share" }, { value: "route" as const, label: "Route" }];
  return (
    <Panel title={title} unit={data && "kb/d"} classes={data ? classesIn([data.modes[0]!.volume, ...(shown === "route" ? data.routes.flatMap((r) => [r.cost, r.days, r.capacity]) : [])]) : []} note={data && names.product(data.product)} stale={!!data && (query.isPlaceholderData || !settled)} source="EIA" date={data && month(data.period)}
      tools={data && <Segmented small label="View of the corridor" value={shown} onChange={setChart} options={two ? options.slice(1) : options} />}
      footer={data && <span>Highest: highest month observed in the five years to {month(data.period)}, not capacity.</span>}>
      {error ? (error.status === 404 || error.status === 422 ? <Empty title="There is no such movement" action={<Button small onClick={clear}>Show the largest corridor</Button>}>{error.message}</Empty> : <ErrorNote error={error} onRetry={() => void query.refetch()} />)
        : lost ? <ErrorNote error={lost} onRetry={flows.retry} />
        : !e && net && !flows.stale ? <Empty title="No corridor to show">EIA reports no movement that starts or ends here for this month.</Empty>
        : !data ? <Skeleton rows={12} /> : <div className={s.corridor}>
          <p className={s.say}>{data.headline}</p>
          <Modes of={data} />
          <div ref={measure} className={s.charts}>
            {area.height > 0 && <>
              {two && <View of={data} chart="season" product={names.product(data.product)} />}
              <View of={data} chart={shown} product={names.product(data.product)} flows={flows} />
            </>}
          </div>
        </div>}
    </Panel>
  );
}

/** This month by kind of transport, against its past. */
function Modes({ of }: { of: Corridor }) {
  const [measure, { width }] = useSize<HTMLDivElement>(), trade = of.kind !== "domestic";
  // A kind of transport that EIA has not reported here for five years has nothing to say beside the others. Its past is in the history.
  const rows = useMemo(() => of.modes.filter((m, i) => i === 0 || m.volume.value !== null || m.high.value !== null), [of]);
  const columns = useMemo(() => {
    const all = of.modes[0]!, name = (m: Mode) => `${of.origin_name} to ${of.destination_name}, ${m.name.toLowerCase()}`, kbd = { unit: "kb/d", hideUnit: true, grow: 1 };
    const full: Ranked<Mode>[] = [
      { id: "mode", need: 0, header: "Transport", width: 112, value: (m) => m.name },
      { id: "now", need: 0, header: month(of.period), ...kbd, width: 74, value: (m) => m.volume.value, text: (m) => some(m.volume.value), lineage: (m) => m.volume.ref, strong: true },
      { id: "share", need: 3, header: "Share", unit: "%", about: "Share of the corridor", width: 68, grow: 1, value: (m) => m.share_of_corridor, lineage: (m) => (m.share_of_corridor === null ? null : shareOf(`${name(m)}, share of the corridor`, { label: m.name, value: m.volume.value, ref: m.volume.ref }, { label: all.name, value: all.volume.value, ref: all.volume.ref })) },
      { ...againstNormal<Mode>((m) => m.volume, name), need: 1 },
      { id: "change", need: 5, header: "On month", about: "Change on the month before, kb/d", ...kbd, width: 72, change: true, value: (m) => m.volume.change, lineage: (m) => compared(m.volume, name(m), "change") },
      { id: "yoy", need: 4, header: "On year", about: "Change on the same month last year, kb/d", ...kbd, width: 64, change: true, value: (m) => m.volume.yoy, lineage: (m) => compared(m.volume, name(m), "yoy") },
      { id: "high", need: 2, header: "Highest", about: "Highest month observed in the last five years, kb/d. This is not a capacity.", ...kbd, width: 64, value: (m) => m.high.value, text: (m) => some(m.high.value), tip: (m) => (m.high.month ? month(m.high.month) : undefined), lineage: (m) => (m.high.month && m.keys.length === 1 ? `series:${m.keys[0]}@${m.high.month}` : null) },
      { id: "when", need: 6, header: "Reached", about: "The month of the highest figure", width: 74, grow: 1, value: (m) => m.high.month, text: (m) => (m.high.month ? month(m.high.month) : "") },
    ];
    return trade ? full.filter((c) => c.id !== "share") : full;
  }, [of, trade]);
  return <div ref={measure} className={s.modes}><DataTable label={`${of.origin_name} to ${of.destination_name} by transport`} {...useRoom(columns, width)} rows={rows} rowKey={(m) => m.mode} weight={(m) => (m === rows[0] && rows.length > 1 ? "total" : undefined)} /></div>;
}

function View({ of, chart, product, flows }: { of: Corridor; chart: Chart; product: string; flows?: Flows }) {
  const label = `${product}, ${of.origin_name} to ${of.destination_name}`, choose = usePickMonth();
  const season = useMemo(() => of.seasonal && { ...of.seasonal, freq: "M", unit: "kb/d" }, [of]), history = useMemo(() => of.history.map((l) => ({ ...l, colour: MODES[l.id] })), [of]), share = useMemo(() => (of.share_history ? [{ ...of.share_history, colour: "--current" as const }] : []), [of]);
  if (chart === "route") return flows ? <Route of={of} flows={flows} /> : null;
  if (chart === "season") return season ? <Titled text={of.typical?.text}><SeasonalChart label={`${label}, through the year`} data={season} onPickDate={choose} /></Titled> : <Empty title="Nothing to draw">EIA has not reported this corridor.</Empty>;
  if (chart === "share") return share.length ? <Titled text={`Share of ${of.share_of}, percent.`}><LineChart label={`${label}, share of ${of.share_of}`} lines={share} at={of.period} onPickDate={choose} /></Titled> : <Empty title="No share to show">EIA does not publish the total that this would be a share of.</Empty>;
  return <LineChart label={`${label}, history by transport`} lines={history} zero at={of.period} onPickDate={choose} />;
}
const Titled = ({ text, children }: { text?: string; children: ReactNode }) => <div className={s.titled}>{text && <p>{text}</p>}{children}</div>;

/** The ways to move the product here, what else moves along them, and what nobody publishes. */
function Route({ of, flows }: { of: Corridor; flows: Flows }) {
  const set = useApp((a) => a.set), back = of.reverse, way = ends(flows.corridor ?? ""), parts = of.detail.map((l) => ({ name: l.name.replace(/^Into /, ""), value: l.values.at(-1) ?? null, ref: l.key ? `series:${l.key}@${of.period}` : null }));
  return (
    <div className={s.route}>
      {of.routes.length > 0 && <Ways of={of} />}
      {((back && way) || parts.length > 0 || of.other_products.length > 0) && <table className={s.facts}>
        {back && way && <tbody><tr><th colSpan={2}>The way back</th></tr><tr><td><TextButton onClick={() => flows.pick(`${way.destination}>${way.origin}`)}>{back.origin_name} to {back.destination_name}</TextButton></td><td><Num of={back.volume} showUnit /></td></tr></tbody>}
        {parts.length > 0 && <tbody><tr><th colSpan={2}>Parts of the East Coast</th></tr>{parts.map((p) => <tr key={p.name}><td>{p.name}</td><td><Num value={p.value} unit="kb/d" lineage={p.ref} showUnit /></td></tr>)}</tbody>}
        {of.other_products.length > 0 && <tbody><tr><th colSpan={2}>Other products on the same corridor</th></tr>{of.other_products.map((o) => <tr key={o.product}><td><TextButton onClick={() => set({ product: o.product })}>{o.name}</TextButton></td><td><Num of={o.volume} showUnit /></td></tr>)}</tbody>}
      </table>}
      <table className={s.facts}>
        <tbody><tr><th colSpan={2}>Not published</th></tr>{of.unavailable.map((u) => <tr key={u.field}><td>{u.field.charAt(0).toUpperCase() + u.field.slice(1)}</td><td className={s.why}>{u.reason}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

const PARTS = { cost: { header: "Cost", unit: "$/bbl", about: "Tariff or freight of a typical trip. Terminal fees, losses, duty and insurance are not in it." }, days: { header: "Days", unit: "days", about: "Days in the pipeline, at sea or on the rails. Waiting and loading are not in it." }, capacity: { header: "Capacity", unit: "kb/d", about: "Published capacity for all products together, kb/d" } } as const;
const dated = (as_of: string | null | undefined) => (!as_of ? "" : /^\d{4}-\d{2}/.test(as_of) ? month(`${as_of.slice(0, 7)}-01`) : as_of);

/** What public sources say about a typical trip. EIA does not name the carrier, so no volume belongs to a line. */
function Ways({ of }: { of: Corridor }) {
  const [measure, { width }] = useSize<HTMLDivElement>();
  const columns = useMemo(() => {
    const name = `${of.origin_name} to ${of.destination_name}`;
    const figure = (id: keyof typeof PARTS, need: number, wide: number): Ranked<Way> => ({
      id, need, ...PARTS[id], hideUnit: id !== "cost", width: wide, grow: 1, value: (w) => w[id]?.value, text: (w) => (w[id] ? num(w[id].value, PARTS[id].unit) : NOT_AVAILABLE), flag: (w) => w[id]?.data_class === "SCENARIO",
      tip: (w) => { const f = w[id]; return f ? `${f.basis}${f.dated ? `, ${f.dated}` : ""}.${f.low < f.high ? ` Between ${num(f.low, f.unit)} and ${num(f.high, f.unit)}.` : ""}` : "BARREL found no public figure for this date."; },
      lineage: (w) => (w[id] ? onRecord(`${PARTS[id].header} by ${w.name.toLowerCase()}, ${name}`, w[id]) : null),
    });
    const span = (id: "cost" | "days", need: number): Ranked<Way> => ({ id: `${id}.span`, need, header: "Low to high", width: 98, grow: 1, value: (w) => (w[id] ? `${num(w[id].low, PARTS[id].unit)} to ${num(w[id].high, PARTS[id].unit)}` : null), text: (w) => (w[id] ? `${num(w[id].low, PARTS[id].unit)} to ${num(w[id].high, PARTS[id].unit)}` : "") });
    return [
      { id: "way", need: 0, header: "Typical trip", width: 112, value: (w: Way) => w.name },
      figure("cost", 1, 76), span("cost", 3), { id: "dated", need: 5, header: "Cost date", about: "When the tariff or the freight applied", width: 72, grow: 1, value: (w: Way) => w.cost?.as_of, text: (w: Way) => dated(w.cost?.as_of) },
      figure("days", 1, 52), span("days", 6), figure("capacity", 2, 72),
    ];
  }, [of]);
  return (
    <div ref={measure} className={s.ways}>
      <DataTable label={`Ways from ${of.origin_name} to ${of.destination_name}`} {...useRoom(columns, width)} rows={of.routes} rowKey={(w) => w.mode} />
      {of.routes.map((w) => <p key={w.mode}><b>{w.name}.</b> {w.about}</p>)}
    </div>
  );
}
