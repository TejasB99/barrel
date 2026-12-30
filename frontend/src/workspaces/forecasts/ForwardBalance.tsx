import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import { useForecast } from "@/app/forecast";
import { laterDate, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp, type Calculation } from "@/app/store";
import { FanChart } from "@/charts";
import { Button, cx, day, DataTable, delta, Empty, ErrorNote, inSentence, MethodNotes, month, num, Num, Panel, PanelGrid, Segmented, Select, shortMonth, Skeleton, SplitPane, useSize, withUnit, type Column } from "@/ui";
import { FRAME, Said, spread, tableHeight } from "./bits";
import { outwards, useSubject, type Forward, type ForwardCell, type ForwardRow } from "./data";
import { LEVEL, percent } from "./facts";
import s from "./forecasts.module.css";

const TOTALS = new Set(["total_supply", "total_disposition", "stocks_end"]), ASIDE = new Set(["net_imports", "days_supply"]);
/** Products with a forward balance, in the order to offer them. */
const COVERED = ["DISTILLATE", "GASOLINE", "JET", "CRUDE"];
const KINDS = { reported: "Reported", estimated: "Estimated from weekly reports", forecast: "Forecast" } as const, SHORT = { ...KINDS, estimated: "Estimated" } as const;
/** A line as the title of a panel. In the table "of which commercial stocks" stands under the total. */
const titleOf = (row: ForwardRow) => (row.id === "stocks_commercial" ? "Commercial stocks" : row.label);
/** The line that the balance is about: what is in store at the end of the month. */
const mainLine = (data: Forward) => (data.rows.some((r) => r.id === "stocks_commercial") ? "stocks_commercial" : "stocks_end");

/** Six months of the balance, beside EIA's own outlook and the usual level. */
export function ForwardBalance() {
  const { product, region, at, asOf } = useSubject(), set = useApp((a) => a.set), vocab = useVocab(), query = useApi("/api/forecast/forward-balance", { product, region }), { data, error } = query, stale = query.isPlaceholderData;
  const [picked, setPicked] = useParam("line", ""), [held, hold] = useParam("month", "");
  // In forecast mode the date in the top bar names the month, and the strip above shows the same one.
  const shared = useForecast({ product, region }), linked = !!shared?.months.length, date = useApp((a) => a.at), when = linked ? (shared.month?.month ?? date ?? "") : held;
  if (error) return <ErrorNote error={error} onRetry={() => void query.refetch()} />;
  if (!data) return <Panel title="Forward balance"><Skeleton rows={18} /></Panel>;
  if (!data.available || !data.rows.length) {
    const later = laterDate(null, asOf, "M"), whole = outwards(vocab, product, region).filter((c) => !/[A-Z]$/.test(c.region.slice(1))), near = whole.find((c) => COVERED.includes(c.product)) ?? { product: "DISTILLATE", region: whole[0]?.region ?? "US" };
    const known = COVERED.includes(product) && near.region === region && later ? later : null, p = vocab.product(near.product), r = vocab.region(near.region);
    return <Empty title="There is no forward balance for this choice" action={known ? <Button small onClick={() => set(known.patch)}>{known.label}</Button> : p && r && <Button small onClick={() => set(near)}>Show {inSentence(p.short)}, {r.id === "US" ? r.name : r.short}</Button>}>{data.reason}</Empty>;
  }
  const row = data.rows.find((r) => r.id === picked) ?? data.rows.find((r) => r.id === mainLine(data))!, months = data.months.map((m) => m.month), k = Math.max(0, months.includes(when) ? months.indexOf(when) : months.length - 1);
  // The figure and the sentence beside it speak of the last month, whichever month the table compares.
  const main = data.rows.find((r) => r.id === mainLine(data))!.cells.at(-1)!;
  return (
    <div className={s.page}>
      <Said stale={stale} label="The balance ahead" lead={<Num value={main.value} unit="MMbbl" lineage={main.ref} lead showUnit />} under={<>{data.product === "CRUDE" ? "commercial stocks" : "in stock"} at the end of {month(months.at(-1)!)}</>}>
        <p>{data.summary}</p>
        <p className={s.quiet}>{data.basis}{at && !linked && " This tab always starts from the latest reports. To see an earlier one, choose a date under As of."}</p>
      </Said>
      <SplitPane id="forecasts-forward" direction="column" initial="content" most={0.68} min={[180, 210]}>
        <Workbook data={data} stale={stale} row={row} k={k} onRow={(r) => setPicked(r.id === mainLine(data) ? null : r.id)} onMonth={(m) => (linked ? set({ at: m }) : hold(m === months.at(-1) ? null : m))} />
        <PanelGrid columns="minmax(0, 1fr) clamp(470px, 36%, 600px)">
          <Line data={data} row={row} at={months[k]!} stale={stale} />
          <Behind data={data} row={row} stale={stale} onRow={(r) => setPicked(r.id === mainLine(data) ? null : r.id)} />
        </PanelGrid>
      </SplitPane>
    </div>
  );
}

