import { useMemo, type CSSProperties } from "react";
import { useIsPublic } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { LineChart } from "@/charts";
import { Button, ClassTag, DataTable, day, Delta, delta, Empty, ErrorNote, inSentence, month, num, Num, NumberBox, Panel, Segmented, Select, Skeleton, SplitPane, Tabs, TextButton, withUnit, type Column } from "@/ui";
import type { Schema } from "@/api/client";
import { chooseSubject, useCompare, useEconomics, useMoney, useRunSettings, useSubject, type Economics as Answer, type Live } from "./data";
import { ProductMark } from "./diagram/Diagram";
import { barrel, BRIEF, followers, isUnknown, marginCalculation, minus, quoted, sheetOf, signed, type Quote, type SheetRow } from "./margin";
import { changesIn, editsIn, moneyBody, NO_MONEY, subjectText, USUAL, type CostId, type Money, type Run } from "./settings";
import s from "./economics.module.css";
import frame from "./refineries.module.css";

type More = "past" | "crudes" | "types";
const DAYS = [1, 5, 21, 63, 252];

const MORE: { value: More; label: string }[] = [{ value: "past", label: "At past prices" }, { value: "crudes", label: "On other crudes" }, { value: "types", label: "Beside other plants" }];

/** What the products of a plant are worth, what its feed and its running cost, and what moves the rest. */
export function Economics() {
  // The public edition has EIA's average of one month and no prices of days. So there is nothing to average over, and no past to compare with.
  const isPublic = useIsPublic(), views = isPublic ? MORE.slice(1) : MORE;
  const { subject, size } = useSubject(), [run, setRun] = useRunSettings(), [money, setMoney] = useMoney(), about = `${subjectText(subject)} ${size}`, body = useMemo(() => moneyBody(subject, size, run, money), [subject, size, run, money]), live = useEconomics(about, body);
  const [quote, setQuote] = useParam<Quote>("quote", "bbl"), [more, setMore] = useParam<More>("more", "past"), view = views.find((v) => v.value === more)?.value ?? views[0]!.value, { shown: e, error, refused, stale } = live, changes = changesIn(run), edits = editsIn(money);

  if (error) {
    return error.status === 404 ? <Empty title="There is no margin for this plant and date" action={<TextButton onClick={() => chooseSubject(null, (r) => r)}>Show the whole region</TextButton>}>{error.message}</Empty> : <ErrorNote error={error} onRetry={live.retry} />;
  }
  return (
    <div className={frame.stack}>
      <div className={s.bar} role="group" aria-label="Settings of the margin">
        {isPublic ? <span className={s.given} data-tip={e?.prices_text ?? undefined}>{e ? `Prices: US averages for ${month(e.prices_date)}, from EIA` : "Prices: US averages, from EIA"}</span> : <Select label="Prices of" prefix="Prices" value={String(money.days)} onChange={(d) => setMoney({ ...money, days: Number(d) })} options={DAYS.map((d) => ({ value: String(d), label: d === 1 ? (e ? `of ${day(e.prices_date)}` : "of the last day") : `average of ${d} trading days` }))} />}
        <Segmented label="Unit of the prices" value={quote} onChange={setQuote} options={[{ value: "bbl", label: "$/bbl" }, { value: "cents", label: "c/gal" }]} />
        <span className={s.words} aria-live="polite">{e?.headline}</span>
        {changes > 0 && <span className={s.changes}>{changes} {changes === 1 ? "change" : "changes"} from the process model. <TextButton onClick={() => setRun(USUAL)}>Usual run</TextButton></span>}
        {edits > 0 && <Button small icon="reset" onClick={() => setMoney(NO_MONEY)}>Undo your {edits === 1 ? "figure" : `${edits} figures`}</Button>}
      </div>
      {!e ? <Panel title="Margin"><Skeleton rows={14} /></Panel> : (
        <SplitPane id="refinery-economics" initial={0.62} min={[560, 320]}>
          <Sheet e={e} money={money} setMoney={setMoney} quote={quote} stale={stale} refused={refused?.message} />
          <SplitPane id="refinery-margin" direction="column" initial="content" most={0.5} min={[120, 200]}>
            <Movers e={e} stale={stale} />
            <div className={s.more}>
              <Tabs label="More about this margin" value={view} onChange={setMore} options={views} />
              {view === "crudes" ? <Crudes e={e} run={run} setRun={setRun} stale={stale} /> : view === "types" ? <Types e={e} money={money} /> : <Past e={e} stale={stale} />}
            </div>
          </SplitPane>
        </SplitPane>
      )}
    </div>
  );
}

