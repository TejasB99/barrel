import { useMemo } from "react";
import { inPlace, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { LineChart, type ChartEvent } from "@/charts";
import { Button, ClassTag, DataTable, day, delta, Empty, inSentence, month, num, Panel, Segmented, shortDay, Sparkline, useSize, type Column } from "@/ui";
import { Calls } from "./Calls";
import { alertsAt, classesOf, figuresAt, routesAt, stockOf, wide, type Alert, type Drawing, type Figure, type Route } from "./facts";
import type { Frames } from "./time";
import s from "./replay.module.css";

interface Props { frames: Frames; i: number; isBlind: boolean; /** What the chart draws. */ drawn: Drawing | null; stale: boolean }

/** One figure over the whole replay. In blind mode the line ends at the week on screen, and the axis keeps the room for what will come. */
export function FigureChart({ frames, i, isBlind, drawn, main, code, onPickDate, stale }: Props & { /** The event that the replay is about. */ main: string | null; code: string | null; onPickDate?: (date: string) => void }) {
  const region = useApp((a) => a.region), vocab = useVocab(), known = vocab.region(region), place = known?.short ?? region;
  const events = useMemo((): ChartEvent[] => frames.events.filter((e) => (e.id === main || e.id === code) && e.from_frame <= i).map((e) => ({ date: frames.dates[e.from_frame]!, end: isBlind || e.to_frame === null ? undefined : frames.dates[e.to_frame], label: e.title })), [frames, main, code, i, isBlind]);
  if (!drawn) {
    const near = [wide(region), "US"].find((r) => r !== region && stockOf(frames, r)), name = near && vocab.region(near)?.short;
    return (
      <Panel title={`${place}: no weekly stocks`} stale={stale}>
        <Empty title="Nothing to draw for this region" action={near && name && <Button onClick={() => useApp.getState().set({ region: near })}>Show {name}</Button>}>EIA publishes no weekly stocks of {inSentence(frames.product_name)} {known ? inPlace(known) : `for ${region}`}.</Empty>
      </Panel>
    );
  }
  // Some figures are about a wider region than the one on screen, or about none.
  const title = drawn.place === null ? drawn.title : `${drawn.place ? vocab.region(drawn.place)?.short : place}: ${inSentence(drawn.title)}`;
  return (
    <Panel title={title} file={`${frames.product_name}, ${title}`} unit={drawn.unit || undefined} classes={drawn.data_class} stale={stale} source={drawn.id.startsWith("weather:") ? "NOAA" : "EIA"} date={isBlind ? `Known on ${day(frames.released[i]!)}` : i < frames.dates.length - 1 ? `Grey: after ${day(frames.dates[i]!)}` : `Week to ${day(frames.dates[i]!)}`}>
      <LineChart label={title} lines={drawn.lines} bands={drawn.bands} events={events} at={drawn.at} until={isBlind ? drawn.at : undefined} scale={drawn.scale} onPickDate={onPickDate} gutter={46} empty="Nothing had been published by this week." />
    </Panel>
  );
}

const VIEWS = [{ value: "figures", label: "Figures" }, { value: "routes", label: "Movements" }, { value: "alerts", label: "Alerts" }, { value: "calls", label: "Your call" }] as const;
type View = (typeof VIEWS)[number]["value"];

interface ListProps extends Props { onLine: (id: string | null) => void; onGo: (frame: number) => void; /** A movement under the pointer, which the map then shows. */ onPoint: (id: string | null) => void }

/** What was known about the region on screen. A row draws its line in the chart above. */
export function FigureList(props: ListProps) {
  const { frames, i, isBlind, stale, onLine, drawn } = props, region = useApp((a) => a.region), vocab = useVocab(), place = vocab.region(region)?.short ?? region;
  const [text, setView] = useParam<View>("list", "figures"), view = VIEWS.some((v) => v.value === text) ? text : "figures";
  const area = wide(region), around = area === region ? place : vocab.region(area)?.short ?? area;
  const title = { figures: isBlind ? `${place}: what was known` : `${place}: figures`, routes: `${around}: movements`, alerts: "Alerts, all regions", calls: "Your call" }[view];
  const tools = <Segmented<View> small label="List" value={view} onChange={setView} options={[...VIEWS]} />;
  const routes = useMemo(() => (view === "routes" ? routesAt(frames, region, i) : null), [view, frames, region, i]), rows = useMemo(() => (view === "figures" ? figuresAt(frames, region, i) : []), [view, frames, region, i]), alerts = useMemo(() => (view === "alerts" ? alertsAt(frames, i) : []), [view, frames, i]);
  const when = routes ? month(routes.month) : `Week to ${day(frames.dates[i]!)}`;
  return (
    <Panel title={title} file={`${frames.product_name}, ${title}, ${inSentence(when)}`} unit={view === "routes" ? "kb/d" : undefined} classes={alerts.length ? "DERIVED" : classesOf(routes?.routes ?? rows)} note={routes ? when : undefined} tools={tools} stale={stale} {...(view === "calls" ? {} : { source: "EIA", date: when })}
      footer={view === "figures" ? <FigureNote {...props} /> : routes ? `EIA published ${month(routes.month)} on ${day(routes.published!)}.${area === region ? "" : " It reports movements for the whole East Coast only."}` : alerts.length ? "Usual: the same weeks of the five years before. An alert does not say why." : undefined}>
      {view === "figures" && <Figures rows={rows} drawn={drawn?.id ?? null} onLine={onLine} />}
      {view === "routes" && (routes ? <Routes key={region} routes={routes.routes} drawn={drawn?.id ?? null} onLine={onLine} onPoint={props.onPoint} /> : <Empty title="No month yet">EIA had published no monthly movements for these weeks.</Empty>)}
      {view === "alerts" && <Alerts alerts={alerts} product={inSentence(frames.product_name)} drawn={drawn?.id ?? null} />}
      {view === "calls" && <Calls frames={frames} i={i} isBlind={isBlind} onGo={props.onGo} />}
    </Panel>
  );
}

function FigureNote({ frames, i, isBlind }: Props) {
  const region = useApp((a) => a.region), hasPrices = frames.prices.length > 0;
  return <>{region.length > 2 && stockOf(frames, region) ? "By week, EIA reports only stocks for parts of the East Coast. " : ""}{hasPrices && (isBlind ? `Newest price that EIA had published by ${day(frames.released[i]!)}.` : "Prices are averages of the week.")}</>;
}

const forWhen = (r: Figure) => (!r.period ? "" : r.freq === "M" ? month(r.period) : shortDay(r.period));
/** A narrow table gives its room to names and figures. A wide one shows how each figure came to where it is. */
const NARROW = 480, WIDE = 690;
/** A figure with its unit behind it, for a column in which the units differ. */
const Reading = ({ value, unit, digits, isGap }: Pick<Figure, "value" | "unit" | "digits" | "isGap">) => <span className={s.value}><b>{(isGap ? delta : num)(value, unit, digits)}</b><i>{value !== null && unit}</i></span>;
/** A name, with a tag if EIA did not report the figure itself. */
const Name = ({ of: r }: { of: Pick<Figure | Route, "name" | "data_class"> }) => <><span className={s.name} data-tip-cut={r.name}>{r.name}</span>{r.data_class !== "REPORTED" && <ClassTag of={r.data_class} />}</>;

function Figures({ rows, drawn, onLine }: { rows: Figure[]; drawn: string | null } & Pick<ListProps, "onLine">) {
  const [box, { width }] = useSize<HTMLDivElement>(), isNarrow = width > 0 && width < NARROW, isWide = width >= WIDE;
  const every = useMemo((): Column<Figure>[] => [
    { id: "name", header: "Figure", width: isNarrow ? 150 : 264, grow: 1, align: "left", value: (r) => r.name, cell: (r) => <Name of={r} /> },
    { id: "value", header: "Value", unit: (r) => r.unit, width: 95, value: (r) => r.value, lineage: (r) => r.lineage, cell: (r) => <Reading value={r.value} unit={r.unit} digits={r.digits} isGap={r.isGap} /> },
    { id: "change", header: "Change", about: "On the week or the month before", unit: (r) => r.unit, width: 59, change: true, value: (r) => r.change, text: (r) => delta(r.change, r.unit, r.digits), tip: (r) => (r.change === null ? "There is no earlier figure to compare with." : undefined) },
    { id: "path", header: "Lately", picture: true, about: "The weeks and months of this replay up to here, 26 weeks or 12 months at most", width: 128, align: "left", value: () => null, cell: (r) => <Sparkline values={[...r.path]} label={`${r.name}, up to ${forWhen(r)}`} width={112} height={18} /> },
    { id: "period", header: "For", about: "The week, month or trading day that the figure describes", width: 64, align: "left", value: (r) => r.period, text: forWhen },
    { id: "published", header: "Public", about: "The day on which it became public", width: 66, align: "left", value: (r) => r.published, text: (r) => (r.published ? `${r.isBy ? "by " : ""}${shortDay(r.published)}` : r.unpublished ? "daily" : ""), tip: (r) => (!r.published ? r.unpublished : r.isBy ? "EIA had published it by this day. The exact day is not known." : undefined) },
  ], [isNarrow]), columns = useMemo(() => every.filter((c) => (c.id === "path" ? isWide : c.id === "period" ? !isNarrow : true)), [every, isNarrow, isWide]);
  return (
    <div ref={box} className={s.fill}>
      <DataTable label="Figures" columns={columns} fileColumns={every} classOf={(r) => r.data_class} rows={rows} rowKey={(r) => r.id} sectionOf={isNarrow ? undefined : (r) => r.section} selected={drawn} onSelect={(r) => onLine(r.id)} rowTip={(r) => r.about} empty="EIA had published nothing about this region by this week." />
    </div>
  );
}

/** Movements that touch the region in the newest month that was public. The map draws the same ones. */
function Routes({ routes, drawn, onLine, onPoint }: { routes: Route[]; drawn: string | null } & Pick<ListProps, "onLine" | "onPoint">) {
  const [box, { width }] = useSize<HTMLDivElement>(), isWide = width >= NARROW;
  const columns = useMemo((): Column<Route>[] => [
    { id: "name", header: "Route", width: 200, grow: 1, align: "left", value: (r) => r.name, cell: (r) => <Name of={r} /> },
    ...(isWide ? [{ id: "path", header: "Lately", picture: true, about: "The months of this replay up to here, 12 at most", width: 104, align: "left", value: () => null, cell: (r: Route) => <Sparkline values={[...r.path]} label={`${r.name}, by month`} width={88} height={18} /> } satisfies Column<Route>] : []),
    { id: "value", header: "Volume", unit: "kb/d", hideUnit: true, width: 74, value: (r) => r.value },
    { id: "change", header: "Change", about: "On the month before", unit: "kb/d", hideUnit: true, width: 74, change: true, value: (r) => r.change },
  ], [isWide]);
  return (
    <div ref={box} className={s.fill}>
      <DataTable label="Movements" columns={columns} classOf={(r) => r.data_class} rows={routes} rowKey={(r) => r.id} sectionOf={(r) => r.way} sortable selected={drawn} onSelect={(r) => onLine(r.id)} onHover={(r) => onPoint(r && r.id.slice("route:".length))} empty="EIA reports no movements to or from this region." />
    </div>
  );
}

const since = ({ weeks, isOlder, isFading }: Alert) => `${isOlder && weeks > 1 ? `${weeks} weeks or more` : weeks === 1 ? "new" : `${weeks} weeks`}${isFading ? ", ending" : ""}`;

/** What BARREL's own rules would have flagged with the figures of that week: how far each one stood from usual, and for how long. */
function Alerts({ alerts, product, drawn }: { alerts: Alert[]; product: string; drawn: string | null }) {
  const [box, { width }] = useSize<HTMLDivElement>(), isNarrow = width > 0 && width < NARROW, isWide = width >= WIDE, region = useApp((a) => a.region), vocab = useVocab();
  const columns = useMemo((): Column<Alert>[] => {
    const place = (a: Alert) => vocab.region(a.region)?.short ?? (a.region === "CUSHING" ? "Cushing" : a.region), isGap = (a: Alert) => a.name === "Four-week stock change";
    return [
      { id: "name", header: "Figure", width: 200, grow: 1, align: "left", value: (a) => `${place(a)}: ${inSentence(a.name)}`, cell: (a) => <span className={s.name} data-direction={a.isFading ? "ending" : a.direction} data-tip-cut={a.name}>{isNarrow ? `${place(a)}: ${inSentence(a.name)}` : a.name}</span> },
      { id: "value", header: "Reading", unit: (a) => a.unit, width: 97, value: (a) => a.value, lineage: (a) => a.lineage, cell: (a) => <Reading value={a.value} unit={a.unit} isGap={isGap(a)} /> },
      { id: "usual", header: "Usual", about: "The middle of the same weeks, and of those beside them, in the five years before", width: 62, unit: (a) => a.unit, value: (a) => a.usual, text: (a) => (isGap(a) ? delta : num)(a.usual, a.unit) },
      ...(isWide ? [{ id: "path", header: "Lately", picture: true, about: "The weekly figure up to here, 26 weeks at most. For a change in stocks: the stocks.", width: 128, align: "left", value: () => null, cell: (a: Alert) => <Sparkline values={[...a.path]} label={`${place(a)}: ${inSentence(a.name)}`} width={112} height={18} /> } satisfies Column<Alert>] : []),
      { id: "weeks", header: "On for", unit: "weeks", hideUnit: true, about: "Reports in a row with this alert", width: 108, align: "left", value: (a) => a.weeks, text: since, tip: (a) => (a.isFading ? "The figure is back near its usual level. One more such report ends the alert." : undefined) },
    ];
  }, [vocab, isNarrow, isWide]);
  const show = (a: Alert) => { const { set, params: { line: _, ...rest } } = useApp.getState(); set({ region: a.home, params: a.line === "stocks" ? rest : { ...rest, line: a.line } }); };
  return (
    <div ref={box} className={s.fill}>
      <DataTable label="Alerts" columns={columns} classOf={() => "DERIVED"} rows={alerts} rowKey={(a) => a.text} sectionOf={isNarrow ? undefined : (a) => vocab.region(a.region)?.short ?? "Cushing"} selected={alerts.find((a) => a.home === region && a.line === drawn)?.text ?? null} onSelect={show} onHover={(a) => useApp.getState().hover(a?.home ?? null)} rowTip={(a) => a.text}
        empty={`No alert stood in this week: every watched figure of ${product} was within its usual range.`} />
    </div>
  );
}
