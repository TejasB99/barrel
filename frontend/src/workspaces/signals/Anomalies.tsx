import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { inPlace, useVocab, type Vocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { atStart, Button, cx, DataTable, day, delta, Empty, inSentence, num, Panel, PanelGrid, Segmented, Select, SplitPane, useSize, withUnit, type Column, type MethodPart, type Sort } from "@/ui";
import { AlertChart, useFigure } from "./AlertChart";
import { Early, Gap, Notes, useNotes, Waiting } from "./bits";
import { useCoverage, useStale, useSubject } from "./data";
import { Distance, DistanceHead, sizeInWords } from "./Distance";
import { firstWeek, furthest, isNew, LEVEL, reachOf, wholeRank } from "./facts";
import { Ordinary, Quality, Reason } from "./Reason";
import s from "./signals.module.css";

export type Alert = Schema<"MarketAlert">;
type Status = "active" | "ended" | "all";
/** The most the server sends at once. */
const MOST = 500;

/** Which figures are unusual now or were before, how far from normal they are, and why each alert was raised. */
export function Anomalies() {
  const subject = useSubject(), { product, region, at, asOf, week } = subject, vocab = useVocab(), { set } = useApp.getState();
  const [status, setStatus] = useParam<Status>("status", "active"), [ofProduct, setOfProduct] = useParam("of", ""), [inRegion, setInRegion] = useParam("in", ""), [chosen, setChosen] = useParam("alert", ""), [, setFigure] = useParam("figure", ""), [side, setSide] = useParam<"why" | "quality">("side", "why");
  // Everything that is on now answers for the market in the top bar. The filters only change the list.
  const { query: known, ready, dated, gap, early } = useCoverage("anomalies", subject), now = useApi("/api/signals/anomalies", { at, status: "active", limit: MOST }, { enabled: dated });
  const list = useApi("/api/signals/anomalies", { at, status, limit: MOST, product: ofProduct || undefined, region: inRegion || undefined }, { enabled: dated }), stale = useStale(list, [at, asOf, status, ofProduct, inRegion].join("|"));
  const [measure, size] = useSize<HTMLDivElement>();

  const rows = useMemo(() => list.data && largestFirst(list.data.alerts), [list.data]), here = largestFirst(now.data?.alerts.filter((a) => a.region === region && (a.product === product || a.drivers.some((x) => x.product === product))) ?? []);
  // A chosen alert holds while its market is on screen. After that the market in the top bar decides.
  const belongs = (a: Alert) => (a.product === product || a.product === "ALL") && (a.region === region || !vocab.region(a.region));
  const alert = [...(rows ?? []), ...(now.data?.alerts ?? [])].find((a) => a.id === chosen && belongs(a)) ?? here[0] ?? null;
  const choose = (a: Alert) => { set({ ...(vocab.product(a.product) && { product: a.product }), ...(vocab.region(a.region) && { region: a.region }) }); setChosen(a.id); setFigure(null); };
  // The more room, the more columns: first the peak and how sure the alert is, then the distances as a picture, then the sentence.
  const least = status === "active" ? 1064 : 1126, wide = size.width >= 1730, full = !size.width || size.width >= least, drawn = size.width >= least + 112;
  const rule = list.data?.quality.thresholds.find((x) => x.used), [columns, every] = useMemo(() => [{ wide, full, drawn }, { wide: true, full: true, drawn: true }].map((room) => columnsOf(vocab, room, status, rows ?? [], rule)) as [Column<Alert>[], Column<Alert>[]], [vocab, wide, full, drawn, status, rows, rule]), figure = useFigure(alert, subject, ready);
  useNotes(useMemo(() => list.data && notesOf(list.data), [list.data]));

  const p = vocab.product(product), r = vocab.region(region), market = p && r && `${p.short} ${inPlace(r)}`;
  // No alert does not mean an ordinary market, so the sentence names the figure that comes closest to one.
  const nearest = !alert && !figure.stale && figure.data ? furthest(figure.data.measures) : null;
  const total = list.data?.total ?? 0;
  const options = (all: string, names: { id: string; short: string }[]) => [{ value: "", label: all }, ...names.map((x) => ({ value: x.id, label: x.short }))];
  // Two panels side by side when there is room, otherwise one with a switch in its header.
  const swap = wide ? undefined : <Segmented small label="Beside the chart" value={side} onChange={setSide} options={[{ value: "why", label: alert ? "This alert" : "This market" }, { value: "quality", label: "All alerts" }]} />;
  const why = alert ? <Reason alert={alert} now={now} figure={figure} tools={swap} onPickDate={subject.pickWeek} /> : <Ordinary figure={figure} market={market ?? ""} tools={swap} onPickDate={subject.pickWeek} />;
  if (early) return <Early view={early} />;
  if (known.error) return <Waiting rows={9} request={known} />;
  return (
    <div ref={measure} className={s.room}>
      <SplitPane id="signals-anomalies" direction="column" initial="content" most={0.62} min={[190, 372]}>
        <Panel className={s.long} title={status === "active" ? "Alerts that are on" : status === "ended" ? "Alerts that have ended" : "All alerts"} classes={rows && (rows.some((a) => a.kind === "combination") ? ["REPORTED", "DERIVED", "ESTIMATED"] : ["REPORTED", "DERIVED"])} stale={stale} source="EIA" date={week && `Week ending ${day(week)}`}
          note={rows && total > 0 && <>{noteOf(status, rows, total)}</>} footer={list.data && <Notes><span>{list.data.limitations[0]}</span></Notes>}
          tools={<>
            <Select small label="Filter by product" prefix="Product" value={ofProduct} onChange={(v) => setOfProduct(v || null)} options={options("All", vocab.products.filter((x) => ["GASOLINE", "DISTILLATE", "JET", "CRUDE"].includes(x.id)))} />
            <Select small label="Filter by region" prefix="Region" value={inRegion} onChange={(v) => setInRegion(v || null)} options={options("All", [...vocab.regions, { id: "CUSHING", short: "Cushing" }])} />
            <Segmented small label="Which alerts" value={status} onChange={setStatus} options={[{ value: "active", label: "On now" }, { value: "ended", label: "Ended" }, { value: "all", label: "All" }]} />
          </>}>
          {market && now.data && !gap && (
            <p className={s.answer}><b>{market}:</b> {here.length ? `${here.length === 1 ? "one alert is" : `${num(here.length, "", 0)} alerts are`} on, for ${inWords(here.map((a) => (a.kind === "combination" ? "an unusual combination" : inSentence(a.measure_label)) + (a.fading ? " (fading)" : isNew(a) ? " (new)" : "")))}.` : `no alert is on.${nearest ? ` Furthest from normal: ${inSentence(nearest.label)}, ${num(Math.abs(nearest.score!), "", 1)} times the usual spread ${nearest.score! < 0 ? "below" : "above"} it.` : ""}`}</p>
          )}
          {list.error || !rows ? <Waiting rows={9} request={list} /> : (
            <div className={s.fits}><DataTable key={status} label="Alerts" sort={status === "active" ? BY_SIZE : undefined} columns={columns} fileColumns={every} classOf={(a) => a.value.data_class} rows={rows} rowKey={(a) => a.id} sortable follow selected={alert?.id ?? null} onSelect={choose} onHover={(a) => useApp.getState().hover(a?.region ?? null)}
              weight={(a) => (a.fading || !a.active ? "quiet" : undefined)} rowTip={(a) => a.headline}
              empty={<Empty title={status === "active" ? "No alert is on for this choice" : "There are no alerts for this choice"} action={(ofProduct || inRegion) ? <Button small onClick={() => { setOfProduct(null); setInRegion(null); }}>Show every market</Button> : undefined}>{status === "active" ? "An alert starts when a figure is far outside its usual range for the time of year." : "Try another product, region or status."}</Empty>} /></div>
          )}
        </Panel>
        <PanelGrid columns={wide && (alert || !gap) ? "minmax(0, 1.5fr) minmax(0, 1fr) minmax(0, 1fr)" : "minmax(0, 1.55fr) minmax(0, 1fr)"}>
          {!alert && gap ? <><Panel title="Figures against normal"><Gap view={gap} /></Panel><Quality now={now} /></>
            : <><AlertChart figure={figure} subject={subject} />{(wide || side === "why") && why}{(wide || side === "quality") && <Quality now={now} tools={swap} />}</>}
        </PanelGrid>
      </SplitPane>
    </div>
  );
}

const BY_SIZE: Sort = { column: "score", descending: true };
/** The server puts the surest alerts first. A trader looks for the largest. Those that have ended keep their order, newest first, after the ones that are on. */
const largestFirst = (alerts: Alert[]) => [...alerts].sort((a, b) => Number(b.active) - Number(a.active) || (a.active ? (b.strength ?? 0) - (a.strength ?? 0) : 0));
/** How many there are, what changed with the latest report, and how they are ordered. */
const noteOf = (status: Status, rows: Alert[], total: number) => {
  if (status !== "active") return `${total > MOST ? `the first ${MOST} of ${num(total, "", 0)}` : num(total, "", 0)}, ${status === "ended" ? "newest first" : "those still on first"}`;
  const fresh = rows.filter(isNew).length, fading = rows.filter((a) => a.fading).length;
  return `${num(total, "", 0)}, ${fresh ? `${num(fresh, "", 0)} of them new, ` : ""}${fading ? `${num(fading, "", 0)} fading, ` : ""}largest first`;
};
/** "imports", "imports and production", "imports, production and stocks". A figure is named once. */
const inWords = (names: string[]) => { const list = [...new Set(names)]; return list.length > 1 ? `${list.slice(0, -1).join(", ")} and ${list.at(-1)}` : list[0]!; };
const placeName = (vocab: Vocab, a: Alert) => vocab.region(a.region)?.short ?? atStart(a.region.toLowerCase());

const notesOf = (d: Schema<"AlertsResponse">): MethodPart[] => [
  { title: "How an alert is raised", lines: [d.methods.seasonal, d.methods.level_shift, d.methods.combination] },
  { title: "How repeated and false alerts are kept down", lines: [d.quality.sentence] }, { title: "Limits", lines: d.limitations },
];

type Rule = Schema<"AlertsResponse">["quality"]["thresholds"][number];
function columnsOf(vocab: Vocab, { wide, full, drawn }: { wide: boolean; full: boolean; drawn: boolean }, status: Status, rows: Alert[], rule: Rule | undefined): Column<Alert>[] {
  const product = (a: Alert) => (a.product === "ALL" ? "Several" : (vocab.product(a.product)?.short ?? a.product)), unit = (a: Alert) => (a.kind === "combination" ? "" : a.value.unit);
  const reach = reachOf(rows.flatMap((a) => (a.kind === "combination" ? [] : [a.score, a.peak_score])));
  return [
    { id: "region", header: "Region", width: 106, value: (a) => placeName(vocab, a) },
    { id: "product", header: "Product", width: 72, align: "left", value: product },
    { id: "measure", header: "Figure", width: 146, align: "left", value: (a) => a.measure_label, tip: (a) => a.value.note ?? undefined },
    { id: "value", header: "Reading", about: "The latest week while the alert is on. The most unusual week once it has ended.", width: 62, value: (a) => (a.kind === "combination" ? null : a.value.value), text: (a) => written(a, a.value.value), lineage: (a) => a.value.ref },
    { id: "normal", header: "Normal", about: "The middle of the comparable weeks in the last five years", width: 58, value: (a) => a.normal, text: (a) => written(a, a.normal) },
    { id: "difference", header: "Gap", about: "The reading less its normal", width: 58, value: (a) => a.difference, text: (a) => (a.kind === "combination" ? "" : delta(a.difference, a.value.unit)) },
    { id: "unit", header: "Unit", width: 52, align: "left", value: unit, cell: (a) => <span className={s.faint}>{unit(a)}</span> },
    { id: "gap", header: "Gap", unit: "%", about: "The gap as a share of normal", width: 60, change: true, value: (a) => a.difference_pct, text: (a) => (a.difference_pct === null ? "" : delta(a.difference_pct, "%")), tip: noShare },
    { id: "score", header: "Size", about: `The distance from normal in units of the usual spread.${rule ? ` An alert starts at ${num(rule.enter, "", 0)} and ends below ${num(rule.exit, "", 0)}.` : ""} For a combination it is a percentile.`, width: 50, change: true, value: (a) => sizeOf(a, a.score), rank: (a) => a.strength, text: (a) => textOf(a, a.score), tip: (a) => SIZES[a.kind] },
    ...(full ? [{ id: "peak", header: "Peak", about: "The largest size so far", width: 50, value: (a) => sizeOf(a, a.peak_score), rank: (a) => rankOf(a, a.peak_score), text: (a) => textOf(a, a.peak_score), tip: (a) => `Week ending ${day(a.peak_at)}` }] as Column<Alert>[] : []),
    ...(drawn ? [{ id: "distance", header: "Peak in the week ending", head: <DistanceHead reach={reach} />, about: "The two sizes on one scale. Dot: the reading. Mark: the peak. An alert fades when the dot is back in the grey band.", width: 112, grow: 1, value: (a) => a.peak_at, rank: (a) => rankOf(a, a.score), cell: (a) => <Distance alert={a} reach={reach} exit={rule?.exit ?? 0} />, tip: sizeInWords }] as Column<Alert>[] : []),
    { id: "weeks", header: "Weeks", about: "Weekly reports from the first unusual week to the last one", width: 50, digits: 0, value: (a) => a.weeks },
    { id: "start", header: "Since", width: 80, value: firstWeek, text: (a) => day(firstWeek(a)), tip: (a) => (firstWeek(a) === a.start ? undefined : `BARREL found it with the figures for the week ending ${day(a.start)}`) },
    ...(full ? [{ id: "rarity", header: "Rarer than", unit: "%", about: "Share of earlier weeks that were closer to normal than this one", width: 86, value: (a) => (a.rarity === null ? null : 100 - a.rarity), text: (a) => (a.rarity === null ? "" : a.rarity < 0.05 ? ">99.9" : num(100 - a.rarity, "%")) },
      { id: "confidence", header: "Confidence", width: 76, align: "left", value: (a) => atStart(a.confidence), rank: (a) => LEVEL[a.confidence], tip: (a) => a.confidence_reason }] as Column<Alert>[] : []),
    { id: "status", header: "Status", width: status === "active" ? 58 : 120, grow: drawn ? 0 : 1, align: "left", value: statusOf, rank: (a) => (a.active ? (a.fading ? "1" : "0") : a.last), cell: (a) => <span className={cx((a.fading || !a.active) && s.faint)}>{statusOf(a)}</span>, tip: (a) => (a.fading ? "The latest week is back inside the usual spread. One more such week ends the alert." : isNew(a) ? "Raised with the latest weekly report" : undefined) },
    ...(wide ? [{ id: "words", header: "In words", width: 480, grow: 1, align: "left", value: (a) => a.headline, text: inBrief, tip: (a) => a.headline }] as Column<Alert>[] : []),
  ];
}
/** The sentence without what other columns say: how long the alert has lasted, and whether it is fading. */
const inBrief = (a: Alert) => { const said = a.headline.split(/(?<=\.) /), end = said.findIndex((x) => /^(This (has lasted|is the first)|The gap was|It was over|The alert )/.test(x)); return (end > 0 ? said.slice(0, end) : said).join(" "); };
const statusOf = (a: Alert) => (a.fading ? "Fading" : isNew(a) ? "New" : a.active ? "On" : `Last on ${day(a.last)}`);
/** A combination has a rank among earlier weeks instead of a distance. Only the strength that the server gives it compares it with the others. */
const sizeOf = (a: Alert, score: number | null) => (a.kind === "combination" && score !== null ? withUnit(wholeRank(score), "%", 0) : score);
const textOf = (a: Alert, score: number | null) => { const size = sizeOf(a, score); return typeof size === "string" ? size : delta(size, "", 1); };
/** The larger distance is the more unusual one, whichever way it points. */
const rankOf = (a: Alert, score: number | null) => (a.kind === "combination" || score === null ? null : Math.abs(score));
const SIZES: Partial<Record<Alert["kind"], string>> = { level_shift: "A lasting step, measured in standard errors", combination: "More unusual than this share of earlier weeks" };
/** A reading or its normal. The stock change is a change in itself, so it carries a sign. */
const written = (a: Alert, v: number | null) => (a.kind === "combination" ? "" : (a.measure === "change_4w" ? delta : num)(v, a.value.unit));
/** Why a row has no percentage. */
const noShare = (a: Alert) => (a.difference_pct !== null || a.kind === "combination" ? undefined : a.measure === "change_4w" ? "No percentage: a normal stock change can be close to zero." : a.measure === "outflow" ? "No percentage: much of this oil comes from other regions and is taken off, so a share of the rest would look too large." : "No percentage: the reading is one itself, so its gap is in points.");
