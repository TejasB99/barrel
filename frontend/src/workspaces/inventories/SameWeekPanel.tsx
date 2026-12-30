import type { UseQueryResult } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import type { ApiError } from "@/api/client";
import { useLabel } from "@/api/hooks";
import { stepPeriod } from "@/app/periods";
import { PathChart, type Path } from "@/charts";
import { DataTable, delta, ErrorNote, Panel, period, shortPeriod, Skeleton, usePanelData, useSize, type Column, type PanelData } from "@/ui";
import { PanelContext } from "@/ui/panelData";
import type { Names, Reading, SameWeek, SameWeekTable } from "./data";
import { followed, noChange, noun, spell } from "./facts";
import s from "./inventories.module.css";

interface Shared { years: number; /** When EIA changed what the figure counts. */ restated: Reading["restated"] | undefined; picked: string; onPick: (year: string | null) => void }

const NONE: Reading["restated"] = [], WEEKS = [0, 4, 8], MONTHS = [0, 1, 2];
/** Below this width the table keeps what followed and lets the dates go, so that nothing has to scroll sideways. A scroll bar takes 10 of these pixels. */
const ROOMY = 478;
/** Free pixels under the table from which on there is room to draw what followed. */
const TALL = 170;

/** The same time of year in the past, and what stocks did next. Choosing a year draws it on the lead chart. */
export function SameWeekPanel({ names, query, years, ...rest }: Shared & { names: Names; query: UseQueryResult<SameWeekTable, ApiError> }) {
  const held = useLabel(query, { names, years }), t = query.data, monthly = t?.freq === "M", place = held.names.place;
  return (
    <Panel title={monthly ? "Same month in earlier years" : "Same week in earlier years"} unit={t?.unit ?? "MMbbl"} classes={["REPORTED", "DERIVED"]} note={monthly && t?.rows[0] ? `${place}, ${shortPeriod(t.rows[0].date, "M")}` : place} stale={query.isPlaceholderData} source="EIA" footer={t && followed(t)}>
      {query.error ? <ErrorNote error={query.error} onRetry={() => void query.refetch()} /> : !t ? <Skeleton rows={10} /> : <Years table={t} names={held.names} years={held.years} {...rest} />}
    </Panel>
  );
}

