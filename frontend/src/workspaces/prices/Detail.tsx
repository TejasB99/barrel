import { Fragment, useMemo } from "react";
import { useApi } from "@/api/hooks";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Histogram, LineChart, SeasonalChart } from "@/charts";
import { atStart, Button, day, Delta, delta, Empty, ErrorNote, Legend, Num, num, Panel, PanelGrid, Segmented, Skeleton, type Choice, type LegendItem } from "@/ui";
import type { PriceUnit } from "./deal";
import { legsOf, rank, spreadSum, unitQuery, usePriceDay, type Detail as Answer, type UnitChoice } from "./data";
import s from "./prices.module.css";

type View = "season" | "moves" | "correlation" | "levels";
/** How much of the past the first chart draws. */
type Span = "1" | "5" | "all";

interface DetailProps {
  id: string; choice: UnitChoice;
  /** False while the tables of an old day are on their way. They say whether this price had started by then. */
  ask: boolean;
  /** It had not. */
  gone: boolean;
  /** What to offer in its place. */
  other: { name: string; open: () => void } | undefined;
}

/** One price or spread: where it stands, how it got there, and what is usual for it. */
export function Detail({ id, choice, ask, gone, other }: DetailProps) {
  const at = usePriceDay(), asOf = useApp((a) => a.asOf), set = useApp((a) => a.set), query = useApi("/api/prices/detail", { id, unit: unitQuery(choice), at }, { enabled: ask }), { data, error } = query, stale = query.isPlaceholderData;
  const [span, setSpan] = useParam<Span>("range", "5"), all = useWhole({ ids: [id], unit: unitQuery(choice), end: at ?? undefined }, ask && span === "all", data);
  // The last price needs no date in the address: it is what the screen shows anyway.
  const pick = (date: string) => set({ at: data && at === null && date >= data.row.date ? null : date });
  const chart = useMemo(() => data && historyOf(data, all.line), [data, all.line]);

  const when = at ?? asOf;
  if (gone || error?.status === 404) return (
    <Panel title="Price history">
      <Empty title="There is no price to show" action={<>{other && <Button small onClick={other.open}>Show {other.name}</Button>}{at && <Button small onClick={() => set({ at: null })}>Show the latest prices</Button>}</>}>{error?.message ?? (when ? `The price that you chose had not started by ${day(when)}.` : "The price that you chose is no longer on the board.")}</Empty>
    </Panel>
  );
  if (error) return <Panel title="Price history"><ErrorNote error={error} onRetry={() => void query.refetch()} /></Panel>;
  if (!data) return <Panel title="Price history"><Skeleton rows={12} /></Panel>;
  const { row } = data, spans = spansOf(data), shown = spans.some((x) => x.value === span) ? span : "5", drawn = shown === "1" ? "one year" : shown === "all" ? `since ${day(row.since)}` : "five years";
  return (
    <PanelGrid rows="minmax(0, 1.25fr) minmax(0, 1fr)">
      <Panel title={row.name} unit={row.unit} classes={row.kind === "import" ? "YOURS" : row.data_class} stale={stale || (shown === "all" && all.waiting)} source={row.source} date={day(row.date)}>
        <Facts data={data} />
        <div className={s.span}>
          <Legend items={chart!.legend} />
          {spans.length > 1 && <Segmented small label="Years to draw" value={shown} onChange={setSpan} options={spans} />}
        </div>
        {shown === "all" && all.error && <ErrorNote inline title="The years before these could not be loaded" error={all.error} onRetry={all.retry} />}
        <LineChart label={`${row.name}, daily, ${drawn}`} lines={shown === "all" ? chart!.whole : chart!.lines} bands={chart!.bands} from={shown === "1" ? yearBefore(row.date) : undefined} legend={false} onPickDate={pick} />
      </Panel>
      <Usual data={data} stale={stale} onPick={pick} />
    </PanelGrid>
  );
}

