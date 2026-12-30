import { useCallback, useMemo } from "react";
import type { Schema } from "@/api/client";
import { useLabel } from "@/api/hooks";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { cx, DataTable, day, ErrorNote, inSentence, Panel, Segmented, Skeleton, SplitPane, useSize } from "@/ui";
import { Averages, AVERAGES, type AverageTable } from "./Averages";
import { columnsFor } from "./columns";
import { usePriceDay, type Row, type UnitChoice } from "./data";
import { UNITS } from "./deal";
import { Detail } from "./Detail";
import { Futures } from "./Futures";
import s from "./prices.module.css";
import type { useBoards } from "./data";

/** Short names for the groups. They stand in front of the first row of each. */
const GROUP: Record<string, string> = { crude: "Crude", gasoline: "Gasoline", diesel: "Diesel", jet: "Jet", propane: "Propane", location: "Regional", product: "Product", crack: "Crack", margin: "Refining" };
const NONE: Row[] = [], NO_TABLES: AverageTable[] = [];
/** Pixels that a panel with a table of so many rows needs: its title, two lines of headings, the rows and the footer. */
const heightOf = (rows: number) => 28 + 45 + rows * 24 + 24;
/** Names that keep their capital in the middle of a sentence. */
const PLACE = /^(Gulf|New|Los|Chicago|Group|[A-Z]{2})/;

/** Spot prices, the spreads between them, and how unusual each one is. The chosen row is drawn at the right. */
export function Board({ boards, choice, picked, home, onPick }: { boards: ReturnType<typeof useBoards>; choice: UnitChoice; picked: string; /** The row to go back to if the chosen one has no price. */ home: string; onPick: (id: string) => void }) {
  const { board, spreads } = boards, prices = board.data, unit = (c: UnitChoice) => (c ? UNITS[c] : undefined);
  // A unit belongs to its figures. Until the new ones are here, the old ones keep the unit that they are in.
  const inPrices = useLabel(board, choice), inSpreads = useLabel(spreads, choice);
  const priceRows = useMemo(() => (prices ? [...prices.groups.flatMap((g) => g.rows), ...prices.imports] : NONE), [prices]);
  const spreadRows = useMemo(() => spreads.data?.groups.flatMap((g) => g.rows) ?? NONE, [spreads.data]);
  // The server names EIA and the company that supplies its prices.
  const from = priceRows.find((r) => r.kind === "price")?.source, wide = !!prices?.futures.available, usual = priceRows.find((r) => r.id === home && r.id !== picked);
  // An old day has fewer prices, and the screen must not ask for one that had not started. The two tables of that day know. Until they
  // are here, the last ones may tell when the price began.
  const at = usePriceDay(), live = useApp((a) => a.asOf === null), rows = useMemo(() => [...priceRows, ...spreadRows], [priceRows, spreadRows]), row = rows.find((r) => r.id === picked);
  const held = [board, spreads].every((q) => q.isSuccess && !q.isPlaceholderData), failed = board.isError || spreads.isError, began = at === null ? live : !!row && row.since <= at;
  const ask = held ? !!row : began || failed, gone = held && !row;
  // A tall window has room for the averages under the spreads. In a lower one, a switch puts them in the place of the spreads.
  const [measure, room] = useSize<HTMLDivElement>(), [below, setBelow] = useParam("below", "spreads"), tables = prices?.context ?? NO_TABLES, chosen = tables.find((t) => t.id === below);
  const both = !!spreads.data && tables.length > 0 && room.height >= heightOf(spreadRows.length) + Math.max(...tables.map((t) => heightOf(t.rows.length))) + (wide ? heightOf(3) : 0), averages = chosen ?? (both ? tables[0] : undefined);
  const turn = tables.length > 0 && <Segmented small label={both ? "Averages" : "Under the spot prices"} value={averages?.id ?? "spreads"} onChange={setBelow} options={[...(both ? [] : [{ value: "spreads", label: "Spreads" }]), ...tables.map((t) => ({ value: t.id, label: AVERAGES[t.id] ?? t.name, tip: t.name }))]} />;
  return (
    <SplitPane id="prices" initial={0.62} min={[480, 360]}>
      <SplitPane id="prices-board" direction="column" initial="content" min={[120, 200]}>
        <Panel title="Spot prices" unit={unit(inPrices)} classes={prices?.imports.length ? ["REPORTED", "YOURS"] : "REPORTED"} hug stale={board.isPlaceholderData} source={from} date={prices && day(prices.at)}
          footer={prices && `${from ? `${from}. ` : ""}No free source: ${prices.not_available.map((x, i) => (i && !PLACE.test(x) ? inSentence(x) : x)).join("; ").replace(/Group (?=\d)/, "Group\u00a0")}.`}>
          {!!prices?.import_problems.length && <ul className={s.alerts} role="status">{prices.import_problems.map((p) => <li key={p}>{p}</li>)}</ul>}
          {board.error ? <ErrorNote error={board.error} onRetry={() => void board.refetch()} /> : !prices ? <Skeleton rows={11} />
            : <Prices label="Spot prices" kind="price" groups={prices.groups} rows={priceRows} choice={inPrices} picked={picked} onPick={onPick} />}
        </Panel>
        <div ref={measure} className={cx(s.stack, both && s.both)}>
          {(both || !averages) && <Panel title="Spreads and cracks" unit={unit(inSpreads)} classes="DERIVED" tools={!both && turn} hug={both} stale={spreads.isPlaceholderData} source={spreadRows[0]?.source} date={spreads.data && day(spreads.data.at)}
            footer="Shaded: the top or bottom tenth of the last five years. A corner mark means that the price needs a second look.">
            {spreads.error ? <ErrorNote error={spreads.error} onRetry={() => void spreads.refetch()} /> : !spreads.data ? <Skeleton rows={14} />
              : <Prices label="Spreads and cracks" kind="spread" groups={spreads.data.groups} rows={spreadRows} choice={inSpreads} picked={picked} onPick={onPick} />}
          </Panel>}
          {averages && <Averages of={averages} stale={board.isPlaceholderData} tools={turn} />}
          {/* For dates up to April 2024 there is a futures curve as well. */}
          {wide && <Futures data={prices!.futures} />}
        </div>
      </SplitPane>
      <Detail id={picked} choice={choice} ask={ask} gone={gone} other={usual && { name: usual.short, open: () => onPick(home) }} />
    </SplitPane>
  );
}

