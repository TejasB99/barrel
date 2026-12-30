/**
 * Every chart and control on one page, with real data. For engineers only: it is not part of the production build.
 * Start `npm run dev` and open /src/dev/gallery.html.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/ibm-plex-sans-condensed/latin-400.css";
import "@fontsource/ibm-plex-sans-condensed/latin-500.css";
import "@fontsource/ibm-plex-sans-condensed/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@/styles/base.css";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { connectKeys } from "@/app/keys";
import { connectPrefs } from "@/app/prefs";
import { useBusyFlag } from "@/app/useBusyFlag";
import { BarChart, FanChart, Heatmap, Histogram, LineChart, normal, PathChart, sameSeason, Sankey, Scatter, SeasonalChart, sharedScale, slotPeriod, StripChart, Tornado, Waterfall, type LineSeries, type Span, type WaterfallStep } from "@/charts";
import { Button, Checkbox, ClassTag, Combobox, Delta, Dialog, Empty, ErrorNote, Kbd, Legend, MethodNotes, Num, NumberBox, NumberField, num, Panel, PanelGrid, period, productColour, Segmented, Select, Skeleton, Slider, Sparkline, Tabs, toast } from "@/ui";
import { ToastHost } from "@/ui/Dialog";
import { TooltipHost } from "@/ui/Tooltip";

type Balance = Schema<"BalanceResponse">;
const row = (b: Balance, id: string) => b.rows.find((r) => r.id === id)!;
const asLine = (b: Balance, id: string, name: string): LineSeries => ({ id: `${b.region}.${id}`, name, unit: row(b, id).unit, dates: b.periods, values: row(b, id).values });
const known = (v: (number | null)[]) => v.filter((x): x is number => x !== null);
const quantile = (v: number[], q: number) => { const s = [...v].sort((a, b) => a - b), i = (s.length - 1) * q, k = Math.floor(i); return s[k]! + ((s[k + 1] ?? s[k]!) - s[k]!) * (i - k); };

/** A plain seasonal baseline worked out from the real history: today's level plus the change seen over the same months in earlier years. */
function baseline(b: Balance) {
  const values = row(b, "stocks_end").values, at = b.periods.length - 1, last = values[at]!, steps = [1, 2, 3, 4, 5, 6];
  const moves = steps.map((h) => Array.from({ length: 9 }, (_, y) => { const i = at - 12 * (y + 1), a = values[i], c = values[i + h]; return typeof a === "number" && typeof c === "number" ? last + c - a : null; }).filter((x): x is number => x !== null));
  const [year, month] = b.at.split("-").map(Number) as [number, number], dates = steps.map((h) => slotPeriod(year + Math.floor((month - 1 + h) / 12), ((month - 1 + h) % 12) + 1, "M"));
  return { dates, median: moves.map((m) => quantile(m, 0.5)), low80: moves.map((m) => quantile(m, 0.1)), high80: moves.map((m) => quantile(m, 0.9)), low95: moves.map((m) => quantile(m, 0.025)), high95: moves.map((m) => quantile(m, 0.975)) };
}