const yearBefore = (iso: string) => `${Number(iso.slice(0, 4)) - 1}${iso.slice(4)}`;

/** The choices that would each draw something else. A new series has only one. */
function spansOf({ row, history }: Answer): Choice<Span>[] {
  const first = history.dates[0] ?? row.date;
  return [...(first < yearBefore(row.date) ? [{ value: "1" as const, label: "1 year" }] : []), { value: "5", label: "5 years" }, ...(row.since < first ? [{ value: "all" as const, label: "All", tip: `Since ${day(row.since)}` }] : [])];
}

/** Every day since the price began. It is asked for only when the reader wants it, and used only if it belongs to the price on screen. */
function useWhole(question: { ids: string[]; unit: PriceUnit | undefined; end: string | undefined }, wanted: boolean, d: Answer | undefined) {
  const { data, error, refetch } = useApi("/api/prices/history", { ...question, start: "1980-01-01" }, { enabled: wanted }), line = data?.lines[0];
  const fits = !!d && line?.id === d.row.id && line.unit === d.row.unit && line.dates.at(-1) === d.row.date;
  return { line: fits ? line : undefined, waiting: !fits && !error, error: fits ? null : error, retry: () => void refetch() };
}

const historyOf = (d: Answer, all: Answer["history"] | undefined) => {
  const { dates } = d.history, q = d.distribution, look = { name: d.row.name, colour: "--current" as const, data_class: d.row.data_class, width: 1.5 }, lines = [{ ...d.history, ...look }];
  return {
    lines, whole: all ? [{ ...all, ...look }] : lines,
    // The band covers the years that it describes, also when the line goes back further.
    bands: q ? [{ id: "usual", name: "90% of days in five years", dates, low: dates.map(() => q.p5), high: dates.map(() => q.p95) }] : [],
    legend: q ? [{ id: "price", label: d.row.short, colour: "--current", mark: "line" }, { id: "usual", label: "90% of days in five years", colour: "--ink-2", mark: "band" }] satisfies LegendItem[] : [],
  };
};

function Facts({ data }: { data: Answer }) {
  const { row } = data, { unit } = row, legs = legsOf(data), season = row.season;
  // A short series has no rank yet. Leave out what is not known, and say it once if nothing is.
  const ranks = ([[row.percentile_1y, "in one year"], [row.percentile_5y, "in five"], [row.percentile_all, `since ${row.since.slice(0, 4)}`]] as const).filter(([p]) => p !== null);
  return (
    <div className={s.facts}>
      <div className={s.now}>
        <Num value={row.value} unit={unit} showUnit lead lineage={row.ref ?? (legs.length ? spreadSum(data) : undefined)} />
        <dl><dt>Day</dt><dd><Delta value={row.change} unit={unit} /></dd><dt>Week</dt><dd><Delta value={row.change_week} unit={unit} /></dd><dt>Year</dt><dd><Delta value={row.yoy} unit={unit} missing="There was no price on this day a year ago." /></dd></dl>
      </div>
      {legs.length > 0 && (
        <p className={s.legs}>{legs.map((l) => <span key={l.id}>{l.sign === "+" ? "+ " : "\u2212 "}{l.part && `${l.part} × `}{l.name} <Num value={l.value} unit={unit} lineage={l.ref} tip={l.flagged ? "This price needs a second look. Open its own row to see why." : undefined} />{l.flagged && <sup aria-hidden="true">!</sup>}</span>)}</p>
      )}
      <dl className={s.standing}>
        <dt>Percentile</dt><dd>{ranks.length ? ranks.map(([p, when], i) => <Fragment key={when}>{i > 0 && ", "}{when === "in five" ? <b>{rank(p)} {when}</b> : <>{rank(p)} {when}</>}</Fragment>) : "too few days to rank this price"}</dd>
        {row.average_5y === null ? <><dt>Range</dt><dd>low {num(row.low_5y, unit)}, high {num(row.high_5y, unit)}, since {day(row.since)}</dd></>
          : <><dt>Five years</dt><dd>low {num(row.low_5y, unit)}, average {num(row.average_5y, unit)}, high {num(row.high_5y, unit)}</dd></>}
        {season && typeof season.deviation === "number" && <><dt>Season</dt><dd>{delta(season.deviation, unit)} against the average for this week over {season.years} years</dd></>}
        {row.volatility !== null && <><dt>Moves</dt><dd>volatility {num(row.volatility, "%")}% a year, over 60 trading days</dd></>}
        {row.swing !== null && <><dt>Moves</dt><dd>{num(row.swing, unit)} on a typical day{row.correlation !== null && <>; the two sides have a correlation of {num(row.correlation)}</>}</dd></>}
      </dl>
      {row.flags.map((f) => <p key={f.kind} className={s.flag}>{f.text}</p>)}
      {row.note && <p className={s.note}>{row.note}</p>}
    </div>
  );
}

