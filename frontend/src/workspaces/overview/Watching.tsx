import { useMemo } from "react";
import { hasScreen, useFollow } from "@/app/links";
import { useVocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { liftColumn, useWatchlist, WatchAdd, watchColumn, type WatchRow } from "@/app/watch";
import { DataTable, day, delta, NOT_AVAILABLE, Panel, scoreDigits, shortDay, TextButton, useSize, type Column } from "@/ui";
import { signClass } from "@/ui/figures";
import { Dated } from "./bits";
import { gapOf, rarity, toneOf } from "./facts";
import s from "./overview.module.css";

/** Ground of a change that is rare for the time of year. */
const toneFor = (r: WatchRow) => (r.unusual ? toneOf(r.unusual, (r.change?.value ?? 0) >= (r.usual?.value ?? 0) ? 1 : -1) : undefined);
const digits = (r: WatchRow) => scoreDigits(r.unit);

/** The measures that the reader follows: latest value, change on the week, what is usual, how far from normal, and the way to each. */
export function Watching({ switcher }: { switcher?: React.ReactNode }) {
  const [list, query] = useWatchlist(), { data } = query, follow = useFollow(), { hover } = useApp.getState(), vocab = useVocab(), [box, { width }] = useSize<HTMLDivElement>(), week = data?.week;
  const columns = useMemo((): Column<WatchRow>[] => {
    const isNarrow = width < 440;
    return [
      {
        id: "name", header: "Measure", width: 148, grow: 1, value: (r) => r.name, canOpen: (r) => hasScreen(r.link.workspace), onOpen: (r) => follow(r.link),
        // The panel names the week. Only a price is of another day.
        cell: (r) => <span className={s.link} data-tip-cut={r.name}>{r.name.replace(/ score$/, "")}{!isNarrow && r.date && r.date !== week && <small>{shortDay(r.date)}</small>}</span>,
      },
      { id: "value", header: "Latest", unit: (r) => r.unit, digits, width: 54, value: (r) => r.value.value, lineage: (r) => r.value.ref, tip: (r) => r.reason ?? r.value.note ?? (r.date ? day(r.date) : undefined) },
      { id: "unit", header: "Unit", width: 50, align: "left", value: (r) => r.unit, cell: (r) => <span className={s.quiet}>{r.unit}</span> },
      {
        id: "change", header: "Change", about: `Change on the week, in the unit of the line${isNarrow ? ". A coloured ground marks one that is rare for the time of year" : ""}`, unit: (r) => r.unit, digits, width: 54, change: true, value: (r) => r.change?.value, tone: isNarrow ? toneFor : undefined,
        tip: (r) => [r.change?.note, isNarrow && r.unusual?.odds].filter(Boolean).join(". ") || undefined, lineage: (r) => (r.change?.ref ?? (r.key && r.value.ref?.startsWith("series:W.") ? `${r.value.ref}~change` : null)),
      },
      ...(width < 520 ? [] : [{ id: "usual", header: "Usual", about: "The middle change in the same weeks of the last five years", unit: (r: WatchRow) => r.unit, width: 54, quiet: true, value: (r: WatchRow) => r.usual?.value, text: (r: WatchRow) => (r.usual ? delta(r.usual.value, r.unit, digits(r)) : NOT_AVAILABLE), tip: (r: WatchRow) => r.usual?.note ?? undefined }]),
      ...(isNarrow ? [] : [{ id: "rare", header: "How rare", about: "How often the same weeks of the last ten years brought a move this large", width: 62, value: (r: WatchRow) => (r.unusual ? rarity(r.unusual) : NOT_AVAILABLE), rank: (r: WatchRow) => r.unusual?.percent, tip: (r: WatchRow) => r.unusual?.odds, tone: toneFor }]),
      ...(width < 600 ? [] : [{
        id: "normal", header: "Against five-year average, percent (points for rates)", head: "vs 5-yr", about: "Distance from the average of the same week in the last five years: in points for a rate, in percent for the rest. Prices and scores have no season", width: 72,
        value: (r: WatchRow) => gapOf(r.seasonal)?.value, unit: (r: WatchRow) => gapOf(r.seasonal)?.unit ?? "",
        cell: (r: WatchRow) => { const gap = gapOf(r.seasonal); return gap ? <span className={signClass(gap.value, "%")}>{delta(gap.value, "%")}<small className={s.unit}>{gap.unit}</small></span> : <span className={s.quiet}>{NOT_AVAILABLE}</span>; },
      }]),
      ...(width < 520 ? [] : [liftColumn(list, (r: WatchRow) => r.id)]),
      watchColumn(list, (r) => r.id, true),
    ];
  }, [follow, list, width, week]);
  return (
    <Panel title="Watchlist" file={week && `Watchlist, week to ${day(week)}`} classes={["REPORTED", "DERIVED"]} note={week && `Week to ${shortDay(week)}`} source="EIA, calculated by BARREL" date={week && `Week to ${day(week)}`} hideFooter stale={query.isPlaceholderData}
      tools={data ? <>{!list.isUsual && <TextButton className={s.small} data-tip="Replace your list with the one BARREL starts with" onClick={list.reset}>Standard list</TextButton>}<WatchAdd list={list} width={132} />{switcher}</> : switcher}>
      <div ref={box} className={s.fill}>
        <Dated query={query} rows={9} title="The watchlist has no figures for this date">
          {(d) => width > 0 && <DataTable label="Watchlist" columns={columns} rows={list.rows} rowKey={(r) => r.id} sortable onHover={(r) => hover(r && vocab.region(r.region) ? r.region : null)} rowTip={(r) => r.sentence ?? r.reason ?? undefined} empty={d.note ?? "Nothing is on the list. Add a measure above, or click a star in a table."} />}
        </Dated>
      </div>
    </Panel>
  );
}
