import { useMemo } from "react";
import { useIsPublic } from "@/app/meta";
import { useParam } from "@/app/params";
import { Button, DataTable, num, NumberBox, Panel, Segmented, shortDay, TextButton, useSize, withUnit, type Column } from "@/ui";
import { put, toUnit, type Ask, type OwnPrice, type PriceUnit } from "./ask";
import type { Option, Result } from "./data";
import { gapText, priceBasis } from "./facts";
import { theRegion } from "./pattern";
import { Name, ROOM } from "./Ranking";
import s from "./supply.module.css";

const UNITS: { value: PriceUnit; label: string }[] = [{ value: "$/bbl", label: "$/bbl" }, { value: "c/gal", label: "¢/gal" }];

/** Origins whose price nobody publishes, whether or not the reader has typed one. They keep their place here, so a price can be changed or taken back where it was typed. */
export const withoutPublicPrice = (r: Pick<Result, "options" | "needs_price">): Option[] =>
  [...r.options.filter((o) => o.example !== null || (o.kind === "import" && priceBasis(o) !== "Public source")), ...r.needs_price].sort((a, b) => Number(a.problems.length > 0) - Number(b.problems.length > 0) || (b.buy_below?.value ?? 0) - (a.buy_below?.value ?? 0) || (a.trip.value ?? 0) - (b.trip.value ?? 0));

export const useOwnPrice = ({ ask, change }: { ask: Ask; change: (patch: Partial<Ask>) => void }) => ({
  of: (place: string) => ask.own.find((p) => p.place === place),
  set: (place: string, price: OwnPrice | null) => change({ own: put(ask.own, (p) => p.place === place, price) }),
});

interface UnpricedProps { answer: Result; ask: Ask; change: (patch: Partial<Ask>) => void; stale: boolean; picked: string | undefined; onPick: (id: string) => void; onPoint: (id: string | null) => void }