interface SheetProps { e: Answer; money: Money; setMoney: (m: Money) => void; quote: Quote; stale: boolean; refused?: string }

/** The margin as one sum from top to bottom. A box holds a figure that the reader can change. */
function Sheet({ e, money, setMoney, quote, stale, refused }: SheetProps) {
  const rows = useMemo(() => sheetOf(e, money.yields), [e, money.yields]), changed = e.data_class === "SCENARIO", most = Math.max(1, ...rows.map((r) => ("above" in r && r.above !== null ? Math.abs(r.above) : 0)));
  const columns = useMemo((): Column<SheetRow>[] => {
    const put = (kind: "prices" | "yields", id: string, value: number | null) => { const { [id]: _, ...rest } = money[kind]; setMoney({ ...money, [kind]: value === null ? rest : { ...rest, [id]: value } }); };
    const cost = (id: CostId, value: number | null) => { const { [id]: _, ...rest } = money.costs; setMoney({ ...money, costs: value === null ? rest : { ...rest, [id]: value } }); };
    const same = (a: number, b: number) => Math.abs(a - b) < 0.0005;
    return [
      { id: "name", header: "Line", width: 176, grow: 0.6, value: (r) => r.name, cell: (r) => <span className={s.line}>{r.kind === "product" && <ProductMark id={r.id} />}<Name id={r.id} full={r.name} /></span> },
      { id: "kbd", header: "Volume, kb/d", width: 54, unit: "kb/d", hideUnit: true, value: (r) => ("kbd" in r ? r.kbd : undefined), text: (r) => ("kbd" in r ? num(r.kbd, "kb/d") : "") },
      {
        id: "pct", header: "Yield, % of crude", width: 70, unit: "%", hideUnit: true, about: "Percent of the crude run. The model gives it, and you can put your own in its place", value: (r) => ("pct" in r ? r.pct : undefined),
        cell: (r) => (r.kind === "product" ? <NumberBox small label={`${r.name}, percent of crude`} value={Number(r.pct.toFixed(4))} digits={1} width={38} min={0} max={150} step={0.5} changed={r.id in money.yields} onChange={(v) => put("yields", r.id, v !== null && same(v, r.pct) ? (money.yields[r.id] ?? null) : v)} /> : "pct" in r ? num(r.pct, "%") : ""),
      },
      {
        id: "price", header: quote === "bbl" ? "Price, $/bbl" : "Price, c/gal", width: 80, unit: quote === "bbl" ? "$/bbl" : "c/gal", hideUnit: true, value: (r) => ("price" in r ? quoted(r.price.value, quote) : r.kind === "input" ? r.cost.value : undefined),
        cell: (r) => {
          if (r.kind === "input") return <NumberBox small label={`${r.name}, ${r.cost.unit}`} value={isUnknown(r) ? null : Number(r.cost.value.toFixed(4))} placeholder="n/a" digits={r.id === "variable_pct" ? 0 : 2} width={48} min={0} max={r.id === "power" ? 200 : 100} step={r.id === "variable_pct" ? 5 : 0.1} changed={r.cost.yours} onChange={(v) => cost(r.id, v !== null && same(v, r.cost.usual) ? null : v)} />;
          if (r.kind === "cost" || r.kind === "total") return null;
          const p = r.price;
          return <NumberBox small label={`Price of ${inSentence(r.name)}, ${quote === "bbl" ? "dollars a barrel" : "cents a gallon"}`} value={Number(quoted(p.value, quote).toFixed(4))} digits={2} width={48} min={-900} max={quote === "bbl" ? 9000 : 20000} step={quote === "bbl" ? 0.5 : 1} changed={p.kind === "yours"} onChange={(v) => put("prices", p.id, v !== null && same(barrel(v, quote), p.usual) ? null : v === null ? null : Number(barrel(v, quote).toFixed(5)))} />;
        },
      },
      { id: "worth", header: "$/bbl of crude", width: 62, unit: "$/bbl", hideUnit: true, strong: true, value: (r) => signed(r, r.worth), text: (r) => (r.worth === null ? "" : isUnknown(r) ? "n/a" : num(signed(r, r.worth), "$/bbl")), lineage: (r) => (r.kind === "total" ? () => marginCalculation(e, r.id) : null) },
      ...(changed ? [{ id: "change", header: "Against usual", width: 58, unit: "$/bbl", hideUnit: true, change: true, value: (r: SheetRow) => (r.worth === null || r.usual === null ? undefined : signed(r, r.worth)! - signed(r, r.usual)!), text: (r: SheetRow) => (r.worth === null || r.usual === null ? "" : delta(signed(r, r.worth)! - signed(r, r.usual)!, "$/bbl")) }] : []),
      { id: "above", header: "Above the cost of its crude", width: 112, grow: 1, unit: "$/bbl of crude", hideUnit: true, align: "left", about: "What a product brings, less the delivered cost of the same volume of crude. A bar to the left loses money against the crude it takes.", value: (r) => ("above" in r ? r.above : undefined), cell: (r) => ("above" in r && r.above !== null ? <Around value={r.above} most={most} unit="$/bbl" /> : null) },
      { id: "basis", header: "Where the figure comes from", width: 164, grow: 2, align: "left", apart: true, value: (r) => ("price" in r ? r.price.formula : r.kind === "input" ? r.cost.note : ""), cell: (r) => <Basis row={r} quote={quote} e={e} onTransport={(v) => cost("transport", v)} /> },
    ];
  }, [money, quote, e, changed, most]);
  return (
    <Panel title="From product worth to cash margin" unit="$ for each barrel of crude" classes={e.data_class} stale={stale} note={e.plant.name} source={`${e.prices_text ? "EIA's outlook" : "EIA spot prices"}, company reports and BARREL's stand-ins`} date={e.prices_text ? `Averages for ${month(e.prices_date)}` : `Prices of ${day(e.prices_date)}`}
      footer={<span className={s.foot}>{minus(e.proxies.text)} Break-even cost of crude at the gate: <Num of={e.break_even} showUnit tip={e.break_even.note ?? undefined} />. {minus(e.notes.filter((n) => !n.includes("(RINs)")).join(" "))}</span>}>
      {refused && <p className={s.refused} role="alert">{refused} The sheet shows the last figures that worked.</p>}
      <DataTable label={`Margin of ${e.plant.name}`} columns={columns} rows={rows} rowKey={(r) => r.id} sectionOf={(r) => r.part} weight={(r) => (r.kind === "total" ? "total" : undefined)} wrapHead />
    </Panel>
  );
}

