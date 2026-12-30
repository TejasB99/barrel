import side from "@/app/side.module.css";
import { useApp } from "@/app/store";
import { useWatchlist, WatchButton } from "@/app/watch";
import s from "./overview.module.css";

/** Measures of a region that BARREL can follow, by the first part of their id. Utilization belongs to the refineries, whatever the product. */
const MEASURES: [id: string, label: string, product?: string][] = [
  ["stocks", "Stocks"], ["production", "Production"], ["imports", "Imports"], ["exports", "Exports"], ["demand", "Implied demand"], ["runs", "Refinery inputs"], ["utilization", "Utilization", "CRUDE"], ["tightness", "Tightness"],
];

/** "Watch this" in the panel of a region: one star for each figure that can go on the watchlist. */
export default function RegionSection({ product, region }: { product: string; region: string }) {
  const [list] = useWatchlist(), known = MEASURES.map(([id, label, of]) => ({ id: `${id}.${of ?? product}.${region}`, label })).filter((m) => list.can(m.id));
  if (!known.length) return null;
  return (
    <section className={side.section}>
      <p className={side.title}>Watch this region</p>
      <div className={s.watch}>{known.map((m) => <WatchButton key={m.id} list={list} {...m} />)}</div>
      <p className={side.meaning}>A star puts the figure on your watchlist, which stands on <button type="button" className={s.go} onClick={() => useApp.getState().open("overview", { params: { list: "watch" } })}>the overview</button> and beside the map.</p>
    </section>
  );
}
