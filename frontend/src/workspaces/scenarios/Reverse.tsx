import { useQuery } from "@tanstack/react-query";
import { useMemo, useState, type ReactNode } from "react";
import { post, type ApiError, type Schema } from "@/api/client";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { scenarioGap, startDraft, useScenarios, type Scenario } from "@/app/scenario";
import { useApp } from "@/app/store";
import { LineChart, Tornado, type Band, type ChartEvent, type LineSeries } from "@/charts";
import { Button, Combobox, DataTable, Empty, ErrorNote, Num, NumberField, Panel, PanelGrid, Select, Skeleton, SplitPane, Tabs, TextButton, cx, day, dimmed, num, span, useSize, withUnit, type Column } from "@/ui";
import { Assumptions } from "./Assumptions";
import { near } from "./Charts";
import { useChoices, useOptions, useOptionsTrouble, usePlace, usePlaceName } from "./data";
import { putAssumption } from "./edit";
import { Facts } from "./Facts";
import { DateField, Line } from "./Fields";
import { ReverseMethod } from "./Method";
import { Past } from "./Past";
import { SOURCE, TALL } from "./shared";
import { title } from "./words";
import s from "./scenarios.module.css";

type Question = Schema<"ReverseQuestion">;
type Answer = Schema<"ReverseResult">;
type Override = NonNullable<Question["overrides"]>[number];
/** What the reader asks, as it stands in the address. An empty text is BARREL's own choice. */
type Asked = Record<"q" | "target" | "value" | "days" | "start" | "from" | "limit" | "base" | "own", string>;
const NAMES = ["q", "target", "value", "days", "start", "from", "limit", "base", "own"] as const;

/** Changed assumptions as one short text for the address: "reverse.target*95**105". */
export const writeOwn = (list: Override[]) => list.map((o) => [o.id, o.low ?? "", o.central ?? "", o.high ?? ""].join("*")).join("!");
export const readOwn = (text: string): Override[] => text.split("!").flatMap((part) => {
  const [id, ...values] = part.split("*"), [low = null, central = null, high = null] = values.map((v) => (v === "" || !Number.isFinite(Number(v)) ? null : Number(v)));
  return id && (low ?? central ?? high) !== null ? [{ id, low, central, high }] : [];
});

function useAsked(): [Asked, (patch: Partial<Asked>) => void] {
  const params = useApp((a) => a.params), asked = useMemo(() => Object.fromEntries(NAMES.map((n) => [n, params[n] ?? ""])) as Asked, [params]);
  return [asked, (patch) => { const { params: now, set } = useApp.getState(); set({ params: Object.fromEntries(Object.entries({ ...now, ...patch }).filter(([, v]) => v !== "")) }); }];
}
const number = (text: string) => (text && Number.isFinite(Number(text)) ? Number(text) : null);

/** The other way round: choose what must not happen, and BARREL works out what it would take. */
export function Reverse() {
  const [asked, ask] = useAsked(), options = useOptions(), place = usePlace(), vocab = useVocab(), asOf = useApp((a) => a.asOf), set = useApp((a) => a.set), q = (asked.q || "loss") as Question["question"], [base] = useScenarios(asked.base ? [asked.base] : []);
  const gap = place.region === "US" ? { reason: "A reverse test works on one region at a time. The United States is the sum of five.", fix: { label: "Show East Coast", patch: { region: "P1" } } } : scenarioGap(vocab, place.product, place.region);
  const body = useMemo((): Question => ({
    question: q, region: place.region as Question["region"], product: place.product as Question["product"], target: (asked.target || null) as Question["target"], value: number(asked.value), days: number(asked.days), start: asked.start || null, hold_from: asked.from || null,
    limit_kbd: number(asked.limit), scenario: base?.asked ?? null, overrides: readOwn(asked.own),
  }), [q, place, asked, base?.asked]);
  const query = useQuery<Answer, ApiError>({
    queryKey: ["/api/scenario/reverse", asOf, body], enabled: !gap && (!asked.base || !!base?.asked), gcTime: 5 * 60_000,
    queryFn: ({ signal }) => post("/api/scenario/reverse", body, signal, asOf ? { as_of: asOf } : undefined), placeholderData: (held, by) => (by?.queryKey[1] === asOf ? held : undefined),
  });
  const { data } = query, error = base?.error ?? query.error, stale = query.isPlaceholderData;
  return (
    <div className={s.lab}>
      <Form {...{ asked, ask, q, options, answer: stale ? undefined : data }} />
      {gap ? <div className={s.result}><Empty title="No reverse test for this choice" action={<Button onClick={() => set(gap.fix.patch)}>{gap.fix.label}</Button>}>{gap.reason}</Empty></div>
        : error ? <div className={s.result}>{error.status >= 400 && error.status < 500 ? <Empty title="BARREL cannot answer this" action={<Button onClick={() => ask(q === "loss" ? { target: "", value: "", days: "", start: "", from: "", base: "", own: "" } : { ...BLANK })}>{q === "loss" ? "Use the usual constraints" : "Ask about a loss of supply"}</Button>}>{error.message}</Empty> : <ErrorNote error={error} onRetry={() => void query.refetch()} />}</div>
          : !data ? <div className={s.result}><Skeleton rows={16} /></div> : <Solved {...{ data, stale, asked, ask, origin: options?.origin }} />}
    </div>
  );
}
const BLANK: Asked = { q: "", target: "", value: "", days: "", start: "", from: "", limit: "", base: "", own: "" };

