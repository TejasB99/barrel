import { useMemo, type ComponentProps } from "react";
import { addDays } from "@/app/periods";
import { of, type ScenarioResult } from "@/app/scenario";
import { LineChart, sharedScale, type Band, type ChartEvent, type LineSeries } from "@/charts";
import { day, delta, Empty, Panel, shortDay } from "@/ui";
import { isTouched, SOURCE, type Place } from "./shared";
import { title } from "./words";
import s from "./scenarios.module.css";

type Options = Omit<ComponentProps<typeof LineChart>, "label" | "gutter" | "link" | "dates">;
const GUTTER = 44;
/** Days that the charts show before the first shock. A storm in August does not need the whole spring in front of it. */
export const LEAD = 42;

/** Stocks, and under them the distance from the baseline at a scale of its own, on the same dates. */
export function Pair({ name, stocks, change }: { name: string; stocks: Options; change: Options }) {
  return (
    <div className={s.charts}>
      <div><LineChart label={`Stocks, ${name}`} {...stocks} gutter={GUTTER} dates={false} link="scenario" /></div>
      <p>Difference from the baseline</p>
      <div><LineChart label={`Difference from the baseline, ${name}`} {...change} gutter={GUTTER} link="scenario" legend={false} /></div>
    </div>
  );
}

const known = (lines: (number | null)[][]) => lines.flat().filter((x): x is number => x !== null);
/** Room for the lines first. What lies behind them shows as far as it is near, so that a range far away cannot flatten the lines. */
export function near(lines: (number | null)[][], behind: (number | null)[][] = []): [number, number] {
  const own = known(lines), min = Math.min(...own), max = Math.max(...own), room = 0.35 * (max - min || 1);
  return sharedScale([...own, ...known(behind).map((x) => Math.min(max + room, Math.max(min - room, x)))]);
}

interface PathsProps {
  result: ScenarioResult; place: Place; stale: boolean;
  /** Leave the second chart out where there is no room for it. */
  flat?: boolean;
  /** The band is still being worked out. Its name keeps its place in the legend. */
  isPartial?: boolean;
  /** A day that the reader chose for the map beside the charts. */
  day?: string | null;
  onDay?: (date: string) => void;
}

/** The lead: stocks with and without the shock, and under them the gap, with the day when it is largest. */
export function Paths({ result, place, stale, flat, isPartial, day: chosen, onDay }: PathsProps) {
  const whole = of(result.paths, place.region, place.product), cell = of(result.cells, place.region, place.product), { shocks, window, band } = result, name = title(place), isMoved = isTouched(cell);
  const view = useMemo(() => {
    if (!whole || !cell) return null;
    const on = shocks.filter((x) => x.enabled), first = on.map((x) => x.start).sort()[0], skip = first ? Math.max(0, result.dates.findIndex((d) => d >= addDays(first, -LEAD))) : 0;
    const cut = <T,>(all: T[]): T[] => (skip ? all.slice(skip) : all), dates = cut(result.dates);
    const path = { baseline: cut(whole.baseline), scenario: cut(whole.scenario), no_response: cut(whole.no_response), low: cut(whole.low), high: cut(whole.high), change: cut(whole.change), change_low: cut(whole.change_low), change_high: cut(whole.change_high), normal_low: cut(whole.normal_low), normal_high: cut(whole.normal_high) };
    const line = (id: string, label: string, values: (number | null)[], more: Partial<LineSeries>): LineSeries => ({ id, name: label, unit: "MMbbl", data_class: "SCENARIO", dates, values, ...more });
    const helped = path.no_response.some((v, i) => Math.abs(v - path.scenario[i]!) > 0.005), largest = `Largest gap ${shortDay(cell.gap_date)}: ${delta(cell.gap, "MMbbl")}`;
    const events: ChartEvent[] = on.map((x) => ({ date: x.start, end: x.end === x.start ? null : x.end, label: on.length === 1 ? "Shock" : x.name }));
    const lines = [
      line("baseline", "Baseline", path.baseline, { colour: "--current", width: 2, over: true, data_class: "FORECAST" }), ...(helped ? [line("quiet", "No response", path.no_response, { colour: "--scenario", dash: true, width: 1.25 })] : []), ...(isMoved ? [line("scenario", helped ? "With responses" : "Scenario", path.scenario, { colour: "--scenario", width: 2 })] : []),
    ];
    const none = dates.map(() => null), spread = (low: (number | null)[], high: (number | null)[]): Band[] => (band || isPartial ? [{ id: "band", name: "80% band", dates, low: band ? low : none, high: band ? high : none, colour: "--scenario", opacity: 0.16 }] : []);
    const quiet = path.no_response.map((v, i) => v - path.baseline[i]!), gap: LineSeries[] = [...(helped ? [line("quiet", "No response", quiet, { colour: "--scenario", dash: true, width: 1.25 })] : []), line("scenario", helped ? "With responses" : "Scenario", path.change, { colour: "--scenario", width: 2 })];
    return {
      stocks: { lines, bands: [{ id: "normal", name: "Five-year range", dates, low: path.normal_low, high: path.normal_high, colour: "--ink-2", opacity: 0.1 } as Band, ...spread(path.low, path.high)], events: flat && isMoved ? [...events, { date: cell.gap_date, label: largest }] : events, scale: near([path.baseline, path.scenario, path.no_response, path.low, path.high], [path.normal_low, path.normal_high]) },
      change: { lines: gap, bands: spread(path.change_low, path.change_high), events: [...events.map((e) => ({ ...e, label: "" })), { date: cell.gap_date, label: largest }] },
    };
  }, [whole, cell, isMoved, result.dates, shocks, band, isPartial, flat]);
  if (!view) return <Panel title="Stocks"><Empty title="No path">BARREL has no baseline for this choice.</Empty></Panel>;
  return (
    <Panel title={`Stocks, ${name}`} unit="MMbbl" classes={["FORECAST", "SCENARIO"]} note={window ? undefined : "No shock yet"} stale={stale} source={SOURCE} date={`Stocks to ${day(result.baseline.origin)}`}>
      {isMoved && !flat ? <Pair name={name} stocks={{ ...view.stocks, at: chosen, onPickDate: onDay }} change={{ ...view.change, at: chosen, onPickDate: onDay }} /> : <LineChart label={`Stocks, ${name}`} {...view.stocks} at={chosen} onPickDate={onDay} />}
    </Panel>
  );
}
