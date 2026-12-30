import { delta, num, Sparkline, type Column } from "@/ui";
import { rank, toneOf, type Row, type UnitChoice } from "./data";
import { UNITS } from "./deal";
import s from "./prices.module.css";

/** The longer table scrolls and the shorter one does not. Both leave room for the bar. */
const BAR = 12, NAME = 232, SHORT_NAME = 164;
/**
 * More room gives more columns, and what is left over makes the line longer. With less room the line goes first, then the dots
 * beside the percentile, then the change on the year, and names get shorter last. So no column is cut in half, and both tables
 * always have the same ones.
 */
export function columnsFor(kind: "price" | "spread", choice: UnitChoice, width: number): Column<Row>[] {
  const unit = choice ? UNITS[choice] : (r: Row) => r.unit, hideUnit = true, value = choice ? 76 : 104;
  let room = width ? width - BAR - (NAME + value + 62 + 62 + 66 + 126 + 96) : 0;
  const take = (columns: number) => { const fits = room >= columns; if (fits) room -= columns; return fits; };
  /** Whether a part of the table has to go, because there is less room than it needs. */
  const drop = (columns: number) => { const short = room < 0; if (short) room += columns; return short; };
  const noLine = drop(96), noDots = drop(52), noYear = drop(66), name = Math.max(SHORT_NAME, NAME + Math.min(0, room));
  const season = take(76), range = season && take(72 + 80 + 72), moves = range && take(80), line = 84 + Math.min(150, Math.max(0, Math.round(room * 0.6)));
  return [
    { id: "name", header: kind === "price" ? "Price" : "Spread", width: name, align: "left", grow: 1, value: (r) => r.short },
    {
      id: "value", header: "Latest", unit, hideUnit, width: value, value: (r) => r.value, lineage: (r) => r.ref, flag: (r) => r.flags.length > 0, tip: (r) => r.flags.map((f) => f.text).join("\n") || undefined,
      cell: (r) => <span className={s.price} data-opens={!!r.ref}><b>{num(r.value, r.unit)}</b>{!choice && <i>{r.unit}</i>}</span>,
    },
    { id: "day", header: "Day", about: "Change from the trading day before", unit, hideUnit, width: 62, change: true, value: (r) => r.change },
    { id: "week", header: "Week", about: "Change over five trading days", unit, hideUnit, width: 62, change: true, value: (r) => r.change_week },
    ...(noYear ? [] : [{ id: "year", header: "Year", about: "Change from the same day a year ago", unit, hideUnit, width: 66, change: true, value: (r: Row) => r.yoy } satisfies Column<Row>]),
    ...(season ? [{ id: "season", header: "Season", about: "Average of the latest full week against the same week in the five years before", unit, hideUnit, width: 76, change: true, value: (r: Row) => r.season?.deviation, tip: (r: Row) => (r.season ? undefined : "Too few years to compare with.") } satisfies Column<Row>] : []),
    {
      id: "rank", header: noDots ? "Percentile" : "5-yr percentile", about: "Share of daily values in the last five years that were below this one", unit: undefined, width: noDots ? 74 : 126, value: (r) => r.percentile_5y, digits: 1, tone: (r) => toneOf(r.percentile_5y),
      tip: (r) => (r.percentile_5y === null ? "Too few days to rank this price." : `Above ${num(r.percentile_5y, "%")}% of days in five years\nAbove ${num(r.percentile_1y, "%")}% of days in one year\nAbove ${num(r.percentile_all, "%")}% of days since ${r.since.slice(0, 4)}`),
      cell: (r) => <Rank percentile={r.percentile_5y} dots={!noDots} />,
    },
    ...(range ? ([["low", "Low", (r: Row) => r.low_5y], ["average", "Average", (r: Row) => r.average_5y], ["high", "High", (r: Row) => r.high_5y]] as const).map(([id, header, value]): Column<Row> => ({ id, header: `5-yr ${header.toLowerCase()}`, unit, hideUnit, width: 72 + (id === "average" ? 8 : 0), value })) : []),
    ...(moves ? [kind === "price"
      ? { id: "moves", header: "Volatility", unit: "%", about: "Percent a year, from daily moves over 60 trading days", width: 80, value: (r: Row) => r.volatility } satisfies Column<Row>
      : { id: "moves", header: "Daily move", about: "Typical size of a daily change, over 60 trading days", unit, hideUnit, width: 80, value: (r: Row) => r.swing } satisfies Column<Row>] : []),
    ...(noLine ? [] : [{ id: "line", header: "One year", width: line + 12, picture: true, value: (r) => r.yoy, cell: (r) => <Sparkline label={`${r.name}, one year, ${delta(r.yoy, r.unit)} ${r.unit}`} values={r.year} width={line - 4} colour="--ink-2" /> } satisfies Column<Row>]),
  ];
}

/** Where the latest value stands among the days of the last five years: a dot on a line from the lowest to the highest. */
function Rank({ percentile, dots }: { percentile: number | null; dots: boolean }) {
  return (
    <span className={s.rank}>
      {dots && percentile !== null && <svg width={56} height={12} viewBox="0 0 56 12" aria-hidden="true"><path d="M2 6h52M28 3.5v5" stroke="var(--line-2)" strokeWidth={1} /><circle cx={2 + (percentile / 100) * 52} cy={6} r={2.5} fill="var(--ink-1)" /></svg>}
      <b>{rank(percentile)}</b>
    </span>
  );
}