const difference = (row: ForwardRow, cell: ForwardCell, other: number | null, against: string, when: string): (() => Calculation) => () => ({
  title: `${titleOf(row)}, ${when}: BARREL against ${against}`, value: typeof cell.value === "number" && other !== null ? cell.value - other : null, unit: row.unit, change: true, formula: `BARREL's figure − ${against}`,
  inputs: [{ label: "BARREL's figure", value: cell.value, unit: row.unit, ref: cell.ref }, { label: against[0]!.toUpperCase() + against.slice(1), value: other, unit: row.unit }],
});

/** The width that every column needs. A narrower table leaves out what the reader can miss, so that no month hides behind the last columns. */
const WHOLE = 1210;
function Workbook({ data, stale, row, k, onRow, onMonth }: { data: Forward; stale: boolean; row: ForwardRow; k: number; onRow: (r: ForwardRow) => void; onMonth: (month: string) => void }) {
  const [measure, size] = useSize<HTMLDivElement>(), isNarrow = size.width > 0 && size.width < WHOLE, outlook = data.rows.some((r) => r.cells.some((c) => typeof c.steo === "number"));
  const all = useMemo((): Column<ForwardRow>[] => {
    const at = data.months[k]!.month, when = month(at), unit = (r: ForwardRow) => r.unit, cell = (r: ForwardRow) => r.cells[k]!, steo = (r: ForwardRow) => cell(r).steo ?? null, usual = (r: ForwardRow) => cell(r).normal ?? null, dated = (m: string, i: number) => i === 0 || m.slice(5, 7) === "01", less = (r: ForwardRow, other: number | null) => (typeof cell(r).value === "number" && other !== null ? cell(r).value! - other : null);
    return [
      { id: "line", header: "Line", width: 270, grow: 2, value: (r) => r.label, cell: (r) => <><span className={s.name} data-tip-cut={r.label}>{r.label}</span><span className={s.unit}>{r.unit}</span></> },
      ...data.months.map((m, i): Column<ForwardRow> => ({
        id: m.month, header: dated(m.month, i) ? month(m.month) : shortMonth(m.month), group: SHORT[m.kind as keyof typeof SHORT], data_class: m.kind === "reported" ? "REPORTED" : m.kind === "estimated" ? "ESTIMATED" : "FORECAST", width: dated(m.month, i) || m.kind === "estimated" ? 64 : 54, grow: 1, unit, strong: i === k,
        about: `${month(m.month)}, ${inSentence(KINDS[m.kind as keyof typeof KINDS])}${typeof m.covered === "number" && m.covered > 0 && m.covered < 1 ? `. Weekly reports cover ${percent(m.covered)} of this month so far.` : ""}`, value: (r) => r.cells[i]!.value, lineage: (r) => r.cells[i]!.ref,
        tip: (r) => { const c = r.cells[i]!; return typeof c.low80 === "number" && typeof c.high80 === "number" ? `80% range: ${num(c.low80, r.unit)} to ${num(c.high80, r.unit)} ${r.unit}` : c.value === null ? "EIA did not report this." : undefined; },
      })),
      ...(outlook ? [{ id: "steo", header: "EIA", data_class: "FORECAST", group: `EIA's outlook, ${when}`, pin: "right", about: `EIA's Short-Term Energy Outlook${data.steo_issued ? `, issued ${day(data.steo_issued)}` : ""}`, width: 60, unit, value: (r) => steo(r), text: (r) => (steo(r) === null ? "" : num(steo(r), r.unit)) } satisfies Column<ForwardRow>,
      { id: "steo_gap", header: "Difference", group: `EIA's outlook, ${when}`, pin: "right", about: "BARREL's figure minus EIA's", width: 68, unit, change: true, value: (r) => less(r, steo(r)), text: (r) => (steo(r) === null ? "" : signed(less(r, steo(r)), r.unit)), lineage: (r) => (steo(r) === null ? null : difference(r, cell(r), steo(r), "EIA's outlook", when)) } satisfies Column<ForwardRow>] : []),
      { id: "normal", header: "Average", data_class: "DERIVED", group: `Five-year average, ${shortMonth(at)}`, pin: "right", about: "The average of the same month in the last five years", width: 60, unit, value: (r) => usual(r), text: (r) => (usual(r) === null ? "" : num(usual(r), r.unit)) },
      { id: "normal_gap", header: "Difference", group: `Five-year average, ${shortMonth(at)}`, pin: "right", about: "BARREL's figure minus the average", width: 68, unit, change: true, value: (r) => less(r, usual(r)), text: (r) => (usual(r) === null ? "" : signed(less(r, usual(r)), r.unit)), lineage: (r) => (usual(r) === null ? null : difference(r, cell(r), usual(r), "the five-year average", when)) },
    ];
  }, [data, k, outlook]);
  const beside = `Difference, ${shortMonth(data.months[k]!.month)}`, columns = useMemo(() => {
    if (!isNarrow) return all;
    // The last published month, the months after it, and the two differences. The panel names the units, and the file keeps every column.
    const spare = new Set([...data.months.filter((m) => m.kind === "reported").slice(0, -1).map((m) => m.month), "steo", "normal"]), first = data.months.find((m) => !spare.has(m.month))?.month;
    return all.filter((c) => !spare.has(c.id)).map((c): Column<ForwardRow> => (c.id === "line" ? { ...c, width: 208, cell: undefined } : c.id === first ? { ...c, header: month(first), width: 64 } : c.id === "steo_gap" ? { ...c, header: "To EIA", group: beside, width: 62 } : c.id === "normal_gap" ? { ...c, header: "To average", group: beside, width: 72 } : c.group === SHORT.estimated ? { ...c, width: 56 } : c));
  }, [all, isNarrow, data, beside]);
  const rules = data.rows.filter((r) => r.switched).map((r) => `${inSentence(r.label)}${r.rule_from ? ` from ${month(r.rule_from)}` : ""}`);
  return (
    <Panel title="Monthly balance, six months ahead" unit="flows in kb/d, stocks in MMbbl" classes={["REPORTED", "ESTIMATED", "FORECAST"]} note={data.name} stale={stale} hug source="EIA, BARREL's model" date={outlook && data.steo_issued ? `EIA outlook issued ${day(data.steo_issued)}` : undefined}
      tools={<>
        <Select small label="Month to compare" prefix="Compare" value={data.months[k]!.month} onChange={onMonth} options={data.months.map((m) => ({ value: m.month, label: month(m.month), group: KINDS[m.kind as keyof typeof KINDS] }))} />
        <MethodNotes small parts={[{ title: "How it works", lines: [data.method] }, { title: "Limits", lines: data.limitations }, { title: "Model", lines: [data.model_version, data.trained_through && `Learned from reports up to ${day(data.trained_through)}`] }]} />
      </>}
      footer={<div className={s.notes}>{rules.length > 0 && <span>A simple rule won the test, and is in use, for: {rules.join(", ")}.</span>}{data.steo_note && <span>{data.steo_note}</span>}{data.left_out.length > 0 && <span>Zero or not reported, so left out: {data.left_out.map(inSentence).join(", ")}.</span>}</div>}>
      <div ref={measure} className={s.table}>
        <DataTable label={`${data.name}, forward balance`} columns={columns} fileColumns={all} rows={data.rows} rowKey={(r) => r.id} selected={row.id} onSelect={onRow} weight={(r) => (TOTALS.has(r.id) ? "total" : ASIDE.has(r.id) ? "quiet" : undefined)} rowTip={(r) => r.how ?? r.note ?? undefined} />
      </div>
    </Panel>
  );
}
const signed = (v: number | null, unit: string) => { const text = num(v, unit); return v !== null && v > 0 && /[1-9]/.test(text) ? `+${text}` : text; };