const Name = ({ id, full }: { id: string; full: string }) => { const brief = BRIEF[id]; return <span className={s.cut} data-tip={brief && full} data-tip-cut={full}>{brief ?? full}</span>; };

/** Where a price or a cost comes from, and the way back from the reader's own. */
function Basis({ row: r, quote, e, onTransport }: { row: SheetRow; quote: Quote; e: Answer; onTransport: (v: number | null) => void }) {
  if (r.kind === "total") { const l = e.lines.find((x) => x.id === r.id); return l ? <span className={s.quiet}>{num(l.now_day / 1000, "", Math.abs(l.now_day) >= 99_950 ? 0 : 1)} million dollars a day</span> : null; }
  if (r.kind === "cost") return <span className={s.quiet}>{r.id === "fixed_cost" ? "Stays when the run falls" : r.id === "other_variable" ? "Falls with the run, without RINs" : "Falls with the run"}</span>;
  if (r.kind === "input") {
    const c = r.cost, isRoute = r.id === "transport", route = isRoute ? e.routes.find((x) => Math.abs(x.mid - c.value) < 0.005) : undefined;
    return (
      <span className={s.basis}><ClassTag of={c.data_class} />
        {isRoute ? <Select small label="Way of the crude" width="100%" value={route?.id ?? ""} onChange={(id) => { const x = e.routes.find((y) => y.id === id); if (x) onTransport(x.usual ? null : x.mid); }} options={[...(route ? [] : [{ value: "", label: "Your own cost" }]), ...e.routes.map((x) => ({ value: x.id, label: x.name, hint: `${num(x.mid, "$/bbl")}, ${inSentence(x.basis)}` }))]} />
          : <span data-tip={[c.source?.publisher, c.note, c.low !== null && c.high !== null ? `Range ${num(c.low, "", 2)} to ${num(c.high, "", 2)}` : ""].filter(Boolean).join("\n")}>{c.unit}{c.yours && `, usual ${num(c.usual, "", c.id === "variable_pct" ? 0 : 2)}`}. {c.source?.url ? <a href={c.source.url} target="_blank" rel="noreferrer">{c.source.publisher}</a> : c.note}</span>}
      </span>
    );
  }
  const p = r.price, unit = quote === "bbl" ? "$/bbl" : "c/gal", words = [p.formula, p.reason, p.low !== null && p.high !== null ? `Range ${num(quoted(p.low, quote), unit)} to ${num(quoted(p.high, quote), unit)} ${unit}` : ""].filter(Boolean).join("\n");
  return <span className={s.basis}><ClassTag of={p.data_class} />{p.kind === "yours" ? <span data-tip={words || undefined}>Yours. Usual {num(quoted(p.usual, quote), unit)}, {p.formula}</span> : p.ref ? <TextButton onClick={() => useApp.getState().explain(p.ref!)}>{p.formula}</TextButton> : <span data-tip={words || undefined}>{p.formula}</span>}</span>;
}

