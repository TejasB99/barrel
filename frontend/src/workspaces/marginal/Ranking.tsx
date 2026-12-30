import { useMemo } from "react";
import { useIsPublic } from "@/app/meta";
import { cx, DataTable, num, Num, Panel, shortDay, useSize, withUnit, type Column } from "@/ui";
import { Axis, Bar, BarKey } from "./Bars";
import type { Option, Result } from "./data";
import { CONFIDENCE, gapText, isExample, isOwn, isRanked, landedCalculation, scaleFor, shortRoute, SPEC } from "./facts";
import s from "./supply.module.css";

interface RankingProps { answer: Result; stale: boolean; picked: string | undefined; onPick: (id: string) => void; onPoint: (id: string | null) => void }

/** Every option with a price, cheapest first. Options that cannot do the job follow without a rank, and say why. */
export function Ranking({ answer: r, stale, picked, onPick, onPoint }: RankingProps) {
  const isPublic = useIsPublic(), [measure, { width }] = useSize<HTMLDivElement>(), { options, local, supply } = r, isNarrow = width < 640, scale = useMemo(() => scaleFor(r, isNarrow ? 2 : 5), [r, isNarrow]), here = local?.price.value ?? null, best = options.find(isRanked);
  const takes = useMemo(() => new Map(supply.steps.map((x) => [x.option, x.volume_kb])), [supply]), isSplit = supply.steps.length > 1 || (supply.steps.length > 0 && supply.short_kb > 0.5);
  const isChecked = options.some((o) => o.specification.status !== "not_checked"), to = r.destination.name;
  /** Where one option cannot fill the volume, the next barrel is the last one used and not the cheapest. */
  const last = supply.steps.length > 1 ? options.find((o) => o.id === supply.marginal_option) : undefined, lead = last ?? best, words = best && !r.caveats.includes(supply.text) ? [supply.text, ...r.caveats] : r.caveats;

  const all = useMemo((): Column<Option>[] => [
    { id: "source", header: "Origin and route", width: isNarrow ? (isSplit || isChecked ? 140 : 196) : isChecked ? 204 : isSplit ? 236 : 270, grow: 1, value: (o) => `${o.source}, ${o.route}`, cell: (o) => <Name of={o} to={to} marginal={isSplit && supply.marginal_option === o.id} /> },
    { id: "landed", header: "Landed", width: 56, value: (o) => o.landed.value, unit: "$/bbl", hideUnit: true, lineage: (o) => () => landedCalculation(o, r.sources) },
    ...(best ? [{ id: "gap", header: "Above best", width: 56, value: (o: Option) => o.to_best?.value, text: (o: Option) => (o === best || !isRanked(o) ? "" : gapText(o.to_best?.value)), unit: "$/bbl", hideUnit: true, about: "Landed cost above the cheapest option that can do the job" } satisfies Column<Option>] : []),
    ...(scale && best ? [{
      id: "build", header: "Price at the origin", unit: "$/bbl", head: <Axis scale={scale} />, width: isNarrow ? 90 : 118, grow: isNarrow ? 1 : 2.4, align: "left" as const, value: (o: Option) => o.origin_price.value,
      cell: (o: Option) => (isRanked(o) ? <Bar option={o} scale={scale} here={here} /> : <Why of={o} />),
    } satisfies Column<Option>] : options.length ? [{ id: "why", header: "Why it is not ranked", width: 180, grow: 2.4, align: "left" as const, value: (o: Option) => o.problems.join(" "), cell: (o: Option) => <Why of={o} /> } satisfies Column<Option>] : []),
    { id: "lands", header: "Lands", width: 52, value: (o) => o.timing.arrive, text: (o) => (o.timing.arrive ? shortDay(o.timing.arrive) : "n/a"), tip: (o) => o.timing.text },
    { id: "spare", header: "Days to spare", unit: "days", hideUnit: true, width: 58, value: (o) => o.timing.spare_days, digits: 0, tone: (o) => (o.timing.status === "late" ? "low" : undefined), flag: (o) => o.timing.status === "at_risk", tip: (o) => o.timing.text, about: "Days between the likely arrival and the day you need the barrels. A corner mark means that the late date misses it." },
    ...(isSplit ? [{ id: "takes", header: "Used", unit: "kb", width: 54, value: (o: Option) => takes.get(o.id), text: (o: Option) => (takes.has(o.id) ? num(takes.get(o.id), "kb") : ""), about: "How the volume is filled, from the cheapest option up" } satisfies Column<Option>] : []),
    { id: "room", header: "Room", unit: "kb", width: 56, value: (o) => o.volume.spare.value, digits: 0, tone: (o) => (o.volume.status === "none" ? "low" : undefined), flag: (o) => o.volume.status === "part", tip: (o) => o.volume.text, about: ROOM },
    ...(isChecked ? [{ id: "spec", header: "Grade", width: isNarrow ? 70 : 76, align: "left", value: (o: Option) => SPEC[o.specification.status], tone: (o: Option) => (o.specification.status === "failed" ? "low" as const : undefined), tip: (o: Option) => o.specification.text } satisfies Column<Option>] : []),
    { id: "confidence", header: "Confidence", width: 74, align: "left", value: (o) => CONFIDENCE[o.confidence.level], rank: (o) => ["low", "medium", "high"].indexOf(o.confidence.level), tip: (o) => o.confidence.reasons.join(" ") },
  ], [r, scale, here, best, takes, isSplit, isChecked, to, supply, isNarrow]);
  /** The file gets every column, also those for which the table has no room. */
  const columns = useMemo(() => all.filter((c) => (c.id === "gap" ? width >= 700 : c.id !== "room" || !isNarrow)), [all, width, isNarrow]);

  const price = local && `${local.is_here ? (options.some((o) => o.versus_local.note) ? "Price here, for another grade" : "Price here") : local.price.note ?? "Nearest price"}, ${withUnit(local.price.value, "$/bbl")}`;
  return (
    <Panel className={s.whole} title={`Landed cost in ${r.destination.name}`} unit="$/bbl" classes="SCENARIO" stale={stale} note={`${r.grade.name}, ${num(r.volume_kb, "kb")} kb${isChecked || !options.length ? "" : ". Grade not checked."}`} source={`${publishers(r)}. Costs collected on ${shortDay(r.costs_as_of)}`} date={r.prices_as_of ? `Prices of ${shortDay(r.prices_as_of)}` : undefined}
      footer={<div className={s.notes}>{[...r.notes, r.statement].map((n) => <span key={n}>{n}</span>)}</div>}>
      <div className={s.answer}>
        {lead && (
          <div className={s.lead}>
            <Num lead value={lead.landed.value} unit="$/bbl" showUnit lineage={() => landedCalculation(lead, r.sources)} />
            <span>{withUnit(lead.landed_cents, "c/gal")}</span>
            {last && <><span className={s.what}>the marginal barrel</span><span>average {num(supply.average_cost.value, "$/bbl")}</span></>}
          </div>
        )}
        <div className={s.words}>
          <p>{r.answer}</p>
          {words.length > 0 && <ul>{words.map((w) => <li key={w}>{w}</li>)}</ul>}
        </div>
      </div>
      {best && <BarKey options={options} price={price} />}
      <div ref={measure} className={s.table}>
        {width > 0 && <DataTable label={`Options with a price, ${r.grade.name} to ${r.destination.name}`} columns={columns} fileColumns={all} rows={options} rowKey={(o) => o.id} sortable wrapHead selected={picked ?? null} onSelect={(o) => onPick(o.id)} onHover={(o) => onPoint(o?.id ?? null)}
          weight={(o) => (isRanked(o) ? undefined : "quiet")} rowTip={(o) => `${o.source}, ${o.route}`} empty={isPublic ? "Nothing is ranked yet. Type a price for an origin below, or use the example beside it." : "No origin with a public price can supply this place. Type your own price below."} />}
      </div>
    </Panel>
  );
}