const YEARS = 36;
/** The chosen line: what was reported, where it goes, and what others expect. */
function Line({ data, row, at, stale }: { data: Forward; row: ForwardRow; at: string; stale: boolean }) {
  const past = useApi("/api/balance", { product: data.product, region: data.region, freq: "M", at: null, periods: YEARS });
  const drawn = useMemo(() => {
    const months = data.months.map((m) => m.month), first = data.months.findIndex((m) => m.kind !== "reported"), cells = row.cells.slice(first), ahead = months.slice(first), of = (f: (c: ForwardCell) => number | null | undefined) => cells.map((c) => f(c) ?? null);
    const own = data.stocks.find((l) => l.id === "history"), line = past.data?.product === data.product && past.data.region === data.region ? past.data.rows.find((r) => r.id === row.id) : undefined;
    const cut = (dates: string[], values: (number | null)[]) => ({ dates: dates.slice(-YEARS), values: values.slice(-YEARS) });
    // The server sends five years of the main line. The others take their past from the workbook, and a line that it does not have starts with this table.
    const history = row.id === mainLine(data) && own ? cut(own.dates, own.values) : line && past.data ? cut(past.data.periods, line.values) : { dates: months.slice(0, first), values: row.cells.slice(0, first).map((c) => c.value) };
    const usual = row.id === mainLine(data) ? data.stocks.find((l) => l.id === "normal") : undefined, from = history.dates[0] ?? "", normal = usual ? { dates: usual.dates.filter((d) => d >= from), values: usual.values.filter((_, i) => usual.dates[i]! >= from) } : { dates: months, values: row.cells.map((c) => c.normal ?? null) };
    return {
      history, forecast: { dates: ahead, median: of((c) => c.value), low80: of((c) => c.low80), high80: of((c) => c.high80), low95: of((c) => c.low95), high95: of((c) => c.high95) }, ranged: cells.some((c) => typeof c.low80 === "number"),
      compare: [...(normal.values.some((v) => v !== null) ? [{ id: "normal", name: "Five-year average", ...normal, colour: "--ink-2" as const, dash: true }] : []), ...(cells.some((c) => typeof c.steo === "number") ? [{ id: "steo", name: "EIA's outlook", dates: ahead, values: of((c) => c.steo), colour: "--p-ulsd" as const }] : [])],
    };
  }, [data, row, past.data]);
  return (
    <Panel title={titleOf(row)} unit={row.unit} classes={["REPORTED", "ESTIMATED", "FORECAST"]} note={data.name} stale={stale} source="EIA, BARREL's model" date={`reported to ${month(data.last_month ?? at)}`} footer={drawn.ranged ? undefined : "This line is worked out from the others, so it has no range of its own."}>
      <FanChart label={`${titleOf(row)}, ${data.name}`} unit={row.unit} name="Estimate and forecast" history={drawn.history} forecast={drawn.forecast} compare={drawn.compare} at={at} />
    </Panel>
  );
}