// The question

interface FormProps { asked: Asked; ask: (patch: Partial<Asked>) => void; q: Question["question"]; options: Schema<"ScenarioOptions"> | undefined; answer?: Answer }

function Form({ asked, ask, q, options, answer }: FormProps) {
  const choices = useChoices(), trouble = useOptionsTrouble(), name = usePlaceName();
  if (!options) return <section className={s.inputs} aria-label="The question">{trouble ? <ErrorNote inline title="The questions could not be loaded" {...trouble} /> : <Skeleton rows={12} />}</section>;
  const type = options.questions.find((x) => x.id === q)!, target = asked.target || answer?.target || type.target, about = options.targets.find((t) => t.id === target), usual = options.targets.find((t) => t.id === (asked.target ? type.target : target));
  const field = (name: string) => options.question_fields.find((f) => f.name === name)!, isChanged = NAMES.some((n) => n !== "q" && asked[n]);
  const start = asked.start || options.default_start, days = number(asked.days) ?? type.days, amount = number(asked.value) ?? about?.default ?? (answer ? Math.round(answer.deciding.target * 10) / 10 : null);
  return (
    <section className={s.inputs} aria-label="The question">
      <div className={cx(s.scroller, "fades")}>
        <section className={s.group}>
          <h3>Question</h3>
          <div role="radiogroup" aria-label="Question" className={s.questions} onKeyDown={(e) => {
            const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], i = options.questions.findIndex((x) => x.id === q), next = step && options.questions[i + step];
            if (next) { e.preventDefault(); ask({ ...BLANK, q: next.id, base: asked.base }); (e.currentTarget.children[i + step] as HTMLElement).focus(); }
          }}>
            {options.questions.map((x) => <button key={x.id} type="button" role="radio" aria-checked={x.id === q} tabIndex={x.id === q ? 0 : -1} className={cx(s.question, x.id === q && s.isChosen)} onClick={() => ask({ ...BLANK, q: x.id === "loss" ? "" : x.id, base: asked.base })}><strong>{x.name}</strong><span>{x.about}</span></button>)}
          </div>
        </section>
        <section className={s.group}>
          <header><h3>Constraints</h3>{isChanged && <TextButton onClick={() => ask({ ...BLANK, q: asked.q })}>Put back</TextButton>}</header>
          <p className={s.quiet}>For {name}. The top bar changes the region and the product.</p>
          <div className={s.form}>
            <Line label="Target" tip={about?.about} isChanged={!!asked.target}>
              <Select label="Target" width={180} value={asked.target} onChange={(t) => ask({ target: t, value: t === "level" && answer ? String(Math.round(answer.deciding.target * 10) / 10) : "" })}
                options={[{ value: "", label: `Usual: ${usual?.name.toLowerCase() ?? ""}` }, ...options.targets.map((t) => ({ value: t.id, label: t.name }))]} />
            </Line>
            {(target === "level" || target === "cover") && amount !== null && <NumberField label={target === "level" ? "Level" : "Days of supply"} value={amount} original={about?.default ?? amount} source={target === "level" ? "your own level" : "a common planning figure"} unit={about?.unit ?? ""} min={about?.low ?? undefined} max={about?.high ?? undefined} step={target === "level" ? 0.5 : 1} onChange={(v) => ask({ value: target === "cover" && v === about?.default ? "" : String(v) })} />}
            <NumberField label="Length" value={days} original={type.days} source="for this question" unit="days" min={1} max={180} step={1} digits={0} onChange={(v) => ask({ days: v === type.days ? "" : String(v) })} />
            <DateField label="Start" tip={field("start").about} value={start} original={options.default_start} min={options.first_start} max={options.last_day} onChange={(d) => ask({ start: d === options.default_start ? "" : d })} />
            {q === "supply" && answer && <DateField label="Target counts from" tip={field("hold_from").about} value={asked.from || answer.timing.counts_from} original={asked.from ? start : answer.timing.counts_from} min={start} max={answer.timing.end} onChange={(d) => ask({ from: d === start ? "" : d })} />}
            <Limit value={number(asked.limit)} tip={field("limit_kbd").about} onChange={(v) => ask({ limit: v === null ? "" : String(v) })} />
            <Line label="Starting point" tip={field("scenario")?.about ?? "The path before the change"} isChanged={!!asked.base}>
              <Combobox label="Starting point" width={180} clearable value={asked.base || null} options={choices} placeholder="The baseline" onChange={(id) => ask({ base: id ?? "" })} />
            </Line>
          </div>
          {answer && <p className={s.quiet}>{answer.timing.note}</p>}
        </section>
      </div>
    </section>
  );
}