/** What the volumes are, for both tables. */
export const ROOM = "How much more this route has carried before, over your lifting period. History, not an offer. A corner mark means that it is less than your volume.";

/** What keeps an option out of the ranking, in the place of its bar. */
const Why = ({ of: { problems } }: { of: Option }) => <span className={s.why} data-tip-cut={problems.join(" ")}>{problems.join(" ")}</span>;

/** EIA publishes the prices. The costs come from many documents, which the lines of each option name. */
const publishers = (r: Result) => (r.options.some((o) => o.origin_price.ref) || r.local ? "EIA for prices and volumes, public tariffs and freight studies for costs" : "public tariffs and freight studies");

/** Where the barrel is bought and how it travels, with a mark if its price is not a published one. */
export function Name({ of: o, to, marginal }: { of: Option; /** The destination, which the title names already. */ to: string; marginal?: boolean }) {
  return (
    <span className={s.name}>
      {o.rank !== null && <i className={s.rank}>{o.rank}</i>}
      <span className={s.source}>{o.source}</span><span className={s.route}>{shortRoute(o.route, to)}</span>
      {marginal && <i className={s.tag} data-tip="The last option needed to cover your volume">marginal</i>}
      {(isExample(o) || isOwn(o)) && <i className={cx(s.tag, s.made)} data-tip={isExample(o) ? "The price at the origin is a hypothetical example. Nobody offered it." : "The price at the origin is the one that you typed."}>{isExample(o) ? "example" : "your price"}</i>}
    </span>
  );
}