function Years({ table: t, names, years, restated = NONE, picked, onPick }: Shared & { table: SameWeekTable; names: Names }) {
  const [measure, size] = useSize<HTMLDivElement>(), narrow = size.width > 0 && size.width < ROOMY, { unit } = t, monthly = t.freq === "M", now = t.rows[0]?.year;
  const [rest, room] = useSize<HTMLDivElement>(), [under, setUnder] = useState<string | null>(null);
  const label = `${monthly ? "Same month" : "Same week"} in earlier years, ${names.stocks}, ${names.region}`;
  const columns = useMemo((): Column<SameWeek>[] => {
    const freq = monthly ? "M" : "W", why = (value: number | null, from: string, to: string) => (value === null ? noChange(restated, from, to, freq) : undefined);
    // The weeks after this one have not come yet, so they are blank. They are not missing.
    const next = (id: "after_4" | "after_8", header: string): Column<SameWeek> => ({ id, header, group: "What followed", unit, hideUnit: true, width: id === "after_4" ? (narrow ? 58 : 62) : narrow ? 62 : 68, grow: 1, change: true, value: (r) => r[id], text: (r) => (r.year === now && r[id] === null ? "" : delta(r[id], unit)), tip: (r) => (r.year === now ? undefined : why(r[id], r.date, stepPeriod(r.date, freq, (monthly ? 1 : 4) * (id === "after_4" ? 1 : 2)))) });
    return [
      { id: "year", header: "Year", width: 48, align: "left", value: (r) => String(r.year) },
      // Every row of a monthly table is about the same month. Weeks differ by a few days, so they are named where there is room.
      ...(monthly || narrow ? [] : [{ id: "date", header: "Week to", width: 60, align: "left", value: (r) => shortPeriod(r.date, "W") } satisfies Column<SameWeek>]),
      { id: "level", header: "Stocks", unit, hideUnit: true, width: 58, grow: 1, value: (r) => r.level, lineage: (r) => r.ref },
      { id: "deviation", header: narrow ? "Vs avg" : "Vs average", about: `Against the ${spell(years)}-year average of that time`, unit: "%", width: narrow ? 68 : 92, change: true, value: (r) => r.deviation_pct, tip: (r) => (r.deviation_pct === null ? "There is no average to compare with." : undefined) },
      { id: "change", header: narrow ? "Change" : monthly ? "That month" : "That week", about: `Build or draw in that ${noun(freq)}`, unit, hideUnit: true, width: narrow ? 58 : 80, grow: 1, change: true, value: (r) => r.change, tip: (r) => why(r.change, stepPeriod(r.date, freq, -1), r.date) },
      next("after_4", monthly ? "1 month" : "4 weeks"), next("after_8", monthly ? "2 months" : "8 weeks"),
    ];
  }, [monthly, narrow, unit, now, years, restated]);
  usePanelData(useMemo(() => sheet(t, label, years), [t, label, years]), "table");
  // The last two columns as a path for each year. The year on screen has one too, once its weeks have come.
  const paths = useMemo(() => t.rows.flatMap((r): Path[] => (r.after_4 === null || r.left_out ? [] : [{ id: String(r.year), name: `After ${period(r.date, t.freq)}`, values: [0, r.after_4, r.after_8] }])), [t]);
  const average = useMemo((): Path => ({ id: "average", name: "Average", values: [0, t.average_after_4, t.average_after_8] }), [t]);
  return (
    <div ref={measure} className={s.table}>
      <DataTable label={label} columns={columns} rows={t.rows} rowKey={(r) => String(r.year)} sortable exportable={false}
        selected={t.rows.some((r) => String(r.year) === picked) ? picked : String(now)} onHover={(r) => setUnder(r && String(r.year))} onSelect={(r) => onPick(r.year === now || String(r.year) === picked ? null : String(r.year))}
        weight={(r) => (r.left_out ? "quiet" : undefined)} rowTip={(r) => `${monthly ? "" : "Week ending "}${period(r.date, t.freq)}. ${r.year === now ? "The year on screen" : `${r.left_out ? "Left out of normal. " : ""}Draw ${r.year} on the chart`}`} />
      {/* Only a tall window has room for this. The table above holds the same figures, so the chart stays out of the panel's own table view and file. */}
      <div ref={rest} className={s.after}>{room.height >= TALL && paths.length > 2 && (
        <PanelContext value={null}>
          <h3>Change over the next {monthly ? "two months" : "eight weeks"}, {unit}</h3>
          <PathChart label={`Change in stocks after the same ${noun(t.freq)} in earlier years, ${names.stocks}, ${names.region}`} steps={monthly ? MONTHS : WEEKS} stepName={monthly ? "months after" : "weeks after"} unit={unit} paths={paths} each="One earlier year" middle={average}
            focus={[under, picked, String(now)].find((y) => paths.some((p) => p.id === y))} onPick={(y) => onPick(y === String(now) || y === picked ? null : y)} />
        </PanelContext>
      )}</div>
    </div>
  );
}

/** The file has every column and whole dates, however narrow the panel is. */
function sheet(t: SameWeekTable, name: string, years: number): PanelData {
  const { unit } = t, [one, two] = t.freq === "M" ? ["month", "two months"] : ["four weeks", "eight weeks"];
  return {
    name, columns: [{ label: t.freq === "M" ? "Month" : "Week ending" }, { label: "Stocks", unit }, { label: `Against the ${spell(years)}-year average`, unit: "%" }, { label: `Change in that ${noun(t.freq)}`, unit }, { label: `Change over the next ${one}`, unit }, { label: `Change over the next ${two}`, unit }, { label: "Left out of normal" }],
    rows: () => t.rows.map((r) => [r.date, r.level, r.deviation_pct, r.change, r.after_4, r.after_8, r.left_out ? "yes" : ""]),
  };
}