function Charts() {
  const season = useApi("/api/seasonal", { key: "W.stocks_end.DISTILLATE.P1" }), monthly = useApi("/api/seasonal", { key: "M.stocks_end.DISTILLATE.P1" });
  const p1 = useApi("/api/balance", { product: "DISTILLATE", region: "P1", freq: "M", periods: 133 }), p3 = useApi("/api/balance", { product: "DISTILLATE", region: "P3", freq: "M", periods: 133 });
  const steps = useApi("/api/balance/waterfall", { product: "DISTILLATE", region: "P1", freq: "M" }), why = useApi("/api/balance/attribution", { product: "DISTILLATE", region: "P1", freq: "M", versus: "previous" });
  const heat = useApi("/api/inventory/heatmap", {}), partners = useApi("/api/balance/detail", { product: "DISTILLATE", region: "P1", freq: "M", row: "net_receipts", periods: 25 });
  const b = p1.data, g = p3.data;
  const compare = useMemo(() => (b && g ? [asLine(b, "stocks_end", "East Coast"), asLine(g, "stocks_end", "Gulf Coast")] : []), [b, g]);
  const fan = useMemo(() => {
    if (!b) return null;
    const v = row(b, "stocks_end").values, f = baseline(b), dates = [...b.periods.slice(-18), ...f.dates], range = dates.map((d) => normal(sameSeason(b.periods, v, "M", d)));
    return { history: { dates: b.periods.slice(-18), values: v.slice(-18) }, forecast: f, season: { dates, low: range.map((r) => r?.min ?? null), high: range.map((r) => r?.max ?? null) } };
  }, [b]);
  const one = useMemo(() => {
    if (!b) return null;
    const n = 25, at = b.periods.slice(-n), pick = (id: string, sign = 1) => row(b, id).values.slice(-n).map((v) => (v === null ? null : v * sign));
    const change = pick("stock_change"), imports = pick("imports"), exports = pick("exports", -1);
    const lines = b.rows.filter((r) => r.kind === "flow" && r.sign !== 0 && r.summary.min !== null && !["total_supply", "total_disposition"].includes(r.id));
    const base = row(b, "stock_change").summary.current!, total = known(row(b, "stock_change").values);
    return {
      at, change, imports, exports, net: imports.map((v, i) => (v === null || exports[i] === null ? null : v + exports[i]!)), total, base,
      tornado: lines.map((r) => ({ id: r.id, label: r.label, low: { input: num(r.summary.min, r.unit), result: base + r.sign * (r.summary.min! - r.summary.current!) }, high: { input: num(r.summary.max, r.unit), result: base + r.sign * (r.summary.max! - r.summary.current!) } })).filter((r) => Math.abs(r.high.result - r.low.result) > 1).slice(0, 9),
      points: b.periods.slice(-60).flatMap((d, i) => { const k = b.periods.length - 60 + i, x = row(b, "exports").values[k], y = row(b, "stock_change").values[k]; return typeof x === "number" && typeof y === "number" ? [{ id: d, label: d.slice(0, 7), x, y, group: d >= "2026" ? "now" : "past", named: d === b.at }] : []; }),
    };
  }, [b]);
  /** Stocks in three states: below, inside or above the five-year range. Months in one state are one span. */
  const states = useMemo(() => {
    if (!b) return null;
    const v = row(b, "stocks_end").values, at = b.periods.slice(-60), spans: Span[] = [];
    for (const d of at) {
      const usual = normal(sameSeason(b.periods, v, "M", d)), now = v[b.periods.indexOf(d)];
      if (!usual || typeof now !== "number") continue;
      const [state, colour] = now < usual.min ? ["Below the range", "--dev-2" as const] : now > usual.max ? ["Above the range", "--dev-6" as const] : ["Inside the range", "--dev-4" as const], last = spans.at(-1);
      if (last?.state === state) last.end = d; else spans.push({ start: d, end: d, state: state!, colour: colour as Span["colour"], text: [state!, state!.split(" ")[0]!] });
    }
    return { line: { ...asLine(b, "stocks_end", "Ending stocks"), dates: at, values: v.slice(-60) }, strips: [{ id: "range", name: "Range", spans }] };
  }, [b]);
  /** How stocks moved in the six months after the same month of earlier years. */
  const after = useMemo(() => {
    if (!b) return null;
    const v = row(b, "stocks_end").values, at = b.periods.length - 1, steps = [0, 1, 2, 3, 4, 5, 6];
    const paths = Array.from({ length: 8 }, (_, y) => at - 12 * (y + 1)).map((i) => ({ id: b.periods[i]!, name: `After ${period(b.periods[i]!, "M")}`, values: steps.map((h) => { const from = v[i], to = v[i + h]; return typeof from === "number" && typeof to === "number" ? to - from : null; }) }));
    return { steps, paths, middle: { id: "middle", name: "Middle of eight years", values: steps.map((_, k) => quantile(known(paths.map((p) => p.values[k] ?? null)), 0.5)) } };
  }, [b]);
  const flows = useMemo(() => {
    if (!b || !partners.data) return null;
    const last = <T,>(v: T[]) => v[v.length - 1], parts = partners.data.parts.map((p) => ({ id: p.id, name: p.label, value: last(p.values) ?? 0 })).filter((p) => Math.abs(p.value) >= 0.5);
    const v = (id: string) => row(b, id).summary.current ?? 0;
    const into = [{ id: "imports", name: "Imports", value: v("imports") }, { id: "refinery", name: "Refinery output", value: v("refinery_production") }, ...parts.filter((p) => p.value > 0)], out = [{ id: "exports", name: "Exports", value: v("exports") }, { id: "demand", name: "Demand", value: v("product_supplied") }, ...parts.filter((p) => p.value < 0)];
    return { nodes: [...into, { id: "hub", name: "East Coast", value: 0 }, ...out].map((n) => ({ id: n.id, name: n.name, colour: n.id === "hub" ? productColour("DISTILLATE") : undefined })), links: [...into.map((n) => ({ id: n.id, from: n.id, to: "hub", value: n.value })), ...out.map((n) => ({ id: n.id, from: "hub", to: n.id, value: Math.abs(n.value) }))] };
  }, [b, partners.data]);
  const attribution = useMemo((): WaterfallStep[] => (why.data ? [{ id: "a", label: "Stock change, Aug", value: why.data.stock_change_reference, type: "total" }, ...why.data.contributions.map((c) => ({ id: c.id, label: c.label, value: c.contribution_kbd, type: "step" as const })), { id: "b", label: "Stock change, Sep", value: why.data.stock_change_now, type: "total" }] : []), [why.data]);
  const many = useMemo(() => (season.data ? sharedScale([...season.data.max, ...season.data.min, ...season.data.current]) : undefined), [season.data]);
  const gaps = useMemo(() => [b, g].flatMap((x) => {
    if (!x) return [];
    const v = row(x, "stocks_end").values;
    return [{ id: x.region, label: x.region === "P1" ? "East Coast" : "Gulf Coast", values: x.periods.slice(-24).map((d) => { const usual = normal(sameSeason(x.periods, v, "M", d)), now = v[x.periods.indexOf(d)]; return usual && typeof now === "number" ? (now / usual.avg - 1) * 100 : null; }) }];
  }), [b, g]);
  const h = heat.data;
  return (
    <PanelGrid columns="repeat(3, minmax(0, 1fr))" rows="repeat(7, 300px)">
      <Panel title="Seasonal, weekly" unit="MMbbl" classes="REPORTED" source="EIA" date="18 Dec 2026">{season.data && <SeasonalChart label="Distillate stocks" data={season.data} onPickDate={(d) => toast(d)} />}</Panel>
      <Panel title="Seasonal, monthly" unit="MMbbl">{monthly.data && <SeasonalChart label="Distillate stocks" data={monthly.data} />}</Panel>
      <Panel title="Seasonal, small multiples" unit="MMbbl"><PanelGrid columns="1fr 1fr" rows="1fr 1fr">{season.data && [0, 1, 2, 3].map((i) => <SeasonalChart key={i} compact scale={many} label="Distillate stocks" data={season.data!} link="small" />)}</PanelGrid></Panel>
      <Panel title="Lines" unit="MMbbl"><LineChart label="Stocks in two regions" lines={compare} at="2024-06-30" events={[{ date: "2020-03-31", end: "2020-06-30", label: "First lockdowns" }, { date: "2022-02-28", label: "Invasion of Ukraine" }]} onPickDate={(d) => toast(d)} /></Panel>
      <Panel title="Fan" unit="MMbbl">{fan && <FanChart label="Seasonal baseline" unit="MMbbl" {...fan} />}</Panel>
      <Panel title="Waterfall" unit="MMbbl">{steps.data && <Waterfall label="Opening to closing stocks" unit="MMbbl" smallest={0.005} steps={steps.data.steps as WaterfallStep[]} selected="exports" onPick={(id) => toast(id)} />}</Panel>
      <Panel title="Waterfall of a difference" unit="kb/d"><Waterfall label="Why the stock change moved" unit="kb/d" smallest={0.5} steps={attribution} /></Panel>
      <Panel title="Bars, stacked with a net line" unit="kb/d">{one && <BarChart label="Imports and exports" freq="M" unit="kb/d" stacked categories={one.at} series={[{ id: "i", name: "Imports", values: one.imports, colour: "--p-distillate" }, { id: "e", name: "Exports", values: one.exports, colour: "--p-gasoline" }]} line={{ id: "n", name: "Net", values: one.net }} />}</Panel>
      <Panel title="Bars, diverging" unit="kb/d">{one && <BarChart label="Stock change" freq="M" unit="kb/d" diverging categories={one.at} series={[{ id: "s", name: "Stock change", values: one.change }]} at="2026-02-28" />}</Panel>
      <Panel title="Flows" unit="kb/d">{flows && <Sankey label="Where distillate came from and went" unit="kb/d" {...flows} onPick={(p) => toast(p.id)} />}</Panel>
      <Panel title="Heatmap over time" unit="%">{b && <Heatmap label="Stocks against average" unit="%" scale="deviation" limit={30} meaning="against the five-year average" freq="M" columns={b.periods.slice(-24)} rows={gaps} selected={{ column: "2026-03-31" }} onPick={(r, c) => toast(`${r} ${c}`)} />}</Panel>
      <Panel title="Heatmap with figures" unit="%">{h && <Heatmap label="Stocks against average by product and region" unit="%" scale="deviation" limit={30} meaning="against the five-year average" columns={h.products} rows={h.regions.map((r) => ({ id: r, label: r, values: h.products.map((q) => h.cells.find((c) => c.product === q && c.region === r)?.stats?.deviation_pct ?? null) }))} selected={{ row: "P1", column: "DISTILLATE" }} />}</Panel>
      <Panel title="Scatter">{one && <Scatter label="Exports and stock change" x={{ label: "Exports", unit: "kb/d" }} y={{ label: "Stock change", unit: "kb/d" }} groups={[{ id: "past", label: "2021 to 2025", colour: "--ink-3" }, { id: "now", label: "2026", colour: "--current" }]} points={one.points} />}</Panel>
      <Panel title="Tornado" unit="kb/d">{one && <Tornado label="Stock change if one line went to its five-year low or high" unit="kb/d" base={one.base} rows={one.tornado} />}</Panel>
      <Panel title="Histogram" unit="kb/d">{one && <Histogram label="Monthly stock changes" unit="kb/d" of="months" values={one.total} marks={[{ label: "Median", value: quantile(one.total, 0.5), colour: "--ink-3" }, { label: "Now", value: one.base, colour: "--accent" }]} />}</Panel>
      <Panel title="Bars, by name" unit="MMbbl">{b && g && <BarChart horizontal label="Stocks by region" unit="MMbbl" categories={["PADD 1 East Coast", "PADD 3 Gulf Coast"]} series={[{ id: "s", name: "Closing stocks", values: [row(b, "stocks_end").summary.current, row(g, "stocks_end").summary.current] }, { id: "y", name: "Year ago", colour: "--ink-3", values: [row(b, "stocks_end").summary.year_ago, row(g, "stocks_end").summary.year_ago] }]} />}</Panel>
      <Panel title="A line and its states" unit="MMbbl">{states && <StripChart label="Stocks, and where they stood in the five-year range" {...states} at={b?.at} />}</Panel>
      <Panel title="What followed" unit="MMbbl">{after && <PathChart label="Change of stocks after the same month of earlier years" unit="MMbbl" stepName="months after" each="One earlier year" {...after} />}</Panel>
      <Controls />
    </PanelGrid>
  );
}