/** What an origin without a public price would have to cost to win. None of these is ranked until the reader gives a price. */
export function Unpriced({ answer: r, ask, change, stale, picked, onPick, onPoint }: UnpricedProps) {
  const [unit, setUnit] = useParam<PriceUnit>("unit", "$/bbl"), rows = useMemo(() => withoutPublicPrice(r), [r]), own = useOwnPrice({ ask, change }), digits = 2, isPublic = useIsPublic(), [measure, { width }] = useSize<HTMLDivElement>(), isNarrow = width < 690, isWide = width > 1000;
  const places = [...new Set(rows.filter((o) => o.example && !o.problems.length).map((o) => o.source_id))], open = places.filter((p) => !own.of(p)), mine = rows.filter((o) => own.of(o.source_id));

  const all = useMemo((): Column<Option>[] => {
    /** On a large screen the figures share the room, so that they do not end up far from the names. */
    const grow = isWide ? 0.35 : undefined, shown = (value: number | null | undefined) => (typeof value === "number" ? toUnit(value, "$/bbl", unit) : null);
    return [
      { id: "source", header: "Origin and route", width: isNarrow ? 150 : isWide ? 320 : 230, grow: 1, value: (o) => `${o.source}, ${o.route}`, cell: (o) => <Name of={o} to={r.destination.name} /> },
      { id: "trip", header: "Trip", width: 50, grow, unit: "$/bbl", hideUnit: true, value: (o) => o.trip.value, about: "Every cost between the origin and the destination, without the barrel itself", tip: (o) => `${withUnit(o.trip.value, "$/bbl")}, from ${num(o.trip_low, "$/bbl")} to ${num(o.trip_high, "$/bbl")}` },
      { id: "below", header: "Wins below", width: 58, grow, unit: "$/bbl", hideUnit: true, value: (o) => o.buy_below?.value, text: (o) => (o.buy_below ? num(o.buy_below.value, "$/bbl") : "n/a"), about: "The highest price at the origin at which this barrel still beats the best other option", tip: (o) => o.what_changes },
      { id: "gulf", header: isPublic ? "vs US average" : "vs Gulf Coast", width: 66, grow, unit: "$/bbl", hideUnit: true, value: (o) => o.buy_below_gulf?.value, text: (o) => (o.buy_below_gulf ? gapText(o.buy_below_gulf.value) : "n/a"), about: isPublic ? "That price against EIA's average wholesale price in the United States this month" : "That price against the published price on the Gulf Coast" },
      { id: "lands", header: "Lands", width: 52, grow, value: (o) => o.timing.arrive, text: (o) => (o.timing.arrive ? shortDay(o.timing.arrive) : "n/a"), tone: (o) => (o.timing.status === "late" ? "low" : undefined), flag: (o) => o.timing.status === "at_risk", tip: (o) => o.timing.text },
      { id: "room", header: "Room", unit: "kb", width: 58, grow, value: (o) => o.volume.spare.value, digits: 0, tone: (o) => (o.volume.status === "none" ? "low" : undefined), flag: (o) => o.volume.status === "part", tip: (o) => o.volume.text, about: ROOM },
      { id: "example", header: "Example", width: 86, grow, unit, hideUnit: true, value: (o) => shown(o.example?.price.value), about: `A hypothetical price to start from, not an offer: ${isPublic ? "EIA's average wholesale price in the United States this month" : "the Gulf Coast price, or the Los Angeles price for a port on the West Coast"}, less fuel credits for a foreign barrel`, tip: (o) => o.example?.text,
        cell: (o) => o.example && <span className={s.example}>{num(shown(o.example.price.value), unit, digits)}{own.of(o.source_id) && "example" in own.of(o.source_id)! ? <i>used</i> : <TextButton aria-label={`Use the example price for ${o.source}`} onClick={() => own.set(o.source_id, { place: o.source_id, example: true })}>Use</TextButton>}</span> },
      { id: "price", header: "Your price", width: 82, unit, hideUnit: true, pin: "right", value: (o) => shown(o.origin_price.value),
        cell: (o) => {
          const price = own.of(o.source_id), value = shown(o.origin_price.value ?? (price && "value" in price ? toUnit(price.value, price.unit, "$/bbl") : null));
          return <NumberBox small label={`Your price in ${o.source}, ${unit}`} value={value === null ? null : Number(value.toFixed(digits))} digits={digits} changed={!!price} placeholder="none" min={0.01} max={unit === "$/bbl" ? 1000 : 2380} step={unit === "$/bbl" ? 0.5 : 1} width={54}
            onChange={(v) => own.set(o.source_id, v === null ? null : { place: o.source_id, value: v, unit })} />;
        } },
    ];
  }, [r, unit, ask, isPublic, isNarrow, isWide]);
  const columns = useMemo(() => (isNarrow ? all.filter((c) => c.id !== "gulf") : all), [all, isNarrow]);

  return (
    <Panel title="Needs your price" unit="$/bbl" classes="SCENARIO" stale={stale} note={mine.length ? "Your own and example prices are ranked above" : isPublic ? "Not ranked: this edition has no price at these origins" : "Not ranked: nobody publishes a price at these origins"} footer={<Uncovered of={r} />}
      tools={<>
        {mine.length > 0 && <Button small quiet icon="reset" onClick={() => change({ own: ask.own.filter((p) => !rows.some((o) => o.source_id === p.place)) })}>Clear prices</Button>}
        {open.length > 0 && <Button small data-tip="Rank every origin that can do the job at its hypothetical price" onClick={() => change({ own: [...ask.own, ...open.map((place) => ({ place, example: true as const }))] })}>Use all examples</Button>}
        <Segmented small label="Unit of your prices" value={unit} onChange={setUnit} options={UNITS} />
      </>}>
      <div ref={measure} className={s.table}>
        {width > 0 && <DataTable label={`Origins without a public price, ${r.grade.name} to ${r.destination.name}`} columns={columns} fileColumns={all} rows={rows} rowKey={(o) => o.id} sortable wrapHead selected={picked ?? null} onSelect={(o) => onPick(o.id)} onHover={(o) => onPoint(o?.id ?? null)}
          weight={(o) => (o.problems.length ? "quiet" : undefined)} rowTip={(o) => [`${o.source}, ${o.route}`, ...o.problems].join("\n")} empty={`Every origin that BARREL can cost for ${r.destination.name} has a public price.`} />}
      </div>
    </Panel>
  );
}

/** Origins that do supply the region, but for which no trip to this place is on file. */
function Uncovered({ of: { not_covered: all, destination } }: { of: Result }) {
  if (!all.length) return null;
  return <span>Also supplied {theRegion(destination.region_name)} in the last 12 months, but BARREL has no cost for a trip to {destination.name}: {all.map((x) => `${x.name} ${num(x.average_12m.value, "kb/d")}`).join(", ")} kb/d.</span>;
}
