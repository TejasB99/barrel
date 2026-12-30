import type { UseQueryResult } from "@tanstack/react-query";
import { useMemo, type ReactNode } from "react";
import type { ApiError, Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { shownPeriod, stepPeriod } from "@/app/periods";
import { useApp, type Calculation, type Freq } from "@/app/store";
import { LineChart } from "@/charts";
import { atStart, ClassTag, cx, delta, Delta, ErrorNote, Num, num, ordinal, Panel, period, shortPeriod, Skeleton, TextButton, usePanelData, useSize, type PanelData } from "@/ui";
import { signClass } from "@/ui/figures";
import { SPAN, windowEnd, type Choose, type Names, type Query, type Reading } from "./data";
import { againstAverage, changeOver, cushing, direction, movedNormal, noChange, noun, rangeOf, restatement, span, spell, standing, untilLow, withoutReserve, withReserve, yearsIn } from "./facts";
import s from "./inventories.module.css";

interface Props { query: Query; names: Names; latest: string; reading: UseQueryResult<Reading, ApiError>; onYears: (years: string) => void; onDate: Choose }

const FEW = "There are too few earlier years to compare with.";

/** The figures behind the lead chart: how far from normal, whether that is changing, and how much to trust it. */
export function ReadingPanel({ query, names, latest, reading, onYears, onDate }: Props) {
  const held = useLabel(reading, { names, years: query.years }), r = reading.data, [box, all] = useSize<HTMLDivElement>(), [rest, room] = useSize<HTMLDivElement>();
  return (
    <Panel title="Stocks against normal" classes={r && [...new Set<Schema<"DataClass">>([r.stocks.data_class, "DERIVED"])]} note={`${held.names.place}${r?.key.includes("commercial") ? ", without the SPR" : r?.without_reserve ? ", with the SPR" : ""}`} stale={reading.isPlaceholderData} source="EIA" date={r && period(r.at, r.freq)}>
      {reading.error ? <ErrorNote error={reading.error} onRetry={() => void reading.refetch()} /> : !r ? <Skeleton rows={12} /> : (
        <div ref={box} className={cx(s.reading, "fades", all.width >= 900 && s.open, restatement(r, held.years) && (movedNormal(r) || r.with_reserve || r.without_reserve) && s.tight)}>
          <div className={s.figures}><Content r={r} names={held.names} years={held.years} onYears={onYears} /></div>
          {/* Only a tall window has room for the way here. In full screen it stands beside the figures. */}
          <div ref={rest} className={s.trend}>{room.height >= 100 && <Trend query={query} names={names} latest={latest} onDate={onDate} />}</div>
        </div>
      )}
    </Panel>
  );
}

function Content({ r, names, years, onYears }: { r: Reading; names: Names; years: number; onYears: Props["onYears"] }) {
  const { stocks, days_of_supply: days, meanings } = r, unit = stocks.unit, moved = movedNormal(r), rest = withoutReserve(r, years), whole = withReserve(r, years), hub = cushing(r), step = restatement(r, years), normal = `${spell(yearsIn(r, years))}-year`, recent = r.levels[1]?.periods ?? 1;
  const why = (periods: number) => noChange(r.restated, stepPeriod(r.at, r.freq as Freq, -periods), r.at, r.freq);
  const change = `This ${noun(r.freq)}'s change`;
  // Days of supply are often monthly on a weekly screen, or a few months behind. Then the month stands beside the name.
  const daysOf = days?.period && days.period !== r.at ? `Days of supply, ${shortPeriod(days.period, r.days_of_supply_freq!)}` : "Days of supply";
  usePanelData(useMemo(() => sheet(r, names, years), [r, names, years]));
  return (
    <>
      <p className={s.lead}><Num of={stocks} lead showUnit /><ClassTag of={stocks.data_class} />
        {typeof stocks.deviation_pct === "number" && <span><Worked value={stocks.deviation_pct} unit="%" suffix="%" change explain={() => againstAverage(r)} /> against the {normal} average of {num(stocks.avg, unit)}</span>}</p>
      <p className={s.words}>{standing(r, years)} {direction(r)}
        {rest && <> Without the SPR, stocks are <Summed {...rest} />.</>}
        {whole && <> With the SPR, stocks are <Summed {...whole} />.</>}
        {hub && <> Cushing holds <Num value={r.cushing!.value} lineage={hub.ref} text={hub.level} />{hub.rest}.</>}</p>
      {step && <p className={s.moved}><strong>EIA restated these stocks in {step.when}.</strong> {step.text}</p>}
      {moved && <p className={s.moved}><strong>Normal itself has moved.</strong> {moved}{years < 10 && <> <TextButton onClick={() => onYears("10")}>Compare with ten years</TextButton></>}</p>}

      <table className={s.grid}>
        <thead><tr><th scope="col">Level</th>{r.levels.map((l) => <th key={l.periods} scope="col" data-tip={period(l.date, r.freq)}>{l.periods ? `${span(l.periods, r.freq)} ago` : "Now"}</th>)}</tr></thead>
        <tbody>
          <tr><th scope="row">Stocks<small>{unit}</small></th>{r.levels.map((l) => <td key={l.periods}><Num value={l.value} unit={unit} lineage={l.ref} /></td>)}</tr>
          <tr><th scope="row">Against average<small>%</small></th>{r.levels.map((l) => <td key={l.periods}><Delta value={l.deviation_pct} unit="%" missing={FEW} /></td>)}</tr>
          <tr><th scope="row" data-tip={meanings.percentile}>Percentile{r.freq === "W" && <small>±2 weeks</small>}</th>{r.levels.map((l) => <td key={l.periods}><Num value={l.percentile} digits={0} missing={FEW} tip={meanings.percentile} /></td>)}</tr>
        </tbody>
        <thead><tr><th scope="col">Build or draw</th>{r.moves.map((m) => <th key={m.periods} scope="col">{m.periods === 1 ? `This ${noun(r.freq)}` : span(m.periods, r.freq)}</th>)}</tr></thead>
        <tbody>
          <tr><th scope="row">Change<small>{unit}</small></th>{r.moves.map((m) => <td key={m.periods}><Worked value={m.change} unit={unit} change missing={why(m.periods)} explain={m.change === null ? undefined : () => changeOver(r, m.periods, "change")} /></td>)}</tr>
          <tr><th scope="row" data-tip={`The average change over the same ${noun(r.freq)}s of the last ${spell(years)} years`}>Usual change<small>{unit}</small></th>{r.moves.map((m) => <td key={m.periods} className={s.usual}><Num value={m.normal} unit={unit} change missing={FEW} /></td>)}</tr>
          <tr><th scope="row" data-tip={`The change minus the usual change: how far stocks have moved away from the usual pattern over these ${noun(r.freq)}s.`}>Difference<small>{unit}</small></th>{r.moves.map((m) => <td key={m.periods}><Worked value={m.excess} unit={unit} change missing={m.change === null ? why(m.periods) : FEW} explain={m.excess === null ? undefined : () => changeOver(r, m.periods, "excess")} /></td>)}</tr>
        </tbody>
      </table>

      <dl className={s.facts}>
        <Fact label={`${atStart(normal)} range`}>{typeof stocks.min === "number" ? rangeOf(stocks) : <Num value={null} missing={FEW} />}</Fact>
        <Fact label={daysOf} tip={r.days_of_supply_note}>{days ? <><Num of={days} />{typeof days.avg === "number" && `, usual ${num(days.avg, "days")}`}</> : <span className={s.quiet}>n/a</span>}</Fact>
        <Fact label={`${r.streak < 0 ? "Draws" : "Builds"} in a row`}>{num(Math.abs(r.streak), "", 0)}</Fact>
        <Fact label={change} tip={`${meanings.change_percentile}${r.change_years ? ` ${r.change_years} years are compared.` : ""}`}>{r.change_percentile === null ? <Num value={null} missing={FEW} /> : `${ordinal(r.change_percentile)} percentile`}</Fact>
        <Fact label="z-score" tip={`${meanings.z} Robust: ${meanings.robust_z!.charAt(0).toLowerCase()}${meanings.robust_z!.slice(1)}`}>{typeof stocks.z === "number" ? `${delta(stocks.z, "", 1)}, robust ${delta(stocks.robust_z, "", 1)}` : <Num value={null} missing={FEW} />}</Fact>
        <Fact label={`${atStart(normal)} low`} of={r.days_to_low ? "ESTIMATED" : undefined} tip={r.days_to_low ? r.low_note : `${meanings.weeks_to_low} ${r.low_note}`}>{typeof stocks.min !== "number" ? <Num value={null} missing={r.low_note} /> : r.days_to_low === null && r.pace_kbd === null ? <Num value={null} missing="There is no pace to go by, because a recent figure is missing." /> : untilLow(r)}</Fact>
        <Fact label={`Seasonal error, ${span(recent, r.freq)}`} tip={meanings.pattern_error}>{r.pattern_error === null ? <Num value={null} missing={FEW} /> : `±${num(r.pattern_error, unit)}`}</Fact>
        <Fact label={`Pace, ${span(recent, r.freq)}`} tip={`${meanings.pace_kbd} Usual: ${meanings.normal_pace_kbd!.charAt(0).toLowerCase()}${meanings.normal_pace_kbd!.slice(1)}`}>{r.pace_kbd === null ? <Num value={null} /> : <>{delta(r.pace_kbd, "kb/d")} kb/d{r.normal_pace_kbd !== null && `, usual ${delta(r.normal_pace_kbd, "kb/d")}`}</>}</Fact>
      </dl>
    </>
  );
}

/** The distance from average over the last two years, or five years of months. It uses the answer behind the heatmap. */
function Trend({ query, names, latest, onDate }: { query: Query; names: Names; latest: string; onDate: Choose }) {
  const { product, region, freq, at, years, exclude_pandemic } = query;
  const answer = useApi("/api/inventory/timeline", { product, region: "US", freq, at: windowEnd(at, latest, freq), years, exclude_pandemic, by: "region", measure: "deviation_pct", periods: SPAN[freq].heatmap });
  const held = useLabel(answer, { id: region, name: names.region, years, freq }), row = answer.data?.rows.find((x) => x.id === held.id), dates = answer.data?.dates;
  const lines = useMemo(() => (row && dates ? [{ id: row.id, name: "Against average", unit: "%", dates, values: row.values, width: 1.5 }] : []), [row, dates]);
  if (!lines.length) return null;
  return (
    <>
      <h3>Against the {spell(held.years)}-year average, %</h3>
      <LineChart label={`Stocks against average, ${held.name}, ${held.freq === "M" ? "five" : "two"} years`} lines={lines} zero at={shownPeriod(at, latest, freq)} onPickDate={onDate} />
    </>
  );
}

/** "17.4% below average", with the sum behind the figure. Only the figure is the button, so that the sentence can break where it likes. */
function Summed({ text, sum }: { text: string; sum: Calculation }) {
  const at = text.indexOf("% ") + 1, open = () => useApp.getState().explainCalculation(sum);
  return at ? <><TextButton onClick={open}>{text.slice(0, at)}</TextButton>{text.slice(at)}</> : <TextButton onClick={open}>{text}</TextButton>;
}

/** A figure that BARREL worked out. A click shows the sum. */
function Worked({ value, unit, suffix = "", change, missing = FEW, explain }: { value: number | null; unit: string; suffix?: string; change?: boolean; missing?: string; explain?: () => Calculation }) {
  if (value === null || !explain) return <span className={signClass(value, unit)}><Num value={value} unit={unit} change={change} missing={missing} />{value !== null && suffix}</span>;
  return <button type="button" className={cx(s.worked, signClass(value, unit))} onClick={() => useApp.getState().explainCalculation(explain())}>{change ? delta(value, unit) : num(value, unit)}{suffix}</button>;
}

const Fact = ({ label, tip, of, children }: { label: string; tip?: string; of?: Schema<"DataClass">; children: ReactNode }) => <div><dt data-tip={tip}>{label}{of && <ClassTag of={of} />}</dt><dd>{children}</dd></div>;

/** The same figures as rows, for the CSV file. */
function sheet(r: Reading, names: Names, years: number): PanelData {
  const { stocks: x, days_of_supply: days } = r, n = `${spell(yearsIn(r, years))}-year`, now = period(r.at, r.freq), recent = span(r.levels[1]?.periods ?? 1, r.freq), rows: (string | number | null)[][] = [
    ...r.levels.flatMap((l) => [["Stocks", period(l.date, r.freq), l.value, x.unit], [`Against the ${n} average`, period(l.date, r.freq), l.deviation_pct, "%"], [`Percentile, ${spell(yearsIn(r, years))} years`, period(l.date, r.freq), l.percentile, ""]]),
    ...r.moves.flatMap((m) => [["Change", span(m.periods, r.freq), m.change, x.unit], ["Usual change", span(m.periods, r.freq), m.normal, x.unit], ["Difference", span(m.periods, r.freq), m.excess, x.unit]]),
    [`${atStart(n)} average`, now, x.avg ?? null, x.unit], [`${atStart(n)} low`, now, x.min ?? null, x.unit], [`${atStart(n)} high`, now, x.max ?? null, x.unit],
    ...r.restated.filter((e) => e.date <= r.at).map((e) => ["Step in the level when EIA restated these stocks", period(e.date, r.freq), e.size, x.unit]),
    ...(r.without_reserve ? [["Stocks without the Strategic Petroleum Reserve", now, r.without_reserve.value, x.unit], [`Without the reserve, against the ${n} average`, now, r.without_reserve.deviation_pct, "%"]] : []),
    ...(r.with_reserve ? [["Crude stocks with the Strategic Petroleum Reserve", now, r.with_reserve.value, x.unit], [`With the reserve, against the ${n} average`, now, r.with_reserve.deviation_pct, "%"]] : []),
    ...(r.cushing ? [["Crude stocks at Cushing", now, r.cushing.value ?? null, x.unit], [`Cushing against its ${n} average`, now, r.cushing.deviation_pct ?? null, "%"]] : []),
    ...(days?.period ? [["Days of supply", period(days.period, r.days_of_supply_freq!), days.value, "days"], ["Usual days of supply", period(days.period, r.days_of_supply_freq!), days.avg ?? null, "days"]] : []),
    ["Builds in a row (draws below zero)", now, r.streak, `${noun(r.freq)}s`], ["Rank of the change among earlier years", now, r.change_percentile, "percentile"],
    ["z-score", now, x.z ?? null, ""], ["Robust z-score", now, x.robust_z ?? null, ""], ["Seasonal error", recent, r.pattern_error, x.unit], ["Pace", recent, r.pace_kbd, "kb/d"], ["Usual pace", recent, r.normal_pace_kbd, "kb/d"],
    ["Average of the last five full years against the five before", now, r.normal_shift_pct, "%"], [`Time to the ${n} low at the present pace. ${r.low_note}`, r.low_date ? period(r.low_date, "W") : now, r.days_to_low, "days"],
  ];
  return { name: `${names.stocks} against normal, ${names.region}`, columns: [{ label: "Figure" }, { label: "Period" }, { label: "Value" }, { label: "Unit" }], rows: () => rows };
}
