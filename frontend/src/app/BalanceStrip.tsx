import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { ClassTag, delta, Delta, month as monthName, num, Num, period, TextButton, type Lineage } from "@/ui";
import { cx } from "@/ui/cx";
import { dimmed } from "@/ui/states";
import { Boundary } from "./Boundary";
import { useForecast, type Forward, type ForwardMonth } from "./forecast";
import { balanceGap, laterDate, usePeriod, useVocab } from "./meta";
import { useApp } from "./store";
import { useStripScenario, type StripScenario, type StripTerm } from "./strip";
import s from "./shell.module.css";

type Row = Schema<"BalanceRow">;

/** The strip draws figures of the forecast and scenario screens too. If one of them fails, the rest of BARREL goes on. */
export function BalanceStrip() {
  const reset = useApp((a) => [a.product, a.region, a.freq, a.at, a.asOf, a.mode, a.scenario].join());
  return (
    <Boundary reset={reset} instead={(again) => <div className={s.strip} role="alert"><span className={s.stripNote}>The balance strip stopped working.</span>&nbsp;<TextButton onClick={again}>Try again</TextButton></div>}>
      <Identity />
    </Boundary>
  );
}

/**
 * The accounting identity for the product and region on screen. It sits above every workspace
 * because everything in BARREL connects to one balance.
 */
function Identity() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), freq = useApp((a) => a.freq), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), set = useApp((a) => a.set);
  const vocab = useVocab(), { shown } = usePeriod(), gap = balanceGap(vocab, product, region, freq);
  const { data, error, isPlaceholderData, refetch } = useApi("/api/balance", { product, region, freq, at, periods: 1 }, { enabled: !!vocab.product(product) && !!vocab.region(region) && !gap });
  const scenario = useStripScenario({ product, region, freq, at });
  const forecast = useForecast({ product, region });
  if (scenario && (scenario.figures || !scenario.note)) return <Shocked of={scenario} />;
  if (forecast?.month && forecast.data) return <Ahead data={forecast.data} month={forecast.month} />;
  // The published balance is right for what the top bar names, but it leaves the scenario or the forecast out, and the strip says so.
  const note = scenario?.note ?? forecast?.note, retry = forecast?.note?.retry, without = note && (
    <span className={s.without} role="note"><ClassTag of={scenario ? "SCENARIO" : "FORECAST"} /><span data-tip={note.reason}>{note.brief}</span>{note.fix && <TextButton onClick={() => set(note.fix!.patch)}>{note.fix.label}</TextButton>}{retry && <TextButton onClick={retry}>Try again</TextButton>}</span>
  );

  if (gap) {
    const { fix } = gap;
    return (
      <div className={s.strip} role="region" aria-label="Balance">
        {without}<span className={s.stripNote}>{gap.reason}</span>&nbsp;
        {fix && <TextButton onClick={() => set(fix.patch)}>{fix.label}</TextButton>}
      </div>
    );
  }
  if (error) {
    const later = error.status === 404 && shown ? laterDate(at, asOf, freq) : null;
    return (
      <div className={s.strip} role="region" aria-label="Balance">
        {without}<span className={s.stripNote}>{later ? `EIA's figures for ${vocab.product(product)?.short} start after ${period(shown!, freq)}.` : error.message}</span>&nbsp;
        {later ? <TextButton onClick={() => set(later.patch)}>{later.label}</TextButton> : <TextButton onClick={() => void refetch()}>Try again</TextButton>}
      </div>
    );
  }
  // Never show one product's figures while the top bar names another.
  if (!data || data.product !== product || data.region !== region || data.freq !== freq) return <div className={s.strip} role="region" aria-label="Balance" aria-busy="true" />;

  const row = (id: string) => data.rows.find((r) => r.id === id);
  const ref = (r: Row, column?: string) => `${r.ref}@${data.at}${column ? `~${column}` : ""}`;
  const term = (label: string, id: string) => {
    const r = row(id);
    return r && <span className={s.term}>{label} <b><Num value={r.summary.current} unit={r.unit} lineage={ref(r)} /></b><small>{r.unit}</small></span>;
  };
  const stocks = row("stocks_end"), residual = row("residual"), avg = stocks?.summary.avg, away = stocks?.summary.vs_avg;
  const share = avg && away !== null && away !== undefined ? (100 * away) / avg : null;
  // Local use alone flatters a region that ships its barrels away, so both measures show.
  const measures = ["days_supply", "days_cover"].flatMap((id) => row(id) ?? []);
  return (
    <div className={cx(s.strip, dimmed(isPlaceholderData))} role="region" aria-label="Balance">
      {without}
      <div className={s.identity}>
        {term("Opening", "stocks_begin")}<span className={s.op}>+</span>{term("Supply", "total_supply")}<span className={s.op}>{"\u2212"}</span>
        {term("Disposition", "total_disposition")}<Over days={daysIn(data.at, data.freq)} opening={row("stocks_begin")?.summary.current} closing={stocks?.summary.current} /><span className={s.op}>=</span>{term("Closing", "stocks_end")}
      </div>
      <div className={s.after}>
        {residual ? <span className={s.term}>Residual <b><Num value={residual.summary.current} unit="kb/d" lineage={ref(residual)} /></b><small>kb/d</small></span>
          : <span className={s.stripNote} data-tip={data.notes.at(-1)}>No residual, because outflow is implied</span>}
      </div>
      <div className={s.stripSide}>
        {measures.map((r, i) => <span key={r.id} className={cx(s.term, !!note && s.spare, i > 0 && s.second)} data-tip={r.note || undefined}>{r.label} <b><Num value={r.summary.current} unit="days" lineage={ref(r)} /></b></span>)}
        {stocks && share !== null && <Against share={share} lineage={ref(stocks, "vs_avg")} />}
      </div>
    </div>
  );
}