interface PricesProps { label: string; kind: "price" | "spread"; groups: Schema<"PriceBoardGroup">[]; rows: Row[]; choice: UnitChoice; picked: string; onPick: (id: string) => void }

/** Prices and spreads share one form: the same columns at the same places. */
export function Prices({ label, kind, groups, rows, choice, picked, onPick }: PricesProps) {
  const [measure, size] = useSize<HTMLDivElement>();
  const columns = useMemo(() => columnsFor(kind, choice, size.width), [kind, choice, size.width]), all = useMemo(() => columnsFor(kind, choice, Infinity), [kind, choice]);
  const names = useMemo(() => new Map(groups.flatMap((g) => g.rows.map((r) => [r.id, GROUP[g.id] ?? g.name]))), [groups]), sectionOf = useCallback((r: Row) => names.get(r.id) ?? "Your file", [names]);
  return (
    <div ref={measure} className={cx(s.table, s.aligned)}>
      <DataTable label={label} columns={columns} fileColumns={all} rows={rows} rowKey={(r) => r.id} sectionOf={sectionOf} sortable selected={picked} onSelect={(r) => onPick(r.id)} rowTip={tipOf} empty="No price had been published by this date." />
    </div>
  );
}

const tipOf = (r: Row) => [r.formula ? `${r.name}: ${r.formula}` : r.place ? `${r.name}` : r.name, r.note].filter(Boolean).join("\n");
