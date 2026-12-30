import type { ComponentType } from "react";
import type { Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { Button, ClassTag, day, Delta, Empty, inSentence, Loaded, month, num, Num, ordinal, TextButton, withUnit } from "@/ui";
import { Boundary } from "./Boundary";
import { inPlace, useVocab } from "./meta";
import { RefChart } from "./RefChart";
import { WORKSPACES } from "./registry";
import { useApp } from "./store";
import s from "./side.module.css";

type Region = Schema<"RegionSummary">;
type Seasonal = Schema<"Seasonal">;

/** Another workspace adds a section, such as tightness, with a default export in `src/workspaces/<name>/RegionSection.tsx`. With `export const first = true` it stands before the published figures. */
const EXTRA = Object.entries(import.meta.glob<{ default: ComponentType<{ product: string; region: string }>; first?: boolean }>("../workspaces/*/RegionSection.tsx", { eager: true })).map(([path, m]) => ({ path, View: m.default, isFirst: !!m.first }));

/** What matters about one region for the product on screen. */
export default function RegionPanel() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), at = useApp((a) => a.at), vocab = useVocab();
  const query = useApi("/api/regions", { product, at }), shown = useLabel(query, product);
  return (
    <Loaded query={query} rows={14} className={s.whole}>
      {(data) => {
        const here = data.regions.find((r) => r.id === region), place = vocab.region(region), name = vocab.product(shown)?.name ?? shown;
        if (!here?.stocks && !here?.product_supplied) return <Empty title="No figures at this level">BARREL has no figures for {inSentence(name)} {place ? inPlace(place) : `in ${region}`}.</Empty>;
        const extra = (isFirst: boolean) => EXTRA.filter((x) => x.isFirst === isFirst).map(({ path, View }) => <Boundary key={path} inline title="This section stopped working" reset={`${product} ${region}`}><View product={product} region={region} /></Boundary>);
        const inside = vocab.regions.filter((r) => r.parent === region).flatMap((r) => data.regions.find((x) => x.id === r.id) ?? []);
        return (
          <>
            {extra(true)}
            <Stocks of={here} product={name} />
            {here.stocks?.ref && <RefChart source={here.stocks.ref} />}
            <Measures title={`Week ending ${day(data.weekly_period)}`} rows={[
              [shown === "CRUDE" ? "Refinery inputs" : "Refinery production", here.production], ["Imports", here.imports], ["Refinery utilization, whole region", here.utilization],
            ]} />
            <Measures title={month(data.monthly_period)} note={here.gulf_receipts?.note} rows={[
              ["Implied demand", here.product_supplied], ["Net receipts from other regions", here.net_receipts], ["Arrived by water from the Gulf Coast", here.gulf_receipts], ["Exports", here.exports], ["Days of supply", here.days_supply], ["Days of cover, all outflow", here.days_cover],
            ]} />
            <Reliance of={here} product={shown} />
            {extra(false)}
            {inside.length > 0 && <Inside of={inside} />}
            <Links />
          </>
        );
      }}
    </Loaded>
  );
}

function Stocks({ of, product }: { of: Region; product: string }) {
  const x = of.stocks;
  if (!x) return null;
  const share = x.deviation_pct, streak = x.streak ?? 0;
  return (
    <section className={s.section}>
      <p className={s.title}>{product}, ending stocks</p>
      <div className={s.lead}><Num of={x} /><small>MMbbl</small><ClassTag of={x.data_class} /><small className={s.when}>{x.period && day(x.period)}</small></div>
      {typeof share === "number" && (
        <p className={s.says}>
          Stocks are {Math.abs(share) < 0.5 ? "in line with" : `${num(Math.abs(share), "%", 0)}% ${share < 0 ? "below" : "above"}`} the {x.years === 5 ? "five" : x.years}-year average
          {typeof x.percentile === "number" && `, at the ${ordinal(x.percentile)} percentile for the time of year`}.
          {Math.abs(streak) > 1 && ` They have ${streak < 0 ? "fallen" : "risen"} for ${Math.abs(streak)} weeks in a row.`}
        </p>
      )}
      <table className={s.lines} style={{ marginTop: 8 }}><tbody>
        <Change label="Change on the week" value={x.change} unit={x.unit} /><Change label="Change over four weeks" value={x.change_4} unit={x.unit} />
        <Change label="Change on the year" value={x.yoy} unit={x.unit} /><Change label="Against the five-year average" value={x.deviation} unit={x.unit} />
      </tbody></table>
    </section>
  );
}
const Change = ({ label, value, unit }: { label: string; value: number | null | undefined; unit: string }) => <tr><td>{label}</td><td><Delta value={value} unit={unit} /></td><td className={s.unit}>{unit}</td></tr>;