type Accuracy = ForwardRow["accuracy"][number];
const monthsAhead = (n: number) => `${n} month${n === 1 ? "" : "s"}`;
/** How the chosen line is forecast, how that did against the best simple rule, and the same for every line. Where there is room, both stand below each other. */
function Behind({ data, row, stale, onRow }: { data: Forward; row: ForwardRow; stale: boolean; onRow: (r: ForwardRow) => void }) {
  const [wanted, setView] = useParam<"line" | "all">("tests", "line"), [box, room] = useSize<HTMLDivElement>(), tested = useMemo(() => data.rows.filter((r) => r.accuracy.length > 0), [data]);
  const columns = useMemo(() => spread<Accuracy>([
    { id: "lead", header: "Ahead", width: 70, value: (a) => a.lead, text: (a) => monthsAhead(a.lead) }, { id: "miss", header: "Typical miss", about: "Average distance between forecast and outcome since 2022", unit: row.unit, hideUnit: true, width: 78, value: (a) => a.average_miss },
    { id: "rule", header: "Best simple rule", width: 144, align: "left", value: (a) => a.rule }, { id: "rule_miss", header: "Its miss", unit: row.unit, hideUnit: true, width: 58, value: (a) => a.rule_miss },
    { id: "gain", header: "Gain", unit: "%", about: "How much smaller BARREL's typical miss is than the rule's", width: 54, change: true, digits: 0, value: (a) => a.gain_pct }, { id: "cover", header: "80% held", about: "How often the outcome was inside the 80% range", width: 64, value: (a) => a.cover80, text: (a) => percent(a.cover80) },
  ]), [row.unit]);
  const leads = useMemo(() => [...new Set(tested.flatMap((r) => r.accuracy.map((a) => a.lead)))].sort((a, b) => a - b), [tested]);
  const every = useMemo((): Column<ForwardRow>[] => [
    { id: "line", header: "Line", width: 212, grow: 2, value: titleOf },
    ...leads.map((lead): Column<ForwardRow> => { const at = (r: ForwardRow) => r.accuracy.find((a) => a.lead === lead); return { id: `lead${lead}`, header: monthsAhead(lead), unit: "%", hideUnit: true, about: `How much smaller BARREL's typical miss is than that of the best simple rule, ${monthsAhead(lead)} ahead`, width: 68, grow: 1, value: (r) => at(r)?.gain_pct, text: (r) => { const g = at(r)?.gain_pct; return typeof g === "number" ? `${delta(g, "%", 0)}%` : "n/a"; }, tone: (r) => ((at(r)?.gain_pct ?? 0) <= -LEVEL ? "low" : undefined), flag: (r) => r.switched && (!r.rule_from || (data.months.find((m) => m.lead === lead)?.month ?? "") >= r.rule_from), tip: (r) => { const a = at(r); return a && `Typical miss ${withUnit(a.average_miss, r.unit)}, and ${withUnit(a.rule_miss, r.unit)} for the best simple rule, ${inSentence(a.rule)}.`; } }; }),
  ], [leads, data]);
  const best = row.accuracy.at(-1), isRoomy = tested.length > 0 && room.height >= tableHeight(row.accuracy.length) + tableHeight(tested.length) + 2 * FRAME + 80, view = isRoomy ? "line" : wanted;
  const table = <DataTable label="Gain on the best simple rule, every line" columns={every} rows={tested} rowKey={(r) => r.id} selected={row.id} onSelect={onRow} follow />, marks = "Red: a simple rule was better. Corner mark: BARREL now uses a simple rule.";
  return (
    <div ref={box} className={s.made}>
      <Panel title={view === "all" ? "Gain on the best simple rule" : "How this line is forecast"} unit={view === "all" ? undefined : row.unit} classes="DERIVED" note={view === "all" ? undefined : titleOf(row)} stale={stale} hug={isRoomy}
        tools={!isRoomy && tested.length > 0 && <Segmented small label="Lines" value={view} onChange={setView} options={[{ value: "line", label: "This line" }, { value: "all", label: "Every line" }]} />}
        footer={view === "all" ? marks : best ? `Tested on ${num(best.n, "", 0)} forecasts since 2022, with EIA's revised figures.` : undefined}>
        {view === "all" ? table : (
          <>
            <p className={cx(s.verdict, s.long)}>{row.how ?? "BARREL works this line out from the others, so that the balance adds up."}{row.note && ` ${row.note}`}</p>
            {row.accuracy.length > 0 && <div className={s.fill} style={{ minHeight: tableHeight(row.accuracy.length) }}><DataTable label={`Accuracy of ${inSentence(titleOf(row))}`} columns={columns} rows={row.accuracy} rowKey={(a) => String(a.lead)} rowTip={(a) => `Before the lines were made to add up, the typical miss was ${withUnit(a.miss_before, row.unit)}.`} /></div>}
          </>
        )}
      </Panel>
      {isRoomy && <Panel title="Gain on the best simple rule" classes="DERIVED" note="every line of the balance" stale={stale} footer={marks}>{table}</Panel>}
    </div>
  );
}
