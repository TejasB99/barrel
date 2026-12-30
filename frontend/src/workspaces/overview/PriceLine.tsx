import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { hasScreen } from "@/app/links";
import { useIsPublic } from "@/app/meta";
import { useApp } from "@/app/store";
import { cx, day, Delta, dimmed, month, Num, See, shortDay, TextButton } from "@/ui";
import s from "./overview.module.css";

/** The prices that move a physical trade, in the order a desk reads them. Each group has one unit. */
const GROUPS: { unit: string; prices: [id: string, name: string][] }[] = [
  { unit: "$/bbl", prices: [["WTI", "WTI"], ["BRENT", "Brent"]] },
  { unit: "$/gal", prices: [["ULSD_NYH", "NYH ULSD"], ["ULSD_USGC", "USGC ULSD"], ["GASOLINE_NYH", "NYH gasoline"], ["GASOLINE_USGC", "USGC gasoline"]] },
  { unit: "$/bbl", prices: [["CRACK_321_USGC_WTI", "USGC 3-2-1"]] },
];

/** What stands here in the public edition, which has no spot prices: averages for the country. Each one is in a table of the board. */
const AVERAGES: { what: string; prices: [table: string, id: string, name: string][] }[] = [
  { what: "US wholesale", prices: [["wholesale", "CRUDE", "Crude"], ["wholesale", "GASOLINE", "Gasoline"], ["wholesale", "ULSD", "Diesel"], ["wholesale", "JET", "Jet fuel"]] },
  { what: "At the pump", prices: [["regular", "US", "Regular"], ["diesel", "US", "Diesel"]] },
];

/** One line of spot prices with the change on the day. A name opens the price, and a figure its source. */
export function PriceLine() {
  const at = useApp((a) => a.at), isPublic = useIsPublic(), board = useApi("/api/prices/board", { at }), spreads = useApi("/api/prices/spreads", { at }, { enabled: !isPublic }), failed = [board, spreads].find((q) => q.error);
  if (failed?.error) {
    const { status = 0, message } = failed.error, isLasting = status >= 400 && status < 500;
    return <footer className={s.prices} role="group" aria-label="Spot prices"><p className={isLasting ? s.none : s.failed} role={isLasting ? undefined : "alert"}>{isLasting ? <>{message}<See at={failed.error.see} /></> : <>Prices could not be loaded. {message} <TextButton onClick={() => void failed.refetch()}>Try again</TextButton></>}</p></footer>;
  }
  if (board.data?.missing) return <Averages board={board.data} missing={board.data.missing} stale={board.isPlaceholderData} />;
  const rows = new Map([board.data, spreads.data].flatMap((d) => d?.groups.flatMap((g) => g.rows) ?? []).map((r) => [r.id, r])), opens = hasScreen("prices"), isThere = !!board.data && !!spreads.data;
  return (
    <footer className={cx(s.prices, dimmed(board.isPlaceholderData || spreads.isPlaceholderData))} role="group" aria-label="Spot prices" aria-busy={!isThere || undefined}>
      <span className={s.when} data-tip={board.data && `Spot prices from EIA, ${day(board.data.at)}. Changes are over one trading day.`}>{board.data ? `Spot, ${shortDay(board.data.at)}` : "Spot"}</span>
      {GROUPS.map(({ unit, prices }, i) => (
        <div key={i} className={s.group}>
          {prices.map(([id, name]) => {
            const r = rows.get(id);
            return (
              <span key={id} className={s.price}>
                {opens ? <TextButton data-tip={r?.formula ?? r?.name} onClick={() => useApp.getState().open("prices", { params: { row: id } })}>{name}</TextButton> : name}
                {r ? <><Num value={r.value} unit={unit} lineage={r.ref} /><Delta value={r.change} unit={unit} tip={`Change on the day${r.previous === null ? "" : ", from the trading day before"}`} /></> : isThere ? <Num value={null} missing="There is no public price for this date." /> : <span className={s.wait} />}
              </span>
            );
          })}
          <small>{unit}</small>
        </div>
      ))}
    </footer>
  );
}

type Board = Schema<"PriceBoardResponse">;
/** The same line from EIA's own averages, each with its change on the month or the week. The words say why these are no spot prices. */
function Averages({ board, missing, stale }: { board: Board; missing: NonNullable<Board["missing"]>; stale: boolean }) {
  const opens = hasScreen("prices");
  return (
    <footer className={cx(s.prices, dimmed(stale))} role="group" aria-label="Average prices in the United States">
      {AVERAGES.map(({ what, prices }) => {
        const found = prices.flatMap(([table, id, name]) => { const t = board.context.find((x) => x.id === table), r = t?.rows.find((x) => x.id === id); return t && r ? [{ t, r, name }] : []; }), first = found[0]?.t;
        if (!first) return null;
        const monthly = first.freq === "M", open = (t: typeof first, id: string) => () => useApp.getState().open("prices", { params: monthly ? { row: id } : { below: t.id } });
        return (
          <div key={what} className={s.group}>
            <span className={s.when} data-tip={`${monthly ? "EIA's averages for the whole country and the whole month." : "Average prices at filling stations, with taxes."} Changes are over one ${monthly ? "month" : "week"}. ${missing.text}`}>{what}, {monthly ? month(first.period) : shortDay(first.period)}</span>
            {found.map(({ t, r, name }) => (
              <span key={name} className={s.price}>
                {opens ? <TextButton data-tip={monthly ? r.name : t.name} onClick={open(t, r.id)}>{name}</TextButton> : name}
                <Num value={r.season.value} unit={t.unit} lineage={r.season.ref} /><Delta value={r.season.change} unit={t.unit} tip={`Change from the ${monthly ? "month" : "week"} before`} />
              </span>
            ))}
            <small>{first.unit}</small>
          </div>
        );
      })}
      <span className={s.elsewhere}><See at={missing.see} /></span>
    </footer>
  );
}
