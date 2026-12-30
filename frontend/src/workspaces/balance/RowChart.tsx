import { useMemo } from "react";
import { useForecast } from "@/app/forecast";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { FanChart, LineChart, SeasonalChart, seasonOf, type LineSeries } from "@/charts";
import { Empty, inSentence, Panel, period, productColour, Segmented, seriesColour } from "@/ui";
import type { Side } from "./columns";
import type { Line } from "./data";
import { aheadIn, expected, share, usual } from "./facts";

interface RowChartProps { line: Line; sides: Side[]; stale: boolean; /** Which view to show when there is room for both. */ only?: "season" | "history" }

const YEARS = { "3y": 3, "10y": 10 } as const;
type View = "season" | keyof typeof YEARS;

/** The chosen line of the workbook over time and, in forecast mode, in the months ahead. The points set the date on screen. */
export function RowChart({ line, sides, stale, only }: RowChartProps) {
  const [chosen, setView] = useParam<View>("chart", "season");
  const [main, other] = sides as [Side, Side | undefined], { periods, freq, at } = main.balance, latest = useApp((a) => a.at) === null, set = useApp((a) => a.set);
  // Two lines on one seasonal chart would need ten, so a comparison is always shown as history.
  const seasonal = only ? only === "season" : chosen === "season" && !other, view = chosen === "season" ? "3y" : chosen;
  const name = line.parent ? `${line.parent.label}: ${inSentence(line.label)}` : line.label, label = `${name}, ${main.name}`;
  // Side by side, the two views need their own names.
  const title = only ? `${name} ${only === "season" ? "through the year" : "over time"}` : name;

  const mine = main.find(line), theirs = other?.find(line);
  // Two sides have two forecasts. The table shows both, and a chart of four lines would be hard to read.
  const forecast = useForecast(main.balance), next = useMemo(() => (other ? null : expected(forecast, main.balance, line.id)), [forecast, main.balance, other, line.id]);
  // The month on screen can lie in the next year. Then the chart is of that year, with this one as the year before.
  const upTo = next && next.shown.slice(0, 4) !== at.slice(0, 4) ? `${next.shown.slice(0, 4)}-12-31` : at;
  const season = useMemo(() => (seasonal ? seasonOf(periods, line.values, freq, line.unit, upTo) : null), [seasonal, periods, line, freq, upTo]), ahead = useMemo(() => season && next && aheadIn(next, season.dates), [season, next]);
  const history = useMemo(() => {
    if (seasonal) return null;
    const count = YEARS[view] * (freq === "M" ? 12 : 52) + 1, dates = [...periods.slice(-count), ...(next?.dates ?? [])];
    // Two products keep their own colours. Two regions, or two grades that share a colour, take the first two of the general set.
    const own = [main, other].map((x) => productColour(x?.balance.product ?? "")), apart = other && other.balance.product !== main.balance.product && own[0] !== own[1];
    const cut = (side: Side, l: Line, i: number): LineSeries => ({ id: String(i), name: side.name, unit: l.unit, dates: side.balance.periods.slice(-count), values: l.values.slice(-count), data_class: l.data_class, colour: !other ? "--current" : apart ? own[i] : seriesColour(i) });
    const range = other || !mine ? [] : dates.map((d) => usual(periods, mine.values, freq, d));
    // A step in a line can come from a new definition and not from the market, so its date is marked.
    const events = [...new Map([mine, theirs].flatMap((l) => l?.redefined ?? []).filter((c) => c.date > dates[0]!).map((c) => [c.date + c.label, { date: c.date, label: c.label }])).values()];
    return { events, lines: [...(mine ? [cut(main, mine, 0)] : []), ...(other && theirs ? [cut(other, theirs, 1)] : [])], bands: range.some(Boolean) ? [{ id: "usual", name: "5-yr range", dates, low: range.map((r) => r?.min ?? null), high: range.map((r) => r?.max ?? null) }] : [] };
  }, [seasonal, view, freq, periods, main, other, mine, theirs, next]);
  // Without a date the screen shows the latest report or, in forecast mode, the running month.
  const choose = (date: string) => set({ at: latest && date === at && !forecast ? null : date });

  const about = [next && "BARREL's forecast starts after the last report.", season && mine?.summary.avg_note].filter(Boolean).join(" ") || null;
  const known = [mine, theirs].some((l) => l?.values.some((v) => v !== null)), options = [{ value: "season" as const, label: "Season" }, { value: "3y" as const, label: "3 years" }, { value: "10y" as const, label: "10 years" }].filter((o) => o.value !== "season" || (!only && !other));
  return (
    <Panel title={title} unit={line.unit} classes={[line.data_class, ...(next ? ["FORECAST" as const] : [])]} stale={stale} source="EIA" date={period(at, freq)} footer={about && `Source: EIA. ${about}`}
      tools={only === "season" ? undefined : <Segmented small label="View" value={seasonal ? "season" : view} onChange={setView} options={options} />}>
      {!known ? <Empty title="Nothing to draw">EIA reports no figures for this line.</Empty>
        : season ? <SeasonalChart label={label} data={season} ahead={ahead} gap={!ahead && share(line) !== null} zero={line.kind === "days"} onPickDate={choose} />
        : next && history ? <FanChart label={label} unit={line.unit} name="Forecast" history={history.lines[0]!} forecast={next} season={history.bands[0]} at={next.shown} onPickDate={choose} />
        : history && <LineChart label={other ? `${name}: ${sides.map((x) => x.name).join(" and ")}` : label} lines={history.lines} bands={history.bands} events={history.events} onPickDate={choose} />}
    </Panel>
  );
}
