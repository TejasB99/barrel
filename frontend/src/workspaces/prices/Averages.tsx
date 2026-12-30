import { useMemo, type ReactNode } from "react";
import type { Schema } from "@/api/client";
import type { Calculation } from "@/app/store";
import { DataTable, delta, inSentence, month, num, Panel, period, useSize, type Column, type DataClass } from "@/ui";
import s from "./prices.module.css";

export type AverageTable = Schema<"PriceContextGroup">;
type Line = AverageTable["rows"][number];

/** The averages in few words, for the switch between them. */
export const AVERAGES: Record<string, string> = { lease: "Crude, monthly", premium: "Premium, weekly", regular: "Regular, weekly", diesel: "Diesel, weekly" };

interface AveragesProps {
  of: AverageTable; stale: boolean; tools?: ReactNode;
  /** Something that the reader has to know first. It stands over the table. */
  above?: ReactNode;
  /** The row that is drawn beside the table, for averages that open a chart. */
  picked?: string; onPick?: (id: string) => void;
  hug?: boolean;
}

/** Averages that EIA publishes once a month or once a week. They are not spot prices, so they have a panel of their own. */
export function Averages({ of, stale, tools, above, picked, onPick, hug }: AveragesProps) {
  const [measure, { width }] = useSize<HTMLDivElement>(), columns = useMemo(() => columnsFor(of, width), [of, width]), when = period(of.period, of.freq);
  const classes = useMemo(() => [...new Set<DataClass>([...of.rows.flatMap((r) => [r.season.data_class, ...(r.ahead ? [r.ahead.data_class] : [])]), "DERIVED"])], [of]);
  return (
    <Panel title={of.name} unit={of.unit} classes={classes} note={of.freq === "M" ? `${when}, average of the month` : `Monday, ${when}`} tools={tools} stale={stale} source="EIA" date={when} footer={of.note} hug={hug}>
      {above}
      <div ref={measure} className={s.table}>
        <DataTable label={`${of.name}, ${when}`} columns={columns} rows={of.rows} rowKey={(r) => r.id} sortable rowTip={(r) => `Published since ${month(r.since)}`} selected={onPick && picked} onSelect={onPick && ((r) => onPick(r.id))} />
      </div>
    </Panel>
  );
}

/** The gap to the price that the others are compared with, for the panel at the right. Both prices open their own source. */
export const gapOf = (t: AverageTable, r: Line) => (): Calculation => ({
  title: `${t.name}, ${r.name}, less ${inSentence(t.base_name)}. ${period(t.period, t.freq)}`, value: r.over_base!.value, unit: t.unit, change: true, formula: "The first price minus the second.",
  inputs: [{ label: `${t.name}, ${r.name}`, value: r.season.value, unit: t.unit, ref: r.season.ref }, { label: t.base_name, value: r.base!.value, unit: t.unit, ref: r.base!.ref }],
  note: typeof r.over_base!.avg === "number" ? `In the same ${t.freq === "M" ? "month" : "week"} of the five years before, the difference was ${delta(r.over_base!.avg, t.unit)} ${t.unit} on average.` : undefined,
});

/** More room gives more columns. What is left over goes to all of them, so a figure never stands far from its name. */
function columnsFor(t: AverageTable, width: number): Column<Line>[] {
  const step = t.freq === "M" ? "month" : "week", same = `the same ${step} in the five years before`, gap = `Less ${inSentence(t.base_name)}`, narrow = width > 0 && width < 640, wide = width >= 900;
  const ahead = t.rows.find((r) => r.ahead)?.ahead?.period;
  const figure = (id: string, header: string, value: Column<Line>["value"], more: Partial<Column<Line>> = {}): Column<Line> => ({ id, header, unit: t.unit, hideUnit: true, width: 72, grow: 1, value, ...more });
  // The price that the others are compared with has no difference of its own, so its cells stay empty.
  const over = (value: (r: Line) => number | null | undefined) => ({ group: gap, width: 76, text: (r: Line) => (r.over_base ? num(value(r), t.unit) : "") });
  return [
    { id: "name", header: t.row_name, width: narrow ? 176 : 216, align: "left", grow: 2, value: (r) => r.name },
    figure("value", "Average", (r) => r.season.value, { lineage: (r) => r.season.ref, strong: true }),
    figure("change", step === "month" ? "Month" : "Week", (r) => r.season.change, { about: `Change from the ${step} before`, change: true }),
    figure("yoy", "Year", (r) => r.season.yoy, { about: `Change from the same ${step} a year ago`, change: true }),
    ...(narrow ? [] : [figure("season", "vs 5-yr avg", (r) => r.season.deviation, { about: `Against the average of ${same}`, width: 84, change: true })]),
    ...(wide ? [figure("low", "5-yr low", (r) => r.season.min, { about: `Lowest average of ${same}` }), figure("average", "5-yr avg", (r) => r.season.avg, { about: `Average of ${same}` }), figure("high", "5-yr high", (r) => r.season.max, { about: `Highest average of ${same}` })] : []),
    ...(ahead ? [figure("ahead", month(ahead), (r) => r.ahead?.value, { group: "EIA expects", about: "EIA's forecast of the average for this month", data_class: "FORECAST", lineage: (r) => r.ahead?.ref, cell: (r) => <span className={s.ahead}>{num(r.ahead?.value, t.unit)}</span> })] : []),
    figure("gap", "Now", (r) => r.over_base?.value, { ...over((r) => r.over_base?.value), lineage: (r) => (r.over_base && r.base ? gapOf(t, r) : null) }),
    figure("usual", "5-yr avg", (r) => r.over_base?.avg, { ...over((r) => r.over_base?.avg), about: `Average of this difference in ${same}` }),
  ];
}
