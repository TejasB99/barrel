import { useMemo, type ReactNode } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { SeasonalChart, type SeasonData } from "@/charts";
import { atStart, cx, Delta, ErrorNote, Legend, Panel, period, Skeleton, TextButton } from "@/ui";
import { reserveNote, sourced, wider, type Choose, type Comparison, type Names, type Query } from "./data";
import { regionScale, spell } from "./facts";
import s from "./inventories.module.css";

/** The same seasonal chart for every region, on one scale, so that the tightest region stands out. */
export function RegionsPanel({ query, names, tools, onDate }: { query: Query; names: Names; tools?: ReactNode; onDate: Choose }) {
  const { product, region, freq, at, years, exclude_pandemic } = query, vocab = useVocab();
  const answer = useApi("/api/inventory/compare", { product, freq, at, years, exclude_pandemic }), d = answer.data, held = useLabel(answer, { names, years, freq });
  const set = useApp((a) => a.set), hover = useApp((a) => a.hover), hoverRegion = useApp((a) => a.hoverRegion);
  const charts = useMemo(() => d?.regions.map((r) => ({ region: r, data: chartOf(d, r, held.years) })), [d, held.years]), scale = useMemo(() => (d ? regionScale(d.regions) : undefined), [d]);
  // One region alone takes half of the panel. A chart of the full width would repeat the lead chart.
  const n = charts?.length ?? 0, across = n > 6 ? 5 : n > 4 ? 3 : Math.max(2, n), free = (across - (n % across)) % across, more = wider(vocab, product, freq);
  const cut = scale && d?.regions.some((r) => [...r.min, ...r.max].some((v) => v !== null && (v < scale[0] || v > scale[1])));
  // What the lines mean stands in the empty place at the end, or above the charts if there is none.
  const key = d && <><Legend items={[{ id: "now", label: String(d.year), colour: "--current", mark: "line" }, { id: "before", label: String(d.year - 1), colour: "--ink-2", mark: "line" }, { id: "range", label: `${atStart(spell(held.years))}-year range`, colour: "--ink-2", mark: "band" }]} /><span>Zero is the {spell(held.years)}-year average.{cut ? " Wider ranges are cut off." : ""}</span>{more && <TextButton onClick={() => set(more.patch)}>{more.label}</TextButton>}</>;
  return (
    <Panel title="Regions against their own average" unit="%" classes="DERIVED" note={held.names.short} stale={answer.isPlaceholderData} tools={tools}
      source="EIA" date={d?.regions[0]?.stats.period ? period(d.regions[0].stats.period, held.freq) : undefined} footer={d && sourced("EIA", reserveNote(product), ...leftOut(d))}>
      {answer.error ? <ErrorNote error={answer.error} onRetry={() => void answer.refetch()} /> : !charts ? <Skeleton rows={8} /> : (
        <div className={s.regions}>
          {!free && <div className={s.key}>{key}</div>}
          <div className={s.multiples} style={{ gridTemplateColumns: `repeat(${across}, minmax(0, 1fr))` }}>
            {charts.map(({ region: r, data }) => (
              <div key={r.id} className={cx(s.small, r.id === region && s.chosen, r.id === hoverRegion && s.under)} onPointerEnter={() => hover(r.id)} onPointerLeave={() => hover(null)}>
                <header><button type="button" onClick={() => set({ region: r.id })} data-tip={r.name}>{vocab.region(r.id)?.short ?? r.name}</button><Delta value={r.stats.deviation_pct} unit="%" lineage={r.stats.ref} missing="No figure for this period." /></header>
                <SeasonalChart compact name={vocab.region(r.id)?.short ?? r.name} label={`${held.names.stocks} against average, ${r.name}`} data={data} scale={scale} onPickDate={(date) => onDate(date, { region: r.id })} />
              </div>
            ))}
            {free > 0 && <div className={s.free} style={{ gridColumn: `span ${free}` }}>{key}</div>}
          </div>
        </div>
      )}
    </Panel>
  );
}

/** Percent of normal has its average at zero. The ten-year range is not sent, and would only blur a small chart. */
function chartOf(d: Comparison, r: Comparison["regions"][number], years: number): SeasonData {
  const zero = d.dates.map(() => 0), none = d.dates.map(() => null);
  return { freq: d.freq, unit: "%", year: d.year, at: r.stats.period ?? undefined, dates: d.dates, current: r.current, previous: r.previous, avg: zero, min: r.min, max: r.max, min10: none, max10: none, history_years: Array.from({ length: years }, (_, k) => d.year - years + k) };
}

/** Regions without a chart, once for each reason. */
function leftOut(d: Comparison): string[] {
  const by = new Map<string, string[]>();
  for (const m of d.missing) by.set(m.why, [...(by.get(m.why) ?? []), m.name.replace(/ \(PADD .*\)$/, "")]);
  return [...by].map(([why, names]) => `Not shown: ${names.join(", ")}. ${why}`);
}
