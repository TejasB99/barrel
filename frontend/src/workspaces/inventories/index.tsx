import { useCallback, useMemo, type ReactNode } from "react";
import { useApi } from "@/api/hooks";
import { useForecast } from "@/app/forecast";
import { inPlace, laterDate, useMeta, usePeriod, useReferenceMark, useVocab, type Offer } from "@/app/meta";
import { useParam } from "@/app/params";
import { FIRST, stepPeriod } from "@/app/periods";
import { useApp } from "@/app/store";
import { Button, Checkbox, Empty, MethodNotes, PanelGrid, period, Segmented, Select, Skeleton, SplitPane, TextButton, useSize, Workspace, type Choice } from "@/ui";
import { hasAny, HISTORY, published, SPAN, stockGap, type By, type Choose, type Names, type Query, type Reading, type Shade, type View } from "./data";
import { newer } from "./facts";
import { MarketsPanel } from "./MarketsPanel";
import { ReadingPanel } from "./ReadingPanel";
import { RegionsPanel } from "./RegionsPanel";
import { SameWeekPanel } from "./SameWeekPanel";
import { SeasonPanel } from "./SeasonPanel";
import s from "./inventories.module.css";

const YEARS = ["3", "5", "10", "15"].map((n) => ({ value: n, label: `Last ${n} years` }));
const SHADES = [{ value: "range", label: "Lowest to highest" }, { value: "percentiles", label: "Percentiles", hint: "10th, 25th, 75th, 90th" }];
const ROWS: Choice<By>[] = [{ value: "region", label: "Regions", tip: "Each region over time" }, { value: "product", label: "Products", tip: "Each product over time" }, { value: "market", label: "Products by region", tip: "Every product and region on one date" }];
const BELOW = "minmax(0, 1fr) minmax(0, 1.1fr)";
const CHARTS: Choice<By> = { value: "charts", label: "Charts", tip: "A seasonal chart for each region, on one scale" };