/** `note` is one that must be read with the figures, so it stands under them and not only in a tooltip. */
function Measures({ title, rows, note }: { title: string; rows: [string, Seasonal | null][]; note?: string | null }) {
  const known = rows.filter((r): r is [string, Seasonal] => !!r[1]);
  if (!known.length) return null;
  return (
    <section className={s.section}>
      <table className={s.lines}>
        <thead><tr><th>{title}</th><th></th><th></th><th data-tip="Distance from the average of the same period in the last five years">5-yr avg</th></tr></thead>
        <tbody>{known.map(([label, q]) => <tr key={label}><td data-tip={(q.note !== note && q.note) || undefined}>{label}</td><td><Num of={q} /></td><td className={s.unit}>{q.unit}</td><td><Delta value={q.deviation} unit={q.unit} /></td></tr>)}</tbody>
      </table>
      {note && <p className={s.meaning}>{note}</p>}
    </section>
  );
}

/** Where the region's supply comes from, as shares of the monthly balance. */
function Reliance({ of, product }: { of: Region; product: string }) {
  const own = product === "CRUDE" ? "Own field production covers" : "Own refinery production covers", of_ = product === "CRUDE" ? "of refinery inputs" : "of implied demand";
  const rows: [string, number | null, string][] = [
    [own, of.production_cover, of_], ["Other regions send", of.receipts_share, "of supply"], ["Imports bring", of.import_share, "of supply"], ["Shipments to other regions equal", of.shipments_share, "of supply"],
  ];
  const known = rows.filter((r) => r[1] !== null);
  if (!known.length) return null;
  return <section className={s.section}><h3>Where supply comes from</h3><table className={s.lines}><tbody>{known.map(([a, value, b]) => <tr key={a}><td>{a}</td><td>{withUnit(value, "%")}</td><td className={s.unit}>{b}</td></tr>)}</tbody></table></section>;
}

function Inside({ of }: { of: Region[] }) {
  const { selectRegion, hover } = useApp.getState();
  return (
    <section className={s.section}>
      <table className={s.lines}>
        <thead><tr><th>Inside this region</th><th>Stocks</th><th></th><th data-tip="Distance from the average of the same week in the last five years">5-yr avg, %</th></tr></thead>
        <tbody>{of.map((r) => (
          <tr key={r.id} onPointerEnter={() => hover(r.id)} onPointerLeave={() => hover(null)}>
            <td><TextButton onClick={() => selectRegion(r.id)}>{r.short}</TextButton></td><td><Num of={r.stocks} /></td><td className={s.unit}>MMbbl</td><td><Delta value={r.stocks?.deviation_pct} unit="%" /></td>
          </tr>
        ))}</tbody>
      </table>
    </section>
  );
}

/** Screens that show more about the same region. */
function Links() {
  const current = useApp((a) => a.workspace), others = WORKSPACES.filter((w) => w.id !== current && ["balance", "inventories", "flows"].includes(w.id));
  return others.length ? <section className={`${s.section} ${s.links}`}>{others.map((w) => <Button key={w.id} onClick={() => useApp.getState().open(w.id)}>{w.label}</Button>)}</section> : null;
}
