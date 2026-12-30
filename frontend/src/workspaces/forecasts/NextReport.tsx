import { useEffect, useMemo, useRef, useState } from "react";
import { inPlace, laterDate, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { addDays } from "@/app/periods";
import { usePrefs } from "@/app/prefs";
import { useApp } from "@/app/store";
import { useNow } from "@/app/useNow";
import { SNAPSHOT } from "@/api/snapshot";
import { atStart, Button, countdown, DataTable, day, delta, Delta, Empty, ErrorNote, inSentence, Legend, MethodNotes, moment, Panel, PanelGrid, Segmented, shortDay, Skeleton, SplitPane, TextButton, useSize, type Column, type DataClass } from "@/ui";
import { calendarTip, Cut, forFile, FRAME, Methods, RangeBar, RangeHead, Said, Steps, tableHeight, type Method } from "./bits";
import { useNearest, useNowcast, useSubject, type Nowcast, type NowcastRow, type Subject } from "./data";
import { percent, scaleOf, share, stepsBetween, type Scale } from "./facts";
import { PastEstimates } from "./PastEstimates";
import s from "./forecasts.module.css";

/** What the next weekly report will show, how sure that is, and why. For a past date, how the estimate turned out. */
export function NextReport() {
  const subject = useSubject(), { at, asOf } = subject, set = useApp((a) => a.set), query = useNowcast(at), { data, error } = query, stale = query.isPlaceholderData;
  const [measure, setMeasure] = useParam<"stocks" | "utilization">("measure", "stocks"), nearest = useNearest(data?.rows, subject, measure);
  if (error) return <ErrorNote error={error} onRetry={() => void query.refetch()} />;
  if (!data) return <Panel title="Next EIA report"><Skeleton rows={14} /></Panel>;
  if (!data.available || !nearest) {
    const later = laterDate(at, asOf, "W");
    return <Empty title="There is no estimate for this report" action={later && <Button small onClick={() => set(later.patch)}>{at ? "Show the next report" : later.label}</Button>}>{data.reason}</Empty>;
  }
  const pick = (row: NowcastRow) => { setMeasure(row.measure === "utilization" ? "utilization" : null); set({ product: row.product, region: row.region }); };
  return (
    <div className={s.page}>
      <Release data={data} stale={stale} subject={subject} nearest={nearest} />
      <SplitPane id="forecasts-next" direction="column" initial="content" most={isTall() ? 0.68 : 0.62} min={[150, 240]}>
        <Estimates data={data} stale={stale} selected={nearest} onPick={pick} />
        <PanelGrid columns="minmax(0, 1fr) minmax(0, 1.2fr)">
          <Why row={nearest} data={data} stale={stale} />
          <PastEstimates row={nearest} at={data.status === "known" ? data.week : null} />
        </PanelGrid>
      </SplitPane>
    </div>
  );
}

/** When the report comes out and what BARREL expects it to say. */
function Release({ data, stale, subject, nearest }: { data: Nowcast; stale: boolean; subject: Subject; nearest: NowcastRow }) {
  const now = useNow(), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined, set = useApp((a) => a.set), open = useApp((a) => a.open), vocab = useVocab();
  const left = Date.parse(data.release_at) - now, held = share(data.rows.map((r) => r.inside80)), product = vocab.product(subject.product), region = vocab.region(subject.region);
  const [lead, under] = data.status === "known" ? [`${held.yes} of ${held.of}`, "figures inside the 80% range"]
    : data.status === "past" ? [day(data.release_at), "is the day of this report"]
    : data.status === "out" || left <= 0 ? ["Out now", SNAPSHOT ? "EIA has published the report" : <TextButton onClick={() => open("data")}>Load the report</TextButton>]
    : [countdown(left), `until ${moment(data.release_at, zone)}${data.release_confirmed ? "" : ", expected"}`];
  return (
    <Said lead={lead} under={under} stale={stale} label="The report" action={data.status === "known" && <Button small onClick={() => set({ at: null })}>Show the next report</Button>}>
      <p>{data.summary}</p>
      <p className={s.quiet}>
        {data.status === "waiting" ? data.based_on : data.status === "out" ? data.status_text : `${data.status_text} ${data.basis}`}
        {product && region && (nearest.product !== product.id || nearest.region !== region.id) && ` BARREL has no estimate for ${inSentence(product.short)} ${inPlace(region)}, so the panels below show the nearest one: ${inSentence(nearest.short_name)}, ${vocab.region(nearest.region)?.short ?? nearest.region_name}.`}
      </p>
    </Said>
  );
}

/** A level as the change from the last report. */
const move = (r: NowcastRow, level: number | null | undefined) => (typeof level === "number" && typeof r.previous?.value === "number" ? level - r.previous.value : null);
const usualOf = (r: NowcastRow) => move(r, r.rules.find((x) => x.id === "average_change")?.value);
const rangeOf = (r: NowcastRow) => `${delta(move(r, r.low80), r.unit)} to ${delta(move(r, r.high80), r.unit)}`;
const LEVELS = ["low", "medium", "high"];
/** A window with room for every region and the charts below them. */
const isTall = () => window.innerHeight >= 1300;
/** The likelier direction, in the words of the trade: stocks build or draw, runs rise or fall. */
const likelier = ({ measure, chance_up: p }: NowcastRow) => { const [up, down] = measure === "stocks" ? ["build", "draw"] : ["rise", "fall"]; return p === null ? "" : `${percent(Math.max(p, 1 - p))} ${p >= 0.5 ? up : down}`; };
/** The season moves nearly every estimate most, so naming it in each row would say nothing. The remainder and the adjustment are no causes. */
const OWN = new Set(["usual", "other", "regions"]), beyondSeason = (r: NowcastRow) => (r.is_rule ? undefined : r.drivers.find((d) => !OWN.has(d.id)));
/** Every input counts by how far it is from normal, so a narrow column can leave that out. The panel below has the whole name. */
const inBrief = (name: string) => name.replace(/, against (normal|its last year)$/, "");
/** An estimate of a week that is over, or a forecast of one that is not. The server knows which. */
const classOf = (data: Nowcast) => data.rows.find((r) => r.estimate)?.data_class ?? "ESTIMATED";

function Estimates({ data, stale, selected, onPick }: { data: Nowcast; stale: boolean; selected: NowcastRow; onPick: (row: NowcastRow) => void }) {
  const [measure, size] = useSize<HTMLDivElement>(), hover = useApp((a) => a.hover), set = useApp((a) => a.set), { rows, last_week } = data;
  const heads = useMemo(() => rows.filter((r) => r.headline), [rows]), group = (r: NowcastRow) => `${r.product}/${r.measure}`;
  // The regions of the product on screen are open, and close again when the reader goes to another one, so that all five
  // main figures stay in view. Where there is room, every region is open.
  const [open, setOpen] = useState<ReadonlySet<string>>(() => new Set(isTall() ? heads.map((r) => r.key) : [])), opened = useRef<string>(undefined), chosen = heads.find((r) => group(r) === group(selected))?.key;
  useEffect(() => {
    if (!chosen || isTall()) return;
    const before = opened.current;
    opened.current = chosen;
    setOpen((old) => new Set([...[...old].filter((k) => k !== before || k === chosen), chosen]));
  }, [chosen]);
  const scale = useMemo(() => scaleOf(rows.flatMap((r) => [move(r, r.low80), move(r, r.high80), move(r, r.actual?.value)]), size.width > 1500 ? 12 : 8), [rows, size.width]);
  const columns = useMemo(() => columnsFor(data, scale, size.width), [data, scale, size.width]), file = useMemo(() => forFile(columnsFor(data, scale, 0), (r) => r.low80, (r) => r.high80, (r) => r.unit, `Report to ${shortDay(data.week)}`), [data, scale]);
  const known = data.status === "known";
  return (
    <Panel title={known ? "Estimates and what EIA published" : "Estimates for the next report"} unit="stocks in MMbbl, utilization in %" classes={["REPORTED", classOf(data)]} stale={stale} hug source="EIA, BARREL's model" date={`${known ? "backtest, " : ""}week ending ${day(data.week)}`}
      tools={<><Legend items={[{ id: "range", label: "80% range", colour: "--forecast", mark: "band" }, { id: "middle", label: "Estimate", colour: "--forecast" }, { id: "usual", label: "Usual change for the week", colour: "--ink-2" }, ...(known ? [{ id: "actual", label: "Reported", colour: "--current" as const, mark: "dot" as const }] : [])]} /><MethodNotes small parts={[{ title: "How it works", lines: [data.method, data.intervals] }, { title: "Limits", lines: data.limitations }, { title: "Models", lines: [Object.values(data.model_versions).join(", "), data.trained_through && `Learned from reports up to ${day(data.trained_through)}`] }]} /></>}
      footer={data.last_text && <>{data.last_text}{last_week && <> <TextButton onClick={() => set({ at: addDays(last_week, -7), freq: "W" })}>Open that report</TextButton></>}</>}>
      <div ref={measure} className={s.table}>
        <DataTable label={`Estimates for the week ending ${day(data.week)}`} columns={columns} fileColumns={file} rows={heads} rowKey={(r) => r.key} childrenOf={(r) => (r.headline ? rows.filter((x) => !x.headline && group(x) === group(r)) : undefined)}
          open={open} onOpenChange={setOpen} selected={selected.key} follow onSelect={onPick} onHover={(r) => hover(r?.region ?? null)} rowTip={(r) => r.verdict} />
      </div>
    </Panel>
  );
}

function columnsFor(data: Nowcast, scale: Scale, width: number): Column<NowcastRow>[] {
  const known = data.status === "known", unit = (r: NowcastRow) => r.unit, last = data.last_week ? shortDay(data.last_week) : "the last week", said = classOf(data);
  // For a past report one column stands under this heading, so it has to be short.
  const before = `${known ? "To" : "Report to"} ${last}`, next = `Report to ${shortDay(data.week)}`, roomy = !width || width >= 1160, caused = data.rows.some((r) => r.drivers.length > 0);
  // An estimate that was recorded before the report is a forecast. One that was worked out later is a test, and the heading says so.
  const kept = data.rows.some((r) => r.last?.recorded);
  return [
    { id: "name", header: "Figure", width: 216, value: (r) => (r.headline ? r.short_name : r.region_name), cell: (r) => <><span className={s.name}>{r.headline ? r.short_name : r.region_name}</span><span className={s.unit}>{r.headline ? r.unit : ""}</span></> },
    { id: "previous", header: "Reported", group: before, data_class: "REPORTED", about: "The figure that EIA published last", width: 72, unit, value: (r) => r.previous?.value, lineage: (r) => r.previous?.ref },
    ...(known ? [] : [{ id: "missed", header: kept ? "Our miss" : "Backtest miss", group: before, about: kept ? "The estimate that BARREL recorded before that report, minus the figure that EIA published" : "BARREL worked out an estimate for that report afterwards, with the data of that time. This is that estimate minus the figure that EIA published.", width: kept ? 66 : 84, unit, value: (r) => r.last?.error, text: (r) => delta(r.last?.error, r.unit), lineage: (r) => r.last?.ref, tip: (r) => r.last?.text } satisfies Column<NowcastRow>]),
    { id: "estimate", header: "Estimate", group: next, data_class: said, width: 72, unit, strong: true, value: (r) => r.estimate?.value, lineage: (r) => r.estimate?.ref },
    { id: "change", header: "Change", group: next, data_class: said, about: "The estimate minus the last report", width: 66, unit, change: true, value: (r) => r.change, tip: (r) => `${atStart(r.movement)}. The 80% range is ${rangeOf(r)}.` },
    ...(roomy ? [{ id: "usual", header: "Usual", group: next, data_class: "DERIVED", about: "The average change in the same week of the last five years. A year has 52 fixed weeks, counted from 1 January, so the dates can be up to a week apart. In late December that can change this figure a lot.", width: 60, unit, change: true, value: usualOf } satisfies Column<NowcastRow>] : []),
    { id: "range", header: "Change, 80% range", group: known ? next : "Change on the week, 80% range", data_class: said, head: <RangeHead scale={scale} name="Change on the week, in MMbbl or points" />, about: "One scale for every row: MMbbl for stocks, points for utilization", width: 196, grow: 3, value: rangeOf,
      cell: (r) => <RangeBar scale={scale} low={move(r, r.low80)} high={move(r, r.high80)} value={r.change} usual={usualOf(r)} actual={move(r, r.actual?.value)} />, tip: (r) => `80% range: ${rangeOf(r)} ${r.unit === "%" ? "points" : r.unit}` },
    ...(known ? [
      { id: "actual", header: "Reported", group: "What EIA published", data_class: "REPORTED", width: 72, unit, value: (r) => r.actual?.value, lineage: (r) => r.actual?.ref } satisfies Column<NowcastRow>,
      { id: "error", header: "Miss", group: "What EIA published", data_class: "DERIVED", about: "The estimate minus the published figure. A corner mark means that the figure was outside the 80% range.", width: 66, unit, value: (r) => r.error, text: (r) => delta(r.error, r.unit), tip: (r) => (r.inside80 ? "The published figure was inside the 80% range." : "The published figure was outside the 80% range."), flag: (r) => r.inside80 === false } satisfies Column<NowcastRow>,
    ] : []),
    { id: "miss", header: "Typical miss", group: "How sure", data_class: "DERIVED", about: "Average distance between the estimate and the published figure since 2022", width: 82, unit, value: (r) => r.average_miss },
    { id: "sure", header: "Confidence", group: "How sure", about: "How sure BARREL is of the direction", width: 128, align: "left", value: (r) => r.confidence && atStart(r.confidence.level), rank: (r) => r.confidence && LEVELS.indexOf(r.confidence.level) + (r.confidence.sure ?? 0), tip: (r) => r.confidence?.text, cell: (r) => r.confidence && <span className={s.sure}><b>{atStart(r.confidence.level)}</b><small>{likelier(r)}</small></span> },
    ...(roomy && caused ? [{ id: "cause", header: "Largest driver after the season", about: "The input that moves the estimate most, apart from the time of year. Each one counts by how far it is from normal. The panel below lists them all.", width: 214, grow: 2, align: "left" as const, value: (r) => beyondSeason(r)?.name, tip: (r) => (r.is_rule ? r.verdict : beyondSeason(r)?.name),
      cell: (r) => { const d = beyondSeason(r); return d ? <span className={s.cause}><Delta value={d.effect} unit={r.unit} /><Cut>{inBrief(d.name)}</Cut></span> : r.is_rule ? <span className={s.faint}>None: a simple rule is in use</span> : null; } } satisfies Column<NowcastRow>] : []),
  ];
}

/** What moves the selected estimate away from the last report, and what other methods would say. Where there is room, both stand below each other. */
function Why({ row, data, stale }: { row: NowcastRow; data: Nowcast; stale: boolean }) {
  // A simple rule has nothing behind it but the rule, so the methods say more.
  const [wanted, setView] = useParam<"drivers" | "methods">("why", "drivers"), caused = row.drivers.length > 0 && !row.is_rule, [box, room] = useSize<HTMLDivElement>(), known = data.status === "known", place = useVocab().region(row.region)?.short ?? row.region_name, last = row.previous?.value ?? null;
  const steps = useMemo(() => stepsBetween({ name: `Reported for ${data.last_week ? shortDay(data.last_week) : "the last week"}`, value: last ?? 0 }, row.drivers, { name: `Estimate for ${shortDay(data.week)}`, value: row.estimate?.value ?? last ?? 0 }), [row, data, last]);
  const methods = useMemo((): Method[] => [
    { id: "used", name: "BARREL's estimate", value: row.estimate?.value ?? null, miss: row.average_miss, how: row.is_rule ? `The models did not beat this simple rule, so BARREL uses it: ${row.method}.` : `${row.method}, adjusted so that the regions add up to the US.`, used: true },
    ...row.models.map((m): Method => ({ id: m.id, name: m.name, value: m.value, miss: null, how: "One of the models behind the estimate." })),
    ...row.rules.map((r): Method => ({ id: r.id, name: r.name, value: r.value, miss: r.average_miss, how: r.how })),
  ], [row]);
  const isRoomy = caused && room.height >= tableHeight(steps.length) + tableHeight(methods.length) + 2 * FRAME, view = !caused ? "methods" : isRoomy ? "drivers" : wanted, says = known ? "What each method said" : "What each method says";
  const classes: DataClass[] = known ? ["REPORTED", row.data_class] : [row.data_class], about = { unit: row.unit, classes, note: `${row.short_name}, ${place}`, stale }, table = <Methods label="What each method says" methods={methods} unit={row.unit} last={last} actual={known ? row.actual?.value : undefined} />;
  return (
    <div ref={box} className={s.made}>
      <Panel {...about} title={view === "drivers" ? "What moves the estimate" : says} hug={isRoomy}
        tools={caused && !isRoomy && <Segmented small label="What to show" value={view} onChange={setView} options={[{ value: "drivers", label: "Drivers" }, { value: "methods", label: "Methods", tip: "The models behind the estimate, and three simple rules" }]} />}
        footer={view === "drivers" ? "Links in past data, not causes." : `${row.verdict}${known ? " BARREL works out drivers for the next report only." : ""}`}>
        <div className={s.fill}>{view === "drivers" ? <Steps label="What moves the estimate" steps={steps} unit={row.unit} tips={{ usual: calendarTip(usualOf(row), row.unit) }} /> : table}</div>
      </Panel>
      {isRoomy && <Panel {...about} title={says} footer="Misses are averages since 2022.">{table}</Panel>}
    </div>
  );
}