/** A bar around zero, with its figure on the empty side. */
function Around({ value, most, unit }: { value: number; most: number; unit: string }) {
  const wide = `${Math.min(50, (50 * Math.abs(value)) / most)}%`;
  return <span className={s.around} style={{ "--wide": wide } as CSSProperties}><i className={value < 0 ? s.less : s.gain} /><b className={value < 0 ? s.right : s.left}>{delta(value, unit)}</b></span>;
}

type Mover = Answer["sensitivities"][number];
/** What a usual move of each price over a month does to the margin. */
function Movers({ e, stale }: { e: Answer; stale: boolean }) {
  // A monthly average has no usual move. Then the table ranks the prices by what one dollar does.
  const hasMoves = e.sensitivities.some((x) => x.usual_move !== null), size = (x: Mover) => Math.abs((hasMoves ? x.effect : x.per_dollar) ?? 0);
  const most = Math.max(0.5, ...e.sensitivities.map(size)), rows = useMemo(() => [...e.sensitivities].sort((a, b) => size(b) - size(a)), [e]);
  const columns = useMemo((): Column<Mover>[] => (!hasMoves ? [
    { id: "name", header: "Price that rises by $1/bbl", width: 176, grow: 1, value: (x) => x.name },
    { id: "one", header: "Change of the margin", width: 150, grow: 1, unit: "$/bbl", hideUnit: true, align: "left", about: "Change of the margin for each barrel of crude when the price rises by one dollar a barrel", value: (x) => x.per_dollar, cell: (x) => <Around value={x.per_dollar ?? 0} most={most} unit="$/bbl" /> },
  ] : [
    { id: "name", header: "Price that rises", width: 176, grow: 1, value: (x) => x.name },
    { id: "one", header: "By $1/bbl", width: 62, unit: "$/bbl", hideUnit: true, change: true, about: "Change of the margin for each barrel of crude when the price rises by one dollar a barrel", value: (x) => x.per_dollar },
    { id: "move", header: "Usual move", width: 68, unit: "$/bbl", hideUnit: true, about: "Normal size of a move over 21 trading days, from the last year", value: (x) => x.usual_move, text: (x) => (x.usual_move === null ? "n/a" : num(x.usual_move, "$/bbl")) },
    { id: "effect", header: "Change of the margin", width: 150, grow: 1, unit: "$/bbl", hideUnit: true, align: "left", value: (x) => x.effect, cell: (x) => (x.effect === null ? <span className={s.quiet}>Does not follow a market</span> : <Around value={x.effect} most={most} unit="$/bbl" />) },
  ]), [most, hasMoves]);
  return (
    <Panel title="What moves the margin" unit="$/bbl of crude" classes={e.data_class} hug stale={stale}>
      <DataTable label="What moves the margin" columns={columns} rows={rows} rowKey={(x) => x.id} rowTip={(x) => followers(x.follows)} wrapHead />
    </Panel>
  );
}