/** The largest change the reader allows. Empty means that there is no limit. */
function Limit({ value, tip, onChange }: { value: number | null; tip?: string | null; onChange: (v: number | null) => void }) {
  return value === null
    ? <Line label="Largest change you allow" tip={tip}><TextButton onClick={() => onChange(100)}>Set a limit</TextButton></Line>
    : <NumberField label="Largest change you allow" value={value} original={value} source={<TextButton onClick={() => onChange(null)}>Remove the limit</TextButton>} unit="kb/d" min={0.1} max={10000} step={10} onChange={onChange} />;
}

// The answer

const LINE: Record<string, string> = { loss: "With the loss", supply: "With the extra supply", demand: "With the extra demand", imports: "At this import rate", production: "With the extra production" };
type Tab = "assumptions" | "sensitivity" | "length" | "flows";
const TABS: { value: Tab; label: string }[] = [{ value: "assumptions", label: "Assumptions" }, { value: "sensitivity", label: "What matters most" }, { value: "length", label: "Shorter or longer" }, { value: "flows", label: "Against real flows" }];
/** From this width on, the assumptions stand beside the other views and need no tab. */
const ROOMY = 1240;

interface SolvedProps { data: Answer; stale: boolean; asked: Asked; ask: (patch: Partial<Asked>) => void; origin?: string }

