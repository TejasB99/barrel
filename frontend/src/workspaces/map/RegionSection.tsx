import { useState } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import side from "@/app/side.module.css";
import { useApp } from "@/app/store";
import { ClassTag, cx, Delta, dimmed, ErrorNote, month, num, Num, Skeleton, TextButton } from "@/ui";

/** A list up to this length is shown whole. A longer one starts with its largest states. */
const WHOLE = 8, FIRST = 6;

/** What EIA publishes by state: stocks at the end of a month, and demand once a year. */
export default function RegionSection(of: { product: string; region: string }) {
  return <><Stocks {...of} /><Demand {...of} /></>;
}

/** EIA's yearly estimates of demand by state cover these products. */
const USED = ["GASOLINE", "DISTILLATE", "JET", "RESID", "PROPANE", "BIODIESEL", "RENEWABLE_DIESEL"];

/** The states of the region that use the most. */
function Demand({ product, region }: { product: string; region: string }) {
  const at = useApp((a) => a.at), vocab = useVocab(), [all, setAll] = useState(false), has = USED.includes(product);
  const query = useApi("/api/map/demand", { product, at }, { enabled: has }), shown = useLabel(query, product), { data, error } = query;
  if (!has || error?.status === 404) return null;
  if (error) return <section className={side.section}><ErrorNote inline error={error} title="The demand by state could not be loaded" onRetry={() => void query.refetch()} /></section>;
  const inside = data?.states.filter((x) => region === "US" || x.region === region || vocab.region(x.region)?.parent === region) ?? [];
  if (!data || !inside.length) return null;
  const rows = all || inside.length <= WHOLE ? inside : inside.slice(0, FIRST);
  return (
    <section className={cx(side.section, dimmed(query.isPlaceholderData))}>
      <table className={side.lines}>
        <thead><tr><th>{vocab.product(shown)?.short ?? shown} demand by state, {data.year} <ClassTag of={data.data_class} /></th><th>Demand</th><th></th><th data-tip="Share of the demand of all states">Share, %</th></tr></thead>
        <tbody>{rows.map((x) => <tr key={x.id}><td>{x.name}</td><td>{num(x.kbd, data.unit)}</td><td className={side.unit}>{data.unit}</td><td>{num(x.share_pct, "%")}</td></tr>)}</tbody>
      </table>
      {inside.length > WHOLE && <p style={{ marginTop: 6 }}><TextButton onClick={() => setAll(!all)}>{all ? `Show the ${FIRST} largest` : `Show all ${inside.length} states`}</TextButton></p>}
      <p className={side.meaning}>{data.note} Source: {data.source}.</p>
    </section>
  );
}

/** Month-end stocks in each state of the region, with Alaska and Hawaii. EIA publishes nothing finer than a region by week. */
function Stocks({ product, region }: { product: string; region: string }) {
  const at = useApp((a) => a.at), vocab = useVocab(), [all, setAll] = useState(false), has = !!vocab.product(product)?.state_stocks;
  const query = useApi("/api/map/states", { product, at }, { enabled: has }), shown = useLabel(query, product), { data, error } = query;
  if (!has || error?.status === 404) return null;                       // no such figures for this product, or none yet at this date
  if (error) return <section className={side.section}><ErrorNote inline error={error} title="The stocks by state could not be loaded" onRetry={() => void query.refetch()} /></section>;
  if (!data) return <section className={side.section}><Skeleton rows={4} /></section>;
  const inside = data.states.filter((x) => region === "US" || x.region === region || vocab.region(x.region)?.parent === region);
  if (!inside.length) return null;
  const rows = all || inside.length <= WHOLE ? inside : inside.slice(0, FIRST);
  return (
    <section className={cx(side.section, dimmed(query.isPlaceholderData))}>
      <table className={side.lines}>
        <thead><tr><th>{vocab.product(shown)?.short ?? shown} by state, {month(data.period)}</th><th>Stocks</th><th></th><th data-tip="Distance from the average of the same month in the last five years">5-yr avg, %</th></tr></thead>
        <tbody>{rows.map((x) => <tr key={x.id}><td>{x.name}</td><td><Num of={x.stock} /></td><td className={side.unit}>{x.stock.unit}</td><td><Delta value={x.stock.deviation_pct} unit="%" /></td></tr>)}</tbody>
      </table>
      {inside.length > WHOLE && <p style={{ marginTop: 6 }}><TextButton onClick={() => setAll(!all)}>{all ? `Show the ${FIRST} largest` : `Show all ${inside.length} states`}</TextButton></p>}
      <p className={side.meaning}>{data.note}</p>
    </section>
  );
}