/** Today's volumes at the prices of every past month. It shows what prices did, not what a plant earned. */
function Past({ e, stale }: { e: Answer; stale: boolean }) {
  const h = e.history, lines = useMemo(() => (h ? [{ id: h.id, name: h.name, unit: "$/bbl", dates: h.dates, values: h.values, data_class: h.data_class }] : []), [h]);
  return (
    <Panel title="Gross margin of this run at past prices" unit="$/bbl of crude" classes={e.data_class} stale={stale} footer={h?.note}>
      {!h ? <Empty title="No past prices">EIA's prices of every product start later than this view.</Empty> : (
        <>
          {e.percentile !== null && <p className={s.lead}>Now <b>{num(e.lines.find((l) => l.id === "gross_margin")!.now, "$/bbl")}</b>, higher than in {num(e.percentile, "%", 0)}% of the months of the last ten years.</p>}
          <LineChart label={h.name} lines={lines} legend={false} zero />
        </>
      )}
    </Panel>
  );
}

type Crude = Answer["crudes"][number];
/** The same plant on other crudes: what each one is worth to it against its usual crude. */
function Crudes({ e, run, setRun, stale }: { e: Answer; run: Run; setRun: (r: Run) => void; stale: boolean }) {
  const columns = useMemo((): Column<Crude>[] => [
    { id: "name", header: "Crude", width: 148, grow: 1, value: (c) => c.name }, { id: "api", header: "°API", width: 42, digits: 1, value: (c) => c.gravity, text: (c) => num(c.gravity, "", 1) }, { id: "sulfur", header: "Sulfur, %", width: 46, value: (c) => c.sulfur, text: (c) => num(c.sulfur, "", 2) },
    { id: "worth", header: "Worth to this plant", width: 64, unit: "$/bbl", hideUnit: true, change: true, strong: true, about: "The most that the plant can pay for this crude, against its usual crude", value: (c) => c.worth },
    { id: "paid", header: "Importers paid", width: 60, unit: "$/bbl", hideUnit: true, change: true, about: "What importers paid for crude of this gravity against the usual one, last 12 months", value: (c) => c.paid, text: (c) => (c.paid === null ? "n/a" : delta(c.paid, "$/bbl")) },
    { id: "margin", header: "Margin then", width: 52, unit: "$/bbl", hideUnit: true, about: "Gross margin of the plant on this crude, if it pays what importers paid", value: (c) => c.margin_paid, text: (c) => (c.margin_paid === null ? "n/a" : num(c.margin_paid, "$/bbl")) },
    { id: "use", header: "", width: 66, align: "left", apart: true, value: () => undefined, cell: (c) => (run.crude === c.id ? <TextButton onClick={() => setRun({ ...run, crude: undefined })}>Take out</TextButton> : <TextButton onClick={() => setRun({ ...run, crude: c.id })}>Run it</TextButton>) },
  ], [run]);
  return (
    <Panel title="The same plant on other crudes" unit="$/bbl" classes={e.data_class} stale={stale} footer={e.crudes_note}>
      <DataTable label="Worth of other crudes to this plant" columns={columns} rows={e.crudes} rowKey={(c) => c.id} sortable selected={run.crude ?? null} wrapHead />
      <ul className={s.quality}>{e.quality.map((q) => <li key={q.id} data-tip={q.note}>{q.name} than {num(q.now, "", q.id === "gravity" ? 1 : 2)} {q.unit}: <Delta value={q.worth} unit="$/bbl" /> $/bbl</li>)}</ul>
    </Panel>
  );
}