function Solved({ data, stale, asked, ask, origin }: SolvedProps) {
  const [wanted, setTab] = useParam<Tab>("rtab", "assumptions"), [box, size] = useSize<HTMLDivElement>(), isRoomy = size.width >= ROOMY, tab = isRoomy && wanted === "assumptions" ? "sensitivity" : wanted, [pick, setPick] = useParam("pick", ""), [isMethod, setMethod] = useState(false), name = title(data), date = origin && `Stocks to ${day(origin)}`, { answer, paths, curve, sensitivity: sens } = data;
  // The question stays in the address, so that the way back leads to it.
  const open = (spec: Scenario) => { if (origin) { startDraft({ kind: "reverse", id: `reverse-${data.question}-${data.region}-${data.product}`, name: spec.name }, spec, origin); const { params: { view: _, rtab: __, pick: ___, ...question }, set } = useApp.getState(); set({ params: question }); } };
  const view = useMemo(() => {
    const { dates } = paths, line = (id: string, label: string, values: (number | null)[], more: Partial<LineSeries>): LineSeries => ({ id, name: label, unit: paths.unit, data_class: "SCENARIO", dates, values, ...more });
    const helped = paths.with_responses?.some((v, i) => Math.abs((v ?? 0) - (paths.result[i] ?? 0)) > 0.005) ?? false;
    const lines = [
      line("start", data.starting_point === "The baseline." ? "Baseline" : "Starting scenario", paths.start, { colour: "--current", width: 2, over: true, ...(data.starting_point === "The baseline." && { data_class: "FORECAST" }) }), ...(helped ? [line("helped", `${LINE[data.question]}, and responses`, paths.with_responses!, { colour: "--scenario", dash: true, width: 1.25 })] : []),
      // Where no change is needed, there is no second path to show. Days of supply follow the demand of each month, so their target moves in steps.
      ...(data.status === "already" ? [] : [line("result", LINE[data.question]!, paths.result, { colour: "--scenario", width: 2 })]), line("target", "Target", paths.target, { colour: "--ink-1", width: 1.25, step: data.target === "cover" }),
    ];
    const bands: Band[] = [{ id: "band", name: `${data.range.level}% band`, dates, low: paths.low, high: paths.high, colour: "--scenario", opacity: 0.16 }];
    const events: ChartEvent[] = [{ date: data.timing.start, end: data.timing.end, label: data.answer.label }];
    return { lines, bands, events, scale: near([paths.start, paths.result, paths.target, paths.low, paths.high]) };
  }, [data, paths]);
  const assumptions = <Assumptions rows={data.assumptions} stale={stale} source={SOURCE} date={date ?? ""} onChange={(id, value) => { setPick(id); ask({ own: writeOwn(putAssumption({ name: "", horizon_days: 0, share_loss: false, draws: 0, overrides: readOwn(asked.own) } as Scenario, null, id, value).overrides ?? []) }); }} />;
  const lengths = useMemo((): LineSeries[] => [{ id: "answer", name: curve.y, unit: curve.unit, dates: curve.dates, values: curve.values, colour: "--scenario", width: 2 }], [curve]);
  return (
    <div ref={box} className={s.result}>
      <div className={cx(s.words, dimmed(stale))} aria-live="polite" aria-busy={stale}>
        <p className={s.headline}>{data.headline}</p>
        <Facts facts={data.facts} />
        {data.warnings.map((w) => <p key={w} className={s.warning}>{w}</p>)}
        <Past />
      </div>
      <div className={s.rest}>
        <SplitPane id="scenarios-reverse" direction="column" initial={size.height > TALL ? 0.6 : 0.52} min={[220, 150]}>
          <PanelGrid columns="min(43%, 540px) minmax(0, 1fr)">
            <Panel title="Answer" classes={answer.data_class} stale={stale} padded source={SOURCE} date={date} tools={<Button small quiet onClick={() => setMethod(true)}>Method and limits</Button>}>
              <Figure data={data} onOpen={open} />
            </Panel>
            <Panel title={`Stocks, ${name}`} unit={paths.unit} classes={["FORECAST", "SCENARIO"]} stale={stale} source={SOURCE} date={date}>
              <LineChart label={`Stocks, ${name}`} lines={view.lines} bands={view.bands} events={view.events} scale={view.scale} />
            </Panel>
          </PanelGrid>
          <div className={cx(s.views, isRoomy && s.two)}>
            {isRoomy && assumptions}
            <div className={s.tabbed}>
              <Tabs label="Details of the answer" value={tab} onChange={setTab} options={isRoomy ? TABS.slice(1) : TABS} />
              {tab === "sensitivity" ? (
                <Panel title="What matters most" unit={sens.unit} classes="SCENARIO" note={sens.measure} stale={stale} source={SOURCE} date={date} footer="Each bar moves one assumption to its low or high value and leaves the others alone. Click a bar to change it.">
                  <Tornado label={`What moves the answer most, ${name}`} rows={sens.rows} base={sens.base} unit={sens.unit} selected={pick || null} onPick={(id) => { const { params, set } = useApp.getState(); set({ params: { ...params, pick: id } }); if (!isRoomy) setTab(null); }} empty="No assumption moves this answer." />
                </Panel>
              ) : tab === "length" ? (
                <Panel title={`${curve.y}, by the last day it lasts`} unit={curve.unit} classes="SCENARIO" note={data.target_name} stale={stale} source={SOURCE} date={date} footer={`${curve.note} Click a day to choose that length.`}>
                  <LineChart label={`${curve.y} by its last day, ${name}`} lines={lengths} events={[{ date: data.timing.end, label: `${data.timing.days} days: ${num(answer.value, answer.unit)}` }]} zero legend={false} onPickDate={(d) => { const i = curve.dates.indexOf(d); if (i >= 0) ask({ days: String(curve.days[i]) }); }} />
                </Panel>
              ) : tab === "flows" ? <Flows data={data} stale={stale} /> : assumptions}
            </div>
          </div>
        </SplitPane>
      </div>
      {isMethod && <ReverseMethod data={data} onClose={() => setMethod(false)} />}
    </div>
  );
}

