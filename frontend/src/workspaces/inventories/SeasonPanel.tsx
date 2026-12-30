import { useMemo } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import type { ForecastState } from "@/app/forecast";
import { useParam } from "@/app/params";
import { shownPeriod, stepPeriod } from "@/app/periods";
import { LineChart, SeasonalChart, type Band, type ChartEvent, type LineSeries, type Moves } from "@/charts";
import { Button, Empty, ErrorNote, Panel, period, Segmented, Skeleton, type Choice } from "@/ui";
import { daysKey, REPORT, reserveNote, sourced, stockKey, weekOf, type Choose, type Measure, type Names, type Query, type Reading, type Shade, type View } from "./data";
import { aheadOf, aheadOfAverage, noun, ofAverage, spell } from "./facts";

interface Props { query: Query; names: Names; latest: string; reading: UseQueryResult<Reading, ApiError>; forecast: ForecastState | null; /** The year chosen in the table beside this chart. */ picked: string; onDate: Choose }

const MEASURES: Choice<Measure>[] = [{ value: "stocks", label: "Stocks" }, { value: "average", label: "Against average", tip: "Percent above or below the average for the time of year" }, { value: "days", label: "Days of supply", tip: "How long stocks would last at the recent rate of use" }];
const VIEWS: Choice<View>[] = [{ value: "season", label: "Season" }, { value: "10", label: "10 years" }, { value: "20", label: "20 years" }, { value: "all", label: "All" }];