/** What is usual: through the year, by the size of moves, between the two sides, and by level. A season needs an earlier year to compare with. */
function Usual({ data, stale, onPick }: { data: Answer; stale: boolean; onPick: (date: string) => void }) {
  const [wanted, setView] = useParam<View>("view", "season"), { row, movement, correlation, season, distribution } = data;
  const options: Choice<View>[] = [
    ...(season?.history_years.length ? [{ value: "season" as const, label: "Season" }] : []), { value: "moves", label: row.kind === "spread" ? "Daily moves" : "Volatility" },
    ...(correlation ? [{ value: "correlation" as const, label: "Correlation" }] : []), ...(distribution ? [{ value: "levels" as const, label: "Levels" }] : []),
  ];
  const view = options.some((o) => o.value === wanted) ? wanted : options[0]!.value;
  const seasonal = useMemo(() => season && { ...season, freq: "W", unit: row.unit }, [season, row.unit]);
  const moves = useMemo(() => [{ ...movement, colour: "--current" as const, width: 1.5 }], [movement]), together = useMemo(() => (correlation ? [{ ...correlation, colour: "--current" as const, width: 1.5 }] : []), [correlation]);
  const levels = useMemo(() => data.history.values.filter((v): v is number => v !== null), [data.history.values]);
  // Short titles, so that the switch stays where it is. "Method and limits" says how each one is worked out.
  const about = {
    season: { title: "Time of year", unit: row.unit, over: "weekly averages" }, moves: { title: row.kind === "spread" ? "Daily moves" : "Volatility", unit: movement.unit, over: "over 60 trading days" },
    correlation: { title: "Correlation", unit: "", over: "over 60 trading days" }, levels: { title: "Days at each level", unit: row.unit, over: "over five years" },
  }[view], few = "This needs about 60 trading days of prices.";
  return (
    <Panel title={about.title} unit={about.unit} classes="DERIVED" stale={stale} source={row.source} date={day(row.date)} footer={`${atStart(row.source)}, ${about.over}`} file={`${row.short}, ${about.title.toLowerCase()}`}
      tools={options.length > 1 && <Segmented small label="What to compare with" value={view} onChange={setView} options={options} />}>
      {view === "season" && seasonal ? <SeasonalChart label={`${row.name}, weekly average through the year`} data={seasonal} onPickDate={onPick} />
        : view === "correlation" ? <LineChart label={`${row.name}: correlation of the two sides`} lines={together} onPickDate={onPick} empty={few} />
        : view === "levels" ? <Histogram label={`${row.name}, five years of daily values`} values={levels} unit={row.unit} of="days" marks={[{ label: `Now ${num(row.value, row.unit)}`, value: row.value ?? 0, colour: "--current" }, { label: `Median ${num(distribution!.p50, row.unit)}`, value: distribution!.p50 }]} />
        : <LineChart label={`${row.name}: ${movement.name.toLowerCase()}`} lines={moves} onPickDate={onPick} zero empty={few} />}
    </Panel>
  );
}