type Compared = { id: string; /** Where its short name stands. */ brief: string; name: string; part: string; unit: string; total: boolean; values: (number | null)[] };
/** A simple, a cracking and a coking plant on the same crude, at the same rate and prices, and the chosen refinery beside them. */
function Types({ e, money }: { e: Answer; money: Money }) {
  const { subject } = useSubject(), isOne = subject.kind === "refinery", { transport, gas, power, credits } = money.costs;
  const body = useMemo(() => ({ region: e.plant.region, ...(isOne && { refinery: subject.id }), prices: money.prices, transport, gas, power, credits, days: money.days }), [e.plant.region, isOne, subject.id, money, transport, gas, power, credits]);
  const live: Live<Schema<"RefiningComparison">> = useCompare(`${e.plant.region} ${isOne ? subject.id : ""}`, body), c = live.shown;
  const rows = useMemo((): Compared[] => (!c ? [] : [
    ...c.margin.map((r) => ({ ...r, brief: r.id === "energy" || r.id === "credits" ? `part.${r.id}` : r.id, part: "Margin", unit: "$/bbl" })), ...c.yields.map((r) => ({ ...r, brief: r.id, id: `y.${r.id}`, part: "Yield", unit: "%" })), ...c.units.filter((r) => r.id !== "CDU" && r.values.some((v) => v)).map((r) => ({ ...r, brief: "", id: `u.${r.id}`, part: "Units", unit: "%" })),
  ]), [c]);
  const columns = useMemo((): Column<Compared>[] => [
    { id: "name", header: "", width: 172, grow: 1, value: (r) => r.name, cell: (r) => <Name id={r.brief} full={r.name} /> },
    ...(c?.plants ?? []).map((p, i): Column<Compared> => ({ id: p.id, header: p.name.replace(/ \(.*\)/, ""), width: 72, grow: 0.3, about: `${p.what} ${p.sites > 1 ? `Average of ${p.sites} US refineries.` : ""}`, unit: (r) => r.unit, value: (r) => r.values[i], text: (r) => (r.part !== "Margin" && !r.values[i] ? "" : r.part === "Margin" ? num(r.values[i], "$/bbl") : num(r.values[i], "%")) })),
  ], [c]);
  if (live.error) return <Panel title="Plants side by side"><ErrorNote error={live.error} onRetry={live.retry} /></Panel>;
  return (
    <Panel title="Plants side by side" unit="$/bbl of crude, then percent" classes={c?.data_class} stale={live.stale} note={c && `${c.crude.name}, ${withUnit(c.utilization_pct, "%")} of capacity`} // The lines with low and high stand-in prices already say what those notes say.
      footer={c && [isOne && `${e.plant.name} runs the average crude of its region here, so its margin is not the one in the sheet.`, ...c.notes.filter((n) => !n.includes("stand-in")), c.method[0]].filter((x): x is string => !!x).map(minus).join(" ")}>
      {!c ? <Skeleton rows={8} /> : <><p className={s.lead}>{minus(c.headline)}</p><DataTable label="Plants side by side" columns={columns} rows={rows} rowKey={(r) => r.id} sectionOf={(r) => r.part} weight={(r) => (r.total ? "total" : undefined)} wrapHead /></>}
    </Panel>
  );
}
