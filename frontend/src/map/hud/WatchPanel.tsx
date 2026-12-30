import { hasScreen, useFollow } from "@/app/links";
import { useApp } from "@/app/store";
import { Star, useWatchlist, WatchAdd } from "@/app/watch";
import { cx, day, Delta, dimmed, ErrorNote, Num, scoreDigits, shortDay, Skeleton } from "@/ui";
import { isRegion } from "../flat/regions";
import s from "./watch.module.css";

/** The reader's watchlist beside the map: the latest value, the change on the week, and the way to each figure. */
export function WatchPanel() {
  const [list, query] = useWatchlist(), follow = useFollow(), { hover } = useApp.getState(), { data } = query;
  if (query.error) return <ErrorNote error={query.error} title="The watchlist could not be loaded" onRetry={() => void query.refetch()} />;
  if (!data) return <Skeleton rows={8} />;
  return (
    <div className={cx(s.watch, dimmed(query.isPlaceholderData))}>
      <div className={s.add}><WatchAdd list={list} width={236} /></div>
      <ul>
        {list.rows.map((r) => (
          <li key={r.id} onPointerEnter={() => hover(isRegion(r.region) ? r.region : null)} onPointerLeave={() => hover(null)}>
            {hasScreen(r.link.workspace) ? <button type="button" className={s.name} data-tip={r.sentence ?? r.link.label} onClick={() => follow(r.link)}>{r.name}</button> : <span className={s.name}>{r.name}</span>}
            <button type="button" className={s.star} aria-label={`Stop watching ${r.name}`} data-tip="Take it off the list" onClick={() => list.drop(r.id)}><Star on /></button>
            <p><Num of={r.value} digits={scoreDigits(r.unit)} missing={r.reason ?? undefined} showUnit />{r.change && <Delta value={r.change.value} unit={r.unit} digits={scoreDigits(r.unit)} tip={`Change on the week${r.date ? `, to ${day(r.date)}` : ""}`} />}{r.date && r.date !== data.week && <small>{shortDay(r.date)}</small>}</p>
          </li>
        ))}
      </ul>
      {!list.rows.length && <p className={s.none}>{data.note ?? "Nothing is on the list yet."}</p>}
      <p className={s.foot}>Change on the week. EIA, week to {day(data.week)}{list.rows.some((r) => /^(price|spread)\./.test(r.id)) && ", and spot prices with their own date"}.</p>
    </div>
  );
}
