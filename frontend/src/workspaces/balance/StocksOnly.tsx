import type { UseQueryResult } from "@tanstack/react-query";
import { useMemo, type ReactNode } from "react";
import type { ApiError, Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { laterDate, useReferenceMark } from "@/app/meta";
import { stepPeriod } from "@/app/periods";
import { useApp, type Freq } from "@/app/store";
import { Button, DataTable, Empty, ErrorNote, Panel, PanelGrid, period, Skeleton, useSize, Workspace } from "@/ui";
import { layout, REPORT, TintKey, type Side } from "./columns";
import type { Question } from "./data";
import { stockLine } from "./facts";
import { RowChart } from "./RowChart";
import s from "./balance.module.css";

/** Years to load: ten to draw, and the five before them for their usual range. */
const YEARS = 16;

/**
 * The workbook for a place where EIA publishes inventories but no balance, such as New England:
 * the one line there is, with the same columns, references and charts.
 */
export function StocksOnly({ asked, names, show, tools }: { asked: Question & { at: string }; names: { product: string; region: string }; show: string; tools: ReactNode }) {
  const query = useApi("/api/series", { keys: `${asked.freq}.stocks_end.${asked.product}.${asked.region}`, start: stepPeriod(asked.at, asked.freq, -YEARS * (asked.freq === "M" ? 12 : 52)) });
  // The title of the screen belongs to the figures too, so it changes with them.
  const shown = useLabel(query, { asked, names }), { product, region, freq, at } = shown.asked, name = shown.names.region, stale = query.isPlaceholderData;
  const [measure, size] = useSize<HTMLDivElement>(), mark = useReferenceMark();
  const book = useMemo(() => {
    const found = query.data?.lines[0] && stockLine(query.data.lines[0], freq, at);
    if (!found) return null;
    const side: Side = { balance: { product, region, ...found.frame }, name, find: (l) => (l.id === found.line.id ? found.line : undefined) };
    return { side, line: found.line };
  }, [query.data, product, region, freq, at, name]);
  const columns = useMemo(() => (book && size.width ? layout([book.side], [book.line], show, size.width, []) : []), [book, show, size.width]);

  return (
    <Workspace title="Supply and demand" subtitle={`${shown.names.product}, ${name}, ${period(at, freq)}. Inventories only.${mark && ` ${mark}`}`} tools={tools}>
      {query.error || (query.data && !stale && !book) ? <Nothing query={query} freq={freq} at={at} /> : (
        <PanelGrid rows="auto minmax(0, 1fr)">
          <Panel title={freq === "M" ? "Monthly inventories" : "Weekly inventories"} stale={stale} hug source={REPORT[freq]} date={period(at, freq)} footer={<div className={s.notes}><span>Source: {REPORT[freq]}.</span> <span><TintKey /></span></div>}>
            <div ref={measure} className={s.table}>
              {book ? <DataTable label={`Inventories, ${name}`} columns={columns} rows={[book.line]} rowKey={(l) => l.id} selected={book.line.id} startRight /> : <Skeleton rows={3} />}
            </div>
          </Panel>
          {book && <PanelGrid columns="1fr 1fr"><RowChart line={book.line} sides={[book.side]} stale={stale} only="season" /><RowChart line={book.line} sides={[book.side]} stale={stale} only="history" /></PanelGrid>}
        </PanelGrid>
      )}
    </Workspace>
  );
}

/** Why there are no figures, and where some are. */
function Nothing({ query, freq, at }: { query: UseQueryResult<Schema<"SeriesResponse">, ApiError>; freq: Freq; at: string }) {
  const set = useApp((a) => a.set), later = laterDate(useApp((a) => a.at), useApp((a) => a.asOf), freq), first = query.data?.lines[0]?.dates[0];
  if (query.error?.status === 404 && freq === "M") return <Empty title="There are no monthly inventories for this choice" action={<Button small onClick={() => set({ freq: "W" })}>Show weekly</Button>}>EIA publishes them by week only.</Empty>;
  if (query.error) return <ErrorNote error={query.error} onRetry={() => void query.refetch()} />;
  return <Empty title={`There are no inventories for ${period(at, freq)}`} action={later && <Button small onClick={() => set(later.patch)}>{later.label}</Button>}>{first ? `EIA's figures start with ${period(first, freq)}.` : "EIA had published none by then."}</Empty>;
}