/** The lead chart: this year against its past, and under it the builds and draws of the same weeks. */
export function SeasonPanel({ query, names, latest, reading, forecast, picked, onDate }: Props) {
  const [measure, setMeasure] = useParam<Measure>("measure", "stocks"), [view, setView] = useParam<View>("view", "season"), [shade] = useParam<Shade>("shade", "range");
  const { product, region, at, years, exclude_pandemic } = query, known = reading.isPlaceholderData ? undefined : reading.data;
  // The server knows whether there is a figure for demand, by week, by month or not at all. EIA has weekly demand for the country only, so elsewhere a weekly screen gets the days of supply by month, up to the month that the reading names.
  const days = known?.days_of_supply_freq, lacking = measure === "days" && !!known && !days, monthly = measure === "days" && days === "M" && query.freq === "W", freq = monthly ? "M" : query.freq, shown = monthly ? known!.days_of_supply!.period! : shownPeriod(at, latest, freq);
  const ready = measure !== "days" || (!!known && !lacking), about = { product, region, freq }, key = measure === "days" ? daysKey(about) : stockKey(about), season = view === "season";
  const start = view === "all" || season ? "1900-01-01" : stepPeriod(latest, freq, -Number(view) * (freq === "M" ? 12 : 52));
  // In forecast mode the date on screen can lie in the next year. Then the chart is of that year, with this one as the year before.
  const month = forecast?.month?.month, when = month && month.slice(0, 4) !== shown.slice(0, 4) ? `${month.slice(0, 4)}-12-31` : monthly ? shown : at;

  const year = useApi("/api/seasonal", { key, at: when, years, exclude_pandemic }, { enabled: season && ready });
  const changes = useApi("/api/inventory/changes", { product, region, freq, at: when, years, exclude_pandemic, periods: 13 }, { enabled: season && ready });
  const past = useApi("/api/seasonal/history", { key, years, start, exclude_pandemic }, { enabled: !season && ready });
  const main = measure === "days" && reading.error ? reading : season ? year : past;
  const stale = !lacking && !main.error && (main.isPlaceholderData || (season && changes.isPlaceholderData) || (measure === "days" && reading.isPlaceholderData));
  // Lines and bars change together, so bars of one region never stand under the lines of another. Without days of supply nothing is kept, so stocks never stand under that name.
  const held = useLabel({ isPlaceholderData: stale }, { year: lacking ? undefined : year.data, changes: changes.error ? undefined : changes.data, past: lacking ? undefined : past.data, names, measure, freq, monthly, shown, years });
  const percent = held.measure === "average", unit = percent ? "%" : held.measure === "days" ? "days" : "MMbbl";

  const drawn = useMemo(() => held.year && (percent ? ofAverage(held.year) : held.year), [held.year, percent]);
  const moves = useMemo((): Moves | undefined => held.changes && {
    name: `Build or draw each ${noun(held.changes.freq)}`, unit: held.changes.unit, values: held.changes.season.change, usual: held.changes.season.normal,
    average: { name: `${held.changes.average_periods}-${noun(held.changes.freq)} average`, values: held.changes.season.average },
  }, [held.changes]);
  // The forecast is about the market that the top bar names. While the chart still shows the one before, it stays away.
  const next = useMemo(() => { const a = held.year ? aheadOf(forecast, held.year) : null; return a && percent ? aheadOfAverage(a, held.year!.avg) : a; }, [forecast, held.year, percent]);
  const extra = useMemo(() => { const values = drawn && Number(picked) !== drawn.year ? drawn.years[picked] : undefined; return values ? { name: picked, values } : null; }, [drawn, picked]);
  const history = useMemo(() => {
    const d = held.past;
    if (!d) return null;
    const line = (id: string, name: string, values: (number | null)[], more: Partial<LineSeries> = {}): LineSeries => ({ id, name, unit, dates: d.dates, values, ...more });
    const average = `${held.years}-yr average`, lines = percent ? [line("value", "Against average", d.deviation_pct)] : [line("value", held.measure === "days" ? "Days of supply" : "Stocks", d.value, { colour: "--current", width: 1.75 }), line("avg", average, d.avg, { colour: "--ink-3", width: 1.25, dash: true })];
    const bands: Band[] = percent ? [] : [{ id: "range", name: `${held.years}-yr range`, dates: d.dates, low: d.min, high: d.max }];
    return { lines, bands };
  }, [held.past, held.measure, held.years, percent, unit]);
  // A long view shows the step that a restatement leaves in the line, so it is named where it stands.
  const steps = measure === "days" || reading.isPlaceholderData ? undefined : reading.data?.restated, first = held.past?.dates[0];
  const events = useMemo((): ChartEvent[] => [...(exclude_pandemic ? [{ date: "2020-03-13", end: "2021-06-30", label: "Left out of normal" }] : []), ...(first && steps ? steps.filter((x) => x.date > first).map((x) => ({ date: x.date, label: "Restated by EIA" })) : [])], [exclude_pandemic, steps, first]);

  const predicted = !!next && season, guessed = predicted && next.estimates?.some(Boolean);
  const title = held.measure === "days" ? "Days of supply" : `${held.names.stocks}${percent ? ` against the ${spell(held.years)}-year average` : ""}`, label = `${title}, ${held.names.region}`;
  const pick = (date: string) => { const week = weekOf(date); onDate(!held.monthly ? date : week < latest ? week : latest); };
  const waiting = season ? !drawn || (!changes.data && !changes.error) : !history;
  return (
    <Panel title={title} unit={unit} classes={[held.measure === "stocks" || (held.measure === "days" && held.year?.stats.data_class === "REPORTED") ? "REPORTED" : "DERIVED", ...(guessed ? ["ESTIMATED" as const] : []), ...(predicted ? ["FORECAST" as const] : [])]} note={`${held.names.place}${held.monthly ? ", by month" : ""}`} stale={stale} source={REPORT[held.freq]} date={period(held.shown, held.freq)}
      footer={sourced(REPORT[held.freq], held.monthly && "EIA publishes no weekly demand for this market, so days of supply are monthly.", predicted && `BARREL's ${guessed ? "estimates and forecast start" : "forecast starts"} after the last report.`,
        season && held.year?.stats.note, !(product === "CRUDE" && held.measure === "days") && reserveNote(product, region))}
      tools={<><Segmented small label="Measure" value={measure} onChange={setMeasure} options={MEASURES} /><Segmented small label="Years shown" value={view} onChange={setView} options={VIEWS} /></>}>
      {lacking ? (
        <Empty title="There are no days of supply for this market" action={<Button small onClick={() => setMeasure(null)}>Show stocks</Button>}>{known?.days_of_supply_note}</Empty>
      ) : main.error ? <ErrorNote error={main.error} onRetry={() => void main.refetch()} /> : waiting ? <Skeleton rows={12} />
        : season ? <><SeasonalChart label={label} data={drawn!} moves={moves} extra={extra} ahead={next} shade={shade} gap onPickDate={pick} />{changes.error && <ErrorNote inline title="Builds and draws could not be loaded" error={changes.error} onRetry={() => void changes.refetch()} />}</>
        : <LineChart label={`${label}, ${view === "all" ? "every year" : `last ${view} years`}`} lines={history!.lines} bands={history!.bands} events={events} at={held.shown} onPickDate={pick} />}
    </Panel>
  );
}