function Controls() {
  const [days, setDays] = useState(14), [share, setShare] = useState(40), [view, setView] = useState<"a" | "b" | "c">("a"), [pick, setPick] = useState<string | null>(null), [on, setOn] = useState(true), [rate, setRate] = useState<number | null>(2.1), [isOpen, setOpen] = useState(false);
  const options = [{ value: "P1", label: "PADD 1 East Coast", group: "Districts" }, { value: "P3", label: "PADD 3 Gulf Coast", group: "Districts" }, { value: "SNYH", label: "New York Harbor", group: "Hubs", hint: "2 states" }];
  return (
    <>
      <Panel title="Fields" padded>
        <NumberField label="Voyage time" value={days} onChange={setDays} unit="days" original={14} source="Assumption: Houston to New York" min={1} max={60} />
        <Slider label="Share of flow lost" value={share} onChange={setShare} unit="%" original={50} source="Set by you" min={0} max={100} />
        <Slider compact label="Share of flow lost, on one line" value={share} onChange={setShare} unit="%" original={50} source="Set by you" min={0} max={100} />
        <div><Checkbox checked={on} onChange={setOn}>Leave out 2020</Checkbox> <NumberBox label="Freight, $/bbl" value={rate} onChange={setRate} unit="$/bbl" placeholder="2.10" changed={rate !== 2.1} min={0} max={20} step={0.05} digits={2} /></div>
        <div><Button onClick={() => toast("Saved the scenario")}>Run scenario</Button> <Button quiet icon="download">Export CSV</Button> <Button disabled>Not ready</Button> <Button onClick={() => setOpen(true)}>Open a dialog</Button> <MethodNotes parts={[{ title: "Method", lines: ["The words come from the server."] }]} /></div>
        {isOpen && <Dialog title="A dialog" width={360} onClose={() => setOpen(false)} footer={<Button onClick={() => setOpen(false)}>Done</Button>}>It keeps the focus until it closes. <Kbd>Esc</Kbd> closes it too.</Dialog>}
      </Panel>
      <Panel title="Choices and figures" padded>
        <div><Segmented label="View" value={view} onChange={setView} options={[{ value: "a", label: "Monthly" }, { value: "b", label: "Weekly" }, { value: "c", label: "Daily", disabled: true }]} /></div>
        <Tabs label="Tab" value={view} onChange={setView} options={[{ value: "a", label: "Balance" }, { value: "b", label: "Regions" }, { value: "c", label: "Assumptions" }]} />
        <div><Select label="Region" prefix="Region" value={pick ?? "P1"} onChange={setPick} options={options} /> <Combobox label="Find a region" placeholder="Find a region" value={pick} onChange={setPick} options={options} clearable /></div>
        <p>Closing stocks <Num lineage="balance:M.DISTILLATE.P1.stocks_end@2026-09-30" value={21.537} unit="MMbbl" showUnit /> <Delta value={-10.5} unit="MMbbl" /> <Num value={null} unit="kb/d" /> <Sparkline label="Rising" values={[3, 4, 3, null, 5, 7, 6, 8]} /></p>
        <div>{(["REPORTED", "DERIVED", "ESTIMATED", "FORECAST", "SCENARIO", "UNAVAILABLE"] as const).map((c) => <ClassTag key={c} of={c} />)}</div>
        <Legend items={(["line", "dash", "band", "faint", "square", "dot", "ring"] as const).map((mark) => ({ id: mark, label: mark, colour: "--current", mark }))} />
        {/* A sample that never ends must not keep the screenshot tool waiting. */}
        <div ref={(e) => { e?.firstElementChild?.removeAttribute("aria-busy"); }}><Skeleton rows={2} /></div>
      </Panel>
      <Panel title="States"><PanelGrid rows="1fr 1fr"><Empty title="No refinery makes this product here" action={<Button small>Show the United States</Button>}>EIA reports no output for this choice.</Empty><ErrorNote error={new Error("The server did not answer.")} onRetry={() => toast("Tried again")} /></PanelGrid></Panel>
    </>
  );
}

function Page() {
  useBusyFlag();
  return <><div style={{ height: "100vh", overflow: "auto" }}><Charts /></div><TooltipHost /><ToastHost /></>;
}

connectPrefs();
connectKeys(() => false);
await Promise.allSettled(["400", "500", "600"].map((w) => document.fonts.load(`${w} 12px "IBM Plex Sans Condensed"`)));
createRoot(document.getElementById("root")!).render(
  <StrictMode><QueryClientProvider client={new QueryClient()}><Page /></QueryClientProvider></StrictMode>,
);
