import { useQueryClient, type QueryClient, type UseQueryResult } from "@tanstack/react-query";
import { useMemo } from "react";
import { create } from "zustand";
import { put, type ApiError, type Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { Combobox, cx, Icon, toast, type Column } from "@/ui";
import { useApp } from "./store";
import s from "./watch.module.css";

export type WatchRow = Schema<"BriefRow">;
export type WatchOption = Schema<"WatchOption">;
type Answer = Schema<"WatchlistAnswer">;

export interface Watchlist {
  ids: string[];
  /** Everything that BARREL can follow, by id. */
  options: ReadonlyMap<string, WatchOption>;
  /** The lines with their figures, in the order of the list. One that was just added has none yet. */
  rows: WatchRow[];
  isSaving: boolean;
  /** The list that BARREL starts with, unchanged. */
  isUsual: boolean;
  has: (id: string) => boolean;
  can: (id: string) => boolean;
  name: (id: string) => string;
  toggle: (id: string) => void;
  /** Take a line off the list that is on screen. It disappears at once, so a message offers it back, in its old place. */
  drop: (id: string) => void;
  /** Put a line first. */
  lift: (id: string) => void;
  /** Back to the list that BARREL starts with. The reader's own can be brought back. */
  reset: () => void;
}


/** The list while it is being saved. Null: the server's list holds. */
const useDraft = create<{ ids: string[] | null }>()(() => ({ ids: null }));
let isSending = false;

/** Save the newest list. Changes that come in the meantime are sent after it, so none is lost and none overtakes another. */
async function send(client: QueryClient) {
  if (isSending) return;
  isSending = true;
  try {
    for (let sent: string[] | null = null, ids = useDraft.getState().ids; ids && ids !== sent; ids = useDraft.getState().ids) {
      await put("/api/watchlist", { ids }, undefined);
      sent = ids;
    }
    await client.invalidateQueries({ queryKey: ["/api/watchlist"] });
    void client.invalidateQueries({ queryKey: ["/api/brief"] });
  } catch (error) {
    toast(`The watchlist was not saved. ${(error as Error).message}`, { bad: true });
  } finally {
    isSending = false;
    useDraft.setState({ ids: null });
  }
}

/**
 * The measures that the reader follows, and the request behind them. The server keeps the list on this computer, so it is
 * still there after a restart. A measure has the id of the server's catalogue, such as "stocks.DISTILLATE.P1".
 */
export function useWatchlist(): [list: Watchlist, query: UseQueryResult<Answer, ApiError>] {
  const at = useApp((a) => a.at), query = useApi("/api/watchlist", { at }), client = useQueryClient(), draft = useDraft((d) => d.ids), { data } = query;
  const list = useMemo(() => {
    const ids = draft ?? data?.rows.map((r) => r.id) ?? [], options = new Map(data?.options.map((o) => [o.id, o])), chosen = new Set(ids), usual = data?.defaults ?? [];
    const save = (next: string[]) => {
      if (data && next.length > data.limit) return toast(`The watchlist holds ${data.limit} lines. Remove one first.`, { bad: true });
      useDraft.setState({ ids: next });
      void send(client);
    };
    /** Read the newest list, also when two clicks come before the screen has drawn again. */
    const now = () => useDraft.getState().ids ?? ids, back = (text: string, old: string[]) => toast(text, { action: { label: "Undo", run: () => save(old) } }), name = (id: string) => options.get(id)?.name ?? id;
    return {
      ids, options,
      rows: ids.flatMap((id) => data?.rows.find((r) => r.id === id) ?? []),
      isSaving: draft !== null,
      isUsual: ids.length === usual.length && ids.every((id, i) => id === usual[i]),
      has: (id: string) => chosen.has(id),
      can: (id: string) => options.has(id),
      name,
      toggle: (id: string) => save(now().includes(id) ? now().filter((x) => x !== id) : [...now(), id]),
      drop: (id: string) => { const old = now(); save(old.filter((x) => x !== id)); back(`${name(id)}: off the watchlist.`, old); },
      lift: (id: string) => save([id, ...now().filter((x) => x !== id)]),
      reset: () => { const old = now(); save(usual); back("The standard list is back.", old); },
    };
  }, [data, draft, client]);
  return [list, query];
}

const words = (list: Watchlist, id: string) => (list.has(id) ? `Stop watching ${list.name(id)}` : `Watch ${list.name(id)}`);

/** A star: full while the measure is on the watchlist. For a button of its own, and inside `watchColumn`. */
export const Star = ({ on }: { on: boolean }) => <span className={cx(s.star, on && s.on)}><Icon name="star" size={13} /></span>;

/** "Watch this", for a panel. Nothing appears for what BARREL cannot follow. */
export function WatchButton({ list, id, label }: { list: Watchlist; id: string; /** What it is, such as "stocks". */ label: string }) {
  if (!list.can(id)) return null;
  const on = list.has(id);
  return <button type="button" className={s.button} aria-pressed={on} data-tip={words(list, id)} onClick={() => list.toggle(id)}><Star on={on} />{label}</button>;
}

/** The way to an order of one's own: an arrow in every row that puts the line first. It shows while the pointer or the cursor is there. */
export const liftColumn = <T,>(list: Watchlist, idOf: (row: T) => string): Column<T> => ({
  id: "lift", header: "Order", head: <span className="sr">Order</span>, about: "Click an arrow to put its line first", width: 24, apart: true, picture: true, value: () => null,
  cell: (r) => list.ids[0] !== idOf(r) && <span className={cx(s.cell, s.lift)} role="img" aria-label={`Put ${list.name(idOf(r))} first`}><Icon name="top" size={13} /></span>,
  tip: (r) => (list.ids[0] === idOf(r) ? undefined : "Put this line first"), canOpen: (r) => list.ids[0] !== idOf(r), onOpen: (r) => list.lift(idOf(r)),
});

/** Find a measure by name and put it on the list. In each group, the product on screen comes first. */
export function WatchAdd({ list, width }: { list: Watchlist; width: number }) {
  const product = useApp((a) => a.product);
  const options = useMemo(() => {
    const free = [...list.options.values()].filter((o) => !list.has(o.id)), groups = [...new Set(free.map((o) => o.group))], rank = (o: WatchOption) => 2 * groups.indexOf(o.group) + Number(o.product !== product);
    return free.sort((a, b) => rank(a) - rank(b)).map((o) => ({ value: o.id, label: o.name, group: o.group, words: `${o.product} ${o.region}` }));
  }, [list, product]);
  return <Combobox label="Add a measure to the watchlist" placeholder="Add a measure" value={null} options={options} width={width} onChange={(id) => { if (id) list.toggle(id); }} />;
}

/** A narrow column of stars for a table. `idOf` gives the id of the measure in a row, or null if a row has none. In the watchlist itself, `isList` offers a line back that was taken off. */
export const watchColumn = <T,>(list: Watchlist, idOf: (row: T) => string | null | undefined, isList = false): Column<T> => {
  const known = (row: T) => { const id = idOf(row); return id && list.can(id) ? id : null; };
  return {
    id: "watch", header: "Watched", head: <span className="sr">Watched</span>, about: "Click a star to put a line on your watchlist, or to take it off", width: 26, apart: true,
    value: (r) => { const id = known(r); return id ? (list.has(id) ? "yes" : "no") : null; },
    cell: (r) => { const id = known(r); return id && <span className={s.cell} role="img" aria-label={words(list, id)}><Star on={list.has(id)} /></span>; },
    tip: (r) => { const id = known(r); return id ? words(list, id) : undefined; },
    canOpen: (r) => known(r) !== null, onOpen: (r) => { const id = known(r); if (id) (isList ? list.drop : list.toggle)(id); },
  };
};