/** The days that a period covers. Months are named by their last day. */
const daysIn = (at: string, freq: string) => (freq === "M" ? Number(at.slice(8, 10)) : 7);

/** Flows are daily and stocks are not, so the sum only closes over the days of the period. */
function Over({ days, opening, closing }: { days: number; opening?: number | null; closing?: number | null }) {
  const change = typeof opening === "number" && typeof closing === "number" ? closing - opening : null;
  return <span className={s.over} data-tip={change === null ? undefined : `Supply minus disposition, each day for ${days} days, makes a stock change of ${delta(change, "MMbbl")} MMbbl.`}>over {days} days</span>;
}

/** How far closing stocks are from normal: the one figure of the strip that says whether the market is short or long. */
const Against = ({ share, lineage }: { share: number; lineage: Lineage }) => <span className={s.term}>Stocks against five-year average <b><Delta value={share} unit="%" text={`${delta(share, "%")}%`} lineage={lineage} /></b></span>;

/** The balance of a month that EIA has not reported yet. */
function Ahead({ data, month }: { data: Forward; month: ForwardMonth }) {
  const k = data.months.indexOf(month), when = monthName(month.month), find = (id: string) => { const r = data.rows.find((x) => x.id === id), cell = r?.cells[k]; return r && cell ? { ...cell, label: r.label, unit: r.unit } : undefined; };
  const range = (id: string) => { const c = find(id); return typeof c?.low80 === "number" && typeof c.high80 === "number" ? `${num(c.low80, c.unit)} to ${num(c.high80, c.unit)}` : ""; };
  const term = (label: string, id: string) => { const c = find(id), band = range(id); return c && <span className={s.term}>{label} <b><Num value={c.value} unit={c.unit} lineage={c.ref} tip={band ? `80% range: ${band} ${c.unit}` : undefined} /></b>{c.unit !== "days" && <small>{c.unit}</small>}</span>; };
  const stocks = find("stocks_end"), usual = stocks?.normal, value = stocks?.value, share = typeof value === "number" && typeof usual === "number" && usual ? (100 * (value - usual)) / usual : null, isForecast = month.kind === "forecast";
  return (
    <div className={s.strip} role="region" aria-label="Balance">
      <span className={s.ahead} data-tip={data.basis}><ClassTag of={isForecast ? "FORECAST" : "ESTIMATED"} /><span>{isForecast ? "Forecast" : "Estimate"}</span><small>{when}</small></span>
      <div className={s.identity}>
        {term("Opening", "stocks_begin")}<span className={s.op}>+</span>{term("Supply", "total_supply")}<span className={s.op}>{"\u2212"}</span>
        {term("Disposition", "total_disposition")}<Over days={daysIn(month.month, "M")} opening={find("stocks_begin")?.value} closing={value} /><span className={s.op}>=</span>{term("Closing", "stocks_end")}
        {range("stocks_end") && <small className={s.range} data-tip="BARREL expects closing stocks to end inside this range 8 times out of 10.">80% range {range("stocks_end")}</small>}
      </div>
      <div className={s.stripSide}>
        {term("Days of supply", "days_supply")}
        {stocks && share !== null && <Against share={share} lineage={() => ({
          title: `Closing stocks against the five-year average, ${when}`, value: share, unit: "%", change: true, data_class: isForecast ? "FORECAST" : "ESTIMATED", formula: "100 \u00d7 (BARREL's figure \u2212 the average) \u00f7 the average",
          inputs: [{ label: `Closing stocks, ${when}`, value: value ?? null, unit: stocks.unit, ref: stocks.ref }, { label: "Average of the same month in the last five years", value: usual ?? null, unit: stocks.unit }],
        })} />}
      </div>
    </div>
  );
}

/** The balance over the days of a scenario. Each difference is against the scenario's own baseline for the same days. */
function Shocked({ of: { name, when, figures, isOld, open } }: { of: StripScenario }) {
  const term = (label: string, { value, baseline }: StripTerm, unit: string, isSame = false) => (
    <span className={s.term}>{label} <b><Num value={value} unit={unit} tip={`Baseline: ${num(baseline, unit)} ${unit}`} /></b>{unit !== "days" && <small>{unit}</small>}
      {!isSame && <Delta value={value === null || baseline === null ? null : value - baseline} unit={unit} tip={`Scenario minus baseline. The baseline is ${num(baseline, unit)} ${unit}.`} />}
    </span>
  );
  return (
    <div className={cx(s.strip, dimmed(!!isOld))} role="region" aria-label="Balance" aria-busy={!figures}>
      <span className={s.scenarioName}><ClassTag of="SCENARIO" />{open ? <TextButton data-tip={`Open "${name}"`} onClick={open}>{name}</TextButton> : <span data-tip-cut={name}>{name}</span>}{when && <small>{when}</small>}</span>
      {figures && (
        <>
          <div className={s.identity}>
            {term("Opening", figures.opening, "MMbbl", figures.opening.value === figures.opening.baseline)}<span className={s.op}>+</span>{term("Supply", figures.supply, "kb/d")}<span className={s.op}>{"\u2212"}</span>
            {term("Disposition", figures.disposition, "kb/d")}<span className={s.op}>=</span>{term("Closing", figures.closing, "MMbbl")}
          </div>
          <div className={s.stripSide}>{term("Days of supply", figures.days, "days")}<span className={s.stripNote}>Changes are against the baseline</span></div>
        </>
      )}
    </div>
  );
}