/** A rate as the sentences say it: no decimals, unless it is small. */
const plain = (rate: number) => num(rate, "kb/d", rate && Math.abs(rate) < 9.95 ? 1 : 0);

/** One figure, then the equation with the numbers in it. */
function Figure({ data, onOpen }: { data: Answer; onOpen: (spec: Scenario) => void }) {
  const { answer, equation, timing, with_responses: helped, scenario, range } = data;
  return (
    <div className={s.answer}>
      <p className={s.answerName}>{answer.label}, {span(timing.start, timing.end)}</p>
      <p className={s.figure}><Num value={answer.value} unit={answer.unit} missing="No rate reaches the target." lead showUnit /></p>
      {answer.low !== null && answer.high !== null && answer.value !== null && <p>{range.level}% band: {plain(answer.low)} to {plain(answer.high)} {answer.unit}.{answer.volume ? ` In all, ${withUnit(answer.volume, "MMbbl")}.` : ""}</p>}
      {(scenario || helped?.scenario) && (
        <p>{scenario && <TextButton onClick={() => onOpen(scenario)}>Open as a scenario</TextButton>}{scenario && helped?.scenario && " or "}{helped?.scenario && <TextButton onClick={() => onOpen(helped.scenario!)}>{scenario ? "with the responses" : "Open as a scenario with the responses"}</TextButton>}</p>
      )}
      <div className={s.equation}>
        {equation.lines.map((l) => <div key={l.words}><p>{l.words}</p><p className={s.numbers}>{l.numbers}</p></div>)}
      </div>
      <dl className={s.terms}>{equation.terms.map((t) => <div key={t.label}><dt>{t.label}</dt><dd>{withUnit(t.value, t.unit, ["days", "thousand barrels"].includes(t.unit) ? 0 : undefined)}</dd></div>)}</dl>
      <p className={s.sources}>{equation.explanation}</p>
    </div>
  );
}

/** How large the answer is next to what really moves, and what could cover it. */
function Flows({ data, stale }: { data: Answer; stale: boolean }) {
  const real = useMemo((): Column<Schema<"ReverseComparison">>[] => [
    { id: "label", header: "Flow in the baseline", width: 200, grow: 1, value: (r) => r.label }, { id: "value", header: "Flow", unit: "kb/d", hideUnit: true, width: 74, value: (r) => r.value },
    { id: "share", header: "The answer is", unit: "%", about: "The answer as a share of this flow", width: 118, value: (r) => r.share_pct },
  ], []);
  const cover = useMemo((): Column<Schema<"ScenarioOption">>[] => [
    { id: "label", header: "Source", width: 200, grow: 1, value: (r) => r.label }, { id: "room", header: "Room", about: "From the baseline to the most helpful month of the last five years, at this time of year", unit: "kb/d", hideUnit: true, width: 66, value: (r) => r.room }, { id: "enough", header: "Enough alone", width: 84, align: "right", value: (r) => (r.enough ? "Yes" : "No") },
  ], []);
  const panel = (name: string, child: ReactNode) => <Panel title={name} unit="kb/d" classes="SCENARIO" stale={stale} source={SOURCE}>{child}</Panel>;
  return (
    <PanelGrid columns={data.options.length ? "1fr 1fr" : "1fr"}>
      {panel("Next to real flows", <DataTable label="The answer next to real flows" columns={real} rows={data.comparisons} rowKey={(r) => r.label} rowTip={(r) => r.note || undefined} />)}
      {data.options.length > 0 && panel("What could cover it", <DataTable label="What could cover it" columns={cover} rows={data.options} rowKey={(r) => r.label} />)}
    </PanelGrid>
  );
}
