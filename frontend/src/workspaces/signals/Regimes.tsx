import { useCallback, useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { BarChart, StripChart, type LineSeries, type Strip, type TipRow } from "@/charts";
import { atStart, cx, DataTable, day, inSentence, num, Panel, PanelGrid, Segmented, useSize, withUnit, type Column, type LegendItem, type Token } from "@/ui";
import { Early, Gap, Notes, useNotes, Waiting } from "./bits";
import { useCoverage, useStale, useSubject } from "./data";
import { chance, isNarrow, LEVEL, spansOf, type Length } from "./facts";
import s from "./signals.module.css";

type Answer = Schema<"RegimeResponse">;
type State = Answer["states"][number];
const SENTENCES = /(?<=\.) /;
/** The sentences of the headline that say how little the name of a regime may mean now. */
const WARNS = /does not fit|do not rely/;
const LENGTHS: Length[] = [["3y", "3 years", 1100], ["5y", "5 years", 1830]];

/** Below normal is red and above normal is teal, as everywhere. The steps come from the name the server gives a state. */
const COLOURS: Record<number, Token> = { [-2]: "--dev-1", [-1]: "--dev-3", 0: "--dev-4", 1: "--dev-5", 2: "--dev-7" };
const KEY: LegendItem[] = [[-2, "Very low"], [-1, "Low, falling or weak"], [0, "Normal"], [1, "High, rising or strong"], [2, "Very high"]].map(([step, label]) => ({ id: String(step), label: String(label), colour: COLOURS[step as number]!, mark: "square" }));
const WORDS = { stocks: { [-2]: "very low", [-1]: "low", 0: "normal", 1: "high", 2: "very high" }, trend: { [-1]: "falling", 0: "steady", 1: "rising" }, outflow: { [-1]: "weak", 0: "normal", 1: "strong" } } as Record<string, Record<number, string>>;

/** What state the market is in, how that compares with its other states, and how far the states can be trusted. */
export function Regimes() {
  const subject = useSubject(), { product, region, at, key, latest, pickWeek } = subject;
  const { query: known, ready, gap, early, view } = useCoverage("regimes", subject), query = useApi("/api/signals/regimes", { product, region, at }, { enabled: ready }), stale = useStale(query, key) || !view;
  const [measure, size] = useSize<HTMLDivElement>(), stacked = isNarrow(size.width), [span, setSpan] = useParam("past", "all"), d = query.data, { value, from, options } = spansOf(d?.dates, LENGTHS, span);
  const lines = useMemo((): LineSeries | null => d ? { id: "stocks", name: "Stocks against normal", unit: "%", dates: d.dates, values: d.stocks_pct_by_week } : null, [d]), strips = useMemo(() => (d ? stripsOf(d) : []), [d]);
  const details = useCallback((date: string): TipRow[] => { const i = d?.dates.indexOf(date) ?? -1; return d && i >= 0 ? [{ name: "Probability, as it stood then", text: chance(d.probability_by_week[i] ?? null) }] : []; }, [d]);
  useNotes(useMemo(() => d && [{ title: "How the regimes are found", lines: [d.method] }, { title: "How far they can be trusted", lines: [d.stability.sentence] }, { title: "Limits", lines: d.limitations }], [d]));

  if (gap) return <Gap view={gap} />;
  if (early) return <Early view={early} />;
  if (known.error || query.error) return <Waiting rows={16} request={known.error ? known : query} />;
  if (!d || !lines) return <Panel title="Regimes"><Waiting rows={16} request={query} /></Panel>;
  // The headline already carries the first sentence of the caution, so only the rest is added. What the regime usually means helps only while its name can be trusted.
  const name = inSentence(d.title), [regime, ...more] = d.headline.split(SENTENCES), caution = d.caution?.split(SENTENCES).filter((x) => !d.headline.includes(x)).join(" ");
  const fits = !d.caution && !d.leaning_to && d.stability.verdict !== "unstable", now = fits && d.states.find((x) => x.id === d.state);
  // In a low window the line would have no height left, so the tab scrolls instead.
  return (
    <div ref={measure} className={s.room}><PanelGrid rows="minmax(372px, 1fr) max-content" className={s.scroll}>
      <Panel className={s.high} title={`Stocks against normal and regime: ${name}`} unit="% above or below normal" classes={["DERIVED", "ESTIMATED"]} stale={stale} source="EIA" date={`Week ending ${day(d.at)}`} footer={<Notes><span>{d.limitations[0]}</span><span>{d.limitations[1]}</span></Notes>}
        tools={options.length > 1 && <Segmented small label="Time span" value={value} onChange={setSpan} options={options} />}>
        <p className={s.answer}><b>{regime}</b> {more.map((x) => <span key={x} className={WARNS.test(x) ? s.said : undefined}>{x} </span>)}{caution} {now && `On average in this regime, ${inSentence(now.reading)}`}</p>
        <StripChart label={`Stocks against normal and regime, ${name}`} line={lines} strips={strips} from={from} at={d.at === latest ? null : d.at} onPickDate={pickWeek} details={details} legend={KEY} />
      </Panel>
      <PanelGrid columns={stacked ? "minmax(0, 1fr)" : "minmax(0, 1.75fr) minmax(0, 1fr)"} rows={stacked ? "max-content 260px" : undefined}>
        <PanelGrid rows="max-content auto">
          <States answer={d} stale={stale} />
          <Elsewhere product={product} region={region} at={at} ready={ready} />
        </PanelGrid>
        <Stability answer={d} stale={stale} />
      </PanelGrid>
    </PanelGrid></div>
  );
}

/** One strip with the names, then one for each thing a name is made of, so equal colours mean equal conditions whatever the state is called. */
function stripsOf(d: Answer): Strip[] {
  const strip = (id: "stocks" | "trend" | "outflow", name: string): Strip => ({ id, name, spans: d.spells.map((x) => ({ start: x.start, end: x.end, state: WORDS[id]![x.steps[id]] ?? "", colour: COLOURS[x.steps[id]] ?? "--dev-4" })) });
  return [
    { id: "regime", name: "Regime", spans: d.spells.map((x) => ({ start: x.start, end: x.end, state: x.name, text: [x.name, x.name.split(",")[0]!], colour: "--bg-3" })) },
    strip("stocks", "Stocks"), strip("trend", "Trend"), strip("outflow", "Outflow"),
  ];
}

interface Row { id: string; name: string; reading: string; now: number | null; stocks: number | null; trend: number | null; outflow: number | null; supply: number | null; share: number | null; length: number | null; next: string }

const blank = (v: number | null, text: string) => (v === null ? "" : text), AVERAGES = "Against normal, on average", RECORD = "In the record";
/** How much a table shows: every column, all but what tends to follow a state, or beside an open side panel only what the state is like. The CSV file always has every column. */
type Room = "wide" | "usual" | "slim";
const stateColumns = (room: Room): Column<Row>[] => [
  { id: "name", header: "Regime", width: { wide: 344, usual: 222, slim: 204 }[room], grow: room === "wide" ? 0 : 1, value: (r) => r.name },
  { id: "now", header: "Now", unit: "%", hideUnit: true, about: "Probability that the market is in this state in the week on screen", width: 52, value: (r) => r.now, text: (r) => blank(r.now, chance(r.now)) },
  { id: "stocks", header: "Stocks", unit: "%", group: AVERAGES, width: 72, change: true, value: (r) => r.stocks },
  { id: "trend", header: "Trend", group: AVERAGES, about: "The 13-week trend in stocks against normal, in units of the usual spread", width: 56, digits: 1, change: true, value: (r) => r.trend },
  { id: "outflow", header: "Outflow", unit: "%", group: AVERAGES, width: 78, change: true, value: (r) => r.outflow },
  { id: "supply", header: "Supply", unit: "%", group: AVERAGES, width: 72, change: true, value: (r) => r.supply },
  ...(room === "slim" ? [] : [{ id: "share", header: "Share of weeks", unit: "%", hideUnit: true, group: RECORD, width: 92, value: (r) => r.share, text: (r) => blank(r.share, withUnit(r.share, "%", 0)) },
  { id: "length", header: "Usual length", unit: "weeks", hideUnit: true, group: RECORD, about: "Average number of weeks before the market leaves this state", width: 88, value: (r) => r.length, text: (r) => blank(r.length, `${num(r.length, "", 0)} wk`) }] as Column<Row>[]),
  ...(room === "wide" ? [{ id: "next", header: "Most often followed by", group: RECORD, width: 236, grow: 1, align: "left", value: (r) => r.next }] as Column<Row>[] : []),
];
const EVERY = stateColumns("wide");

/** Each state by its averages, under the week on screen, so the two can be compared. */
function States({ answer: d, stale }: { answer: Answer; stale: boolean }) {
  const rows = useMemo((): Row[] => {
    // Where there are only two regimes, the other one always follows. That says nothing, so it is left out.
    const next = (x: State) => { if (d.states.length < 3) return ""; const n = [...x.next].sort((a, b) => (b.probability ?? 0) - (a.probability ?? 0))[0], to = n && d.states.find((y) => y.id === n.id); return to ? `${to.name}, ${chance(n.probability)}` : ""; };
    return [
      { id: "week", name: `Week ending ${day(d.at)}`, reading: "", now: null, stocks: d.today.stocks_pct ?? null, trend: d.today.trend ?? null, outflow: d.today.outflow_pct ?? null, supply: d.today.supply_pct ?? null, share: null, length: null, next: "" },
      ...d.states.map((x) => ({ id: String(x.id), name: x.name, reading: x.reading, now: x.probability, stocks: x.stocks_pct, trend: x.averages.trend ?? null, outflow: x.outflow_pct, supply: x.supply_pct, share: x.share_of_weeks, length: x.typical_weeks, next: next(x) })),
    ];
  }, [d]);
  const [measure, size] = useSize<HTMLDivElement>(), room: Room = size.width >= 960 && d.states.length > 2 ? "wide" : !size.width || size.width >= 732 ? "usual" : "slim", columns = useMemo(() => stateColumns(room), [room]);
  return (
    <Panel title="What each regime looks like" file={`Regimes, ${inSentence(d.title)}`} classes="ESTIMATED" stale={stale} hug source="EIA" date={`Week ending ${day(d.at)}`} hideFooter>
      <div ref={measure} className={s.fits}><DataTable label={`Regimes, ${inSentence(d.title)}`} columns={columns} fileColumns={EVERY} rows={rows} rowKey={(r) => r.id} weight={(r) => (r.id === "week" || r.id === String(d.state) ? undefined : "quiet")} rowTip={(r) => [r.reading, r.next && `Most often followed by: ${inSentence(r.next)}`].filter(Boolean).join("\n") || undefined} /></div>
    </Panel>
  );
}

type Cell = Schema<"RegimeCell">;
/** The same product in the other regions. */
function Elsewhere({ product, region, at, ready }: { product: string; region: string; at: string | null; ready: boolean }) {
  const query = useApi("/api/signals/regimes/board", { product, at }, { enabled: ready }), stale = useStale(query, [product, at, useApp((a) => a.asOf)].join("|")), vocab = useVocab(), { hover, set } = useApp.getState();
  const [measure, size] = useSize<HTMLDivElement>(), slim = size.width > 0 && size.width < 796, leaning = !slim && !!query.data?.cells.some((c) => c.leaning_to);
  const columns = useMemo((): Column<Cell>[] => [
    { id: "region", header: "Region", width: 104, value: (c) => vocab.region(c.region)?.short ?? c.region },
    { id: "name", header: "Regime", width: leaning || slim ? 204 : 236, align: "left", value: (c) => c.name, tip: (c) => [c.caution, slim && c.leaning_to && `The latest week looks like: ${inSentence(c.leaning_to)}. BARREL reports a switch after two weeks in a row.`].filter(Boolean).join("\n") || undefined, flag: (c) => !!c.caution || (slim && !!c.leaning_to) },
    { id: "weeks", header: "Weeks", about: "Weeks in this regime so far", width: 52, digits: 0, value: (c) => c.weeks_in_state },
    { id: "now", header: "Probability", width: 74, value: (c) => c.probability, text: (c) => chance(c.probability) },
    { id: "stocks", header: "Stocks", unit: "%", about: "Stocks against normal this week", width: 66, change: true, value: (c) => c.stocks_pct },
    ...(leaning ? [{ id: "leaning", header: "Latest week looks like", about: "BARREL reports a switch after two weeks in a row", width: 194, align: "left" as const, value: (c: Cell) => c.leaning_to ?? "" }] : []),
    { id: "stability", header: "Stability", about: "How often earlier weeks kept their regime when the model was refitted, and whether another set of regimes fits them as well", width: 82, grow: 1, align: "left", value: (c) => atStart(c.stability), rank: (c) => LEVEL[c.stability] },
  ], [vocab, leaning, slim]);
  const shown = vocab.product(query.data?.product ?? product), week = query.data?.cells[0]?.at;
  return (
    <Panel className={s.long} title={`${shown?.short ?? "The same product"} in every region`} classes="ESTIMATED" stale={stale} source="EIA" date={week && `Week ending ${day(week)}`} hideFooter>
      {query.error || !query.data ? <Waiting rows={6} request={query} />
        : <div ref={measure} className={s.fits}><DataTable label={`Regimes of ${inSentence(shown?.name ?? product)} by region`} columns={columns} rows={query.data.cells} rowKey={(c) => c.region} sortable selected={region} onSelect={(c) => set({ region: c.region })} onHover={(c) => hover(c?.region ?? null)} /></div>}
    </Panel>
  );
}

/** How often a week kept its state when the model was refitted on more data. */
function Stability({ answer: { stability: x, model, title, limitations }, stale }: { answer: Answer; stale: boolean }) {
  const refits = x.refit_dates.slice(x.refit_dates.length - x.same_state_by_refit.length);
  const series = useMemo(() => [{ id: "same", name: "Weeks that kept their regime", colour: "--mag-3" as Token, values: x.same_state_by_refit }], [x]);
  return (
    <Panel title="How stable regimes are" file={`Stability of regimes, ${inSentence(title)}`} unit="% of weeks" classes="DERIVED" stale={stale} source="EIA" date={`Refitted to ${day(model.cutoff)}`} footer={<Notes><span>{limitations[2]}</span></Notes>}>
      <p className={cx(s.answer, s.plain)}>{x.sentence}</p>
      <BarChart label={`Share of earlier weeks that kept their regime at each refit, ${inSentence(title)}`} unit="%" categories={refits.map((date) => String(Number(date.slice(0, 4)) + 1))} series={series} scale={[0, 100]} empty={`The model has been fitted ${num(model.refits, "", 0)} times so far, so there is nothing to compare.`} />
    </Panel>
  );
}