/** How unusual stocks are for the time of year, whether that is changing, and what usually follows. */
export default function Inventories() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), freq = useApp((a) => a.freq), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), mode = useApp((a) => a.mode), set = useApp((a) => a.set);
  const vocab = useVocab(), few = !!useMeta().data?.reference_set, mark = useReferenceMark(), { latest, shown } = usePeriod(), p = vocab.product(product), r = vocab.region(region);
  const [years, setYears] = useParam("years", "5"), [skip, setSkip] = useParam("skip", ""), [shade, setShade] = useParam<Shade>("shade", "range"), [picked, setPicked] = useParam("year", ""), [row, setRow] = useParam<By>("by", "region");
  // Every panel gets the period on screen, not the raw date: after the week of 7 January, "Monthly" means December and not an empty January. A date after the last report means that report.
  const on = shown && shown !== latest ? shown : null;
  const query = useMemo((): Query => ({ product, region, freq, at: on, years: Number(years), exclude_pandemic: skip === "1" }), [product, region, freq, on, years, skip]);
  // No date means the latest report, and moves on with the next one. In forecast mode it means the running month, so there the latest report needs its date.
  const forecast = useForecast({ product, region }), ahead = !!forecast?.months.length, choose = useCallback<Choose>((date, patch) => set({ ...patch, at: date === latest && !ahead ? null : date }), [set, latest, ahead]);
  const names = useMemo((): Names => ({ product: p?.name ?? product, short: p?.short ?? product, stocks: product === "CRUDE" ? "Commercial crude stocks" : `${p?.short ?? product} stocks`, region: r?.name ?? region, place: r?.short ?? region }), [p, r, product, region]);
  // A year is drawn on the seasonal chart, so choosing one goes back to it from the longer views.
  const [, setView] = useParam<View>("view", "season"), pick = (year: string | null) => { setPicked(year); if (year) setView(null); };
  const gap = stockGap(vocab, product, region, freq, few), ready = !!p && !!r && !!latest && !gap;
  const reading = useApi("/api/inventory/reading", query, { enabled: ready }), same = useApi("/api/inventory/same-week", { ...query, history: HISTORY }, { enabled: ready });
  // Monthly figures are months old. Where the weekly report has newer ones, the screen says so and leads there.
  const weekly = useApi("/api/inventory/reading", { ...query, freq: "W" }, { enabled: ready && freq === "M" && !on && published(p, r, "W", few) }), late = freq === "M" && !on && weekly.data && !weekly.isPlaceholderData && weekly.data.at > shown! && weekly.data.stocks.max !== 0 ? weekly.data : null;
  const [measure, size] = useSize<HTMLDivElement>(), wide = size.width >= 1560;

  if (!latest || !shown || !p || !r) return <Workspace title="Inventories"><Skeleton rows={16} /></Workspace>;
  const now = reading.isPlaceholderData ? undefined : reading.data, stopped = now && now.at < stepPeriod(shown, freq, -SPAN[freq].quarter) ? now.at : null;
  const zero = !!now && now.stocks.value === 0 && now.stocks.max === 0;
  // EIA's monthly figures go back further than its weekly ones.
  const blank = gap ? <Blank title="There are no stocks for this choice" text={gap.reason} offers={[gap.fix]} />
    : reading.error?.status === 404 ? <Blank title={`There are no stocks for ${period(shown, freq)}`} text={reading.error.message} offers={[freq === "W" && published(p, r, "M", few) && shown > FIRST.M ? { label: "Show monthly", patch: { freq: "M" } } : null, laterDate(at, asOf, freq)]} />
    : stopped ? <Blank title={`There are no stocks for ${period(shown, freq)}`} text={`EIA's ${freq === "M" ? "monthly" : "weekly"} figures for ${names.region} stop ${freq === "M" ? "in" : "on"} ${period(stopped, freq)}.${late ? ` The weekly report goes on to ${period(late.at, "W")}.` : ""}`} offers={[late && WEEKLY, { label: `Show ${period(stopped, freq)}`, patch: { at: stopped } }]} />
    : zero ? <Blank title={`Stocks are zero for ${period(shown, freq)}`} text={`EIA has reported none ${inPlace(r)} at this time of year${now.extreme?.since ? ` since ${now.extreme.since}` : ""}.`} offers={[region === "US" ? null : { label: "Show the United States", patch: { region: "US" } }]} /> : null;

  // The small charts have a panel of their own in a wide window, and where there is nothing else to show. The reference set has too few years for them.
  // A product without any stocks at this frequency has no regions to compare, so the panel starts with the products that have some.
  const none = !hasAny(vocab, product, freq, few), apart = wide || !!blank, choices = none ? ROWS.slice(1) : apart || few ? ROWS : [...ROWS, CHARTS], by: By = choices.some((c) => c.value === row) ? row : none ? "market" : "region";
  const earlier = <SameWeekPanel names={names} query={same} years={query.years} restated={now?.restated} picked={picked} onPick={pick} />, reader = <ReadingPanel query={query} names={names} latest={latest} reading={reading} onYears={setYears} onDate={choose} />;
  const season = <SeasonPanel query={query} names={names} latest={latest} reading={reading} forecast={forecast} picked={picked} onDate={choose} />, rows = <Segmented small label="Rows" value={by} onChange={setRow} options={choices} />;
  const regions = (tools?: ReactNode) => <RegionsPanel query={query} names={names} tools={tools} onDate={choose} />, markets = by === "charts" ? regions(rows) : <MarketsPanel query={query} names={names} latest={latest} by={by} tools={rows} few={few} onDate={choose} />;
  // The strip above the screen follows the mode. Here everything but the months ahead on the lead chart was reported, and the title says so.
  const date = `${mode === "forecast" && forecast?.month ? "reported to " : freq === "M" ? "" : "week ending "}${period(shown, freq)}`, basis = mark || (mode === "historical" || forecast?.month ? "" : `Reported figures, not the ${mode}.`);
  return (
    <Workspace title="Inventories" subtitle={<div className={s.title}><span data-tip-cut={`${names.product}, ${names.region}, ${date}`}>{names.product}, {names.region}, {date}{basis && `. ${basis}`}</span>{late && !blank && mode === "historical" && <Newer weekly={late} />}</div>}
      tools={<>
        <Select small label="Years that count as normal" prefix="Normal" value={years} onChange={setYears} options={YEARS} />
        <Select small label="What the shaded area shows" prefix="Shading" value={shade} onChange={(v) => setShade(v as Shade)} options={SHADES} />
        <span className={s.option} data-tip={reading.data?.meanings.exclude_pandemic ?? "Leaves 13 Mar 2020 to 30 Jun 2021 out of what counts as normal."}><Checkbox checked={skip === "1"} onChange={(on) => setSkip(on ? "1" : null)}>Leave out the pandemic</Checkbox></span>
        <MethodNotes small parts={[{ title: "Method", lines: reading.data?.method }, { title: "Limits", lines: reading.data?.limitations }]} />
      </>}>
      <div ref={measure} className={s.screen}>
        {size.width > 0 && (blank ? <>{blank}<PanelGrid columns={wide && !none && !few ? BELOW : undefined} rows={wide || none || few ? undefined : "1fr 1fr"}>{markets}{!none && !few && regions()}</PanelGrid></> : (
          <SplitPane id={wide ? "inventories-wide" : "inventories"} direction="column" initial={wide ? 0.63 : 0.58} min={[300, 200]}>
            {wide ? <PanelGrid columns="minmax(0, 1fr) 400px 480px">{season}{reader}{earlier}</PanelGrid> : <PanelGrid columns="minmax(0, 1fr) 392px">{season}{reader}</PanelGrid>}
            {wide ? <PanelGrid columns={few ? undefined : BELOW}>{markets}{!few && regions()}</PanelGrid> : <PanelGrid columns="minmax(0, 1.6fr) minmax(364px, 1fr)">{markets}{earlier}</PanelGrid>}
          </SplitPane>
        ))}
      </div>
    </Workspace>
  );
}

const WEEKLY: Offer = { label: "Show weekly", patch: { freq: "W", at: null } };

function Newer({ weekly }: { weekly: Reading }): ReactNode {
  const set = useApp((a) => a.set), { short, full } = newer(weekly);
  return <span className={s.newer} data-tip={full}><span>{short}</span><TextButton onClick={() => set(WEEKLY.patch)}>{WEEKLY.label}</TextButton></span>;
}

/** Why there is nothing to draw, and the nearest views that have figures, the best one first. The other panels stay, so that another market is one click away. */
function Blank({ title, text, offers }: { title: string; text: string; offers: (Offer | null | undefined)[] }): ReactNode {
  const set = useApp((a) => a.set), known = offers.flatMap((o) => o ?? []);
  return <div className={s.blank}><Empty title={title} action={known.length > 0 && known.map((o) => <Button key={o.label} small onClick={() => set(o.patch)}>{o.label}</Button>)}>{text}</Empty></div>;
}
