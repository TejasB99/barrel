import { useQuery } from "@tanstack/react-query";
import { useMemo, type CSSProperties } from "react";
import { post, type ApiError, type Schema } from "@/api/client";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { addDays } from "@/app/periods";
import { scenarioGap, titleOf, useScenarios, type Scenario } from "@/app/scenario";
import { useApp } from "@/app/store";
import { BarChart, type LineSeries } from "@/charts";
import { atStart, Button, Combobox, cx, DataTable, day, Delta, dimmed, Empty, ErrorNote, IconButton, NOT_AVAILABLE, num, Panel, PanelGrid, Segmented, shortDay, Skeleton, TextButton, type Column } from "@/ui";
import type { Token } from "@/ui/colour";
import { LEAD, near, Pair } from "./Charts";
import { useChoices, usePlace } from "./data";
import { Past } from "./Past";
import { isTouched, SOURCE } from "./shared";
import { FUEL, PLACE, shocksText, title } from "./words";
import s from "./scenarios.module.css";

type Comparison = Schema<"ScenarioComparison">;
const MOST = 4, COLOURS: Token[] = ["--scenario", "--p-jet", "--p-ethanol", "--p-ulsd"], LETTERS = "ABCD";
const markOf = (i: number) => ({ "--mark": `var(${COLOURS[i]})` }) as CSSProperties;

/** The scenarios to compare live in the address, in the order of their letters. */
export const useCompared = (): [string[], (ids: string[]) => void] => {
  const [ids, set] = useParam("ids", ""), list = useMemo(() => [...new Set(ids.split(",").filter(Boolean))].slice(0, MOST), [ids]);
  return [list, (next) => set(next.join(",") || null)];
};

/** Two to four scenarios from the same baseline, on one pair of charts and in one table. */
export function Compare() {
  const [ids, setIds] = useCompared(), place = usePlace(), vocab = useVocab(), gap = scenarioGap(vocab, place.product, place.region), asOf = useApp((a) => a.asOf), found = useScenarios(ids), choices = useChoices();
  const names = found.map((x) => titleOf(x.id, x.source, x.spec?.name));
  // Each one carries the name on its card, so that the answer can never call two of them the same.
  const specs = useMemo(() => found.flatMap((x): Scenario[] => (x.asked ? [{ ...x.asked, name: titleOf(x.id, x.source, x.asked.name) }] : [])), [found]), isReady = ids.length > 1 && specs.length === ids.length && !gap;
  const query = useQuery<Comparison, ApiError>({
    queryKey: ["/api/scenario/compare", asOf, specs, place], enabled: isReady, gcTime: 5 * 60_000,
    queryFn: ({ signal }) => post("/api/scenario/compare", { scenarios: specs, focus: place as never }, signal, asOf ? { as_of: asOf } : undefined),
    placeholderData: (held, by) => (by?.queryKey[1] === asOf ? held : undefined),
  });
  const { data, error } = query, broken = found.filter((x) => x.error).map((x) => x.id), stale = query.isPlaceholderData || found.some((x) => x.asked !== x.spec), left = choices.filter((c) => !ids.includes(c.value));
  return (
    <div className={s.result}>
      <ul className={s.cards} aria-label="Compared scenarios">
        {found.map((x, i) => (
          <li key={x.id} className={cx(s.card, x.error && s.bad)} style={markOf(i)}>
            <span className={s.letter}>{LETTERS[i]}</span>
            <div><TextButton onClick={() => useApp.getState().set({ scenario: x.id, params: { ids: ids.join(",") } })} data-tip="Open it">{names[i]}</TextButton><p role={x.error ? "alert" : undefined}>{x.error ? x.error.message : x.spec ? shocksText(x.spec) : ""}</p></div>
            <IconButton small icon="close" label={`Take out ${names[i]}`} onClick={() => setIds(ids.filter((y) => y !== ids[i]))} />
          </li>
        ))}
        {ids.length < MOST && <li className={s.more2}><Combobox label="Add a scenario to compare" width={210} value={null} options={left} placeholder={ids.length ? "Add a scenario" : "Choose a scenario"} onChange={(id) => id && setIds([...ids, id])} /></li>}
      </ul>
      {gap ? <Empty title="No scenario for this choice" action={<Button onClick={() => useApp.getState().set(gap.fix.patch)}>{gap.fix.label}</Button>}>{gap.reason}</Empty>
        : ids.length < 2 ? <Empty title={ids.length ? "Add a second scenario" : "Choose two scenarios"}>They start from the same baseline, so their numbers can be compared directly. Four fit at most.</Empty>
          : broken.length ? <Empty title={broken.length === 1 ? "One of them cannot be opened" : "Some of them cannot be opened"} action={<Button onClick={() => setIds(ids.filter((x) => !broken.includes(x)))}>{broken.length === 1 ? "Take it out" : "Take them out"}</Button>}>Its card says why. The others can still be compared.</Empty>
            : error ? <ErrorNote error={error} onRetry={() => void query.refetch()} /> : !data ? <Skeleton rows={14} /> : <Answer data={data} stale={stale} />}
    </div>
  );
}

function Answer({ data, stale }: { data: Comparison; stale: boolean }) {
  const { focus, scenarios, dates, sentences, note, production } = data, name = title(focus), [show, setShow] = useParam<"stocks" | "output">("show", "stocks"), hasOutput = production.length > 0, isOutput = hasOutput && show === "output";
  const view = useMemo(() => {
    const find = <T extends { region: string; product: string }>(list: T[]) => list.find((x) => x.region === focus.region && x.product === focus.product);
    const first = scenarios.flatMap((x) => (x.window ? [x.window.start] : [])).sort()[0], skip = first ? Math.max(0, dates.findIndex((d) => d >= addDays(first, -LEAD))) : 0, shown = dates.slice(skip), base = (find(data.baseline)?.values ?? []).slice(skip);
    const line = (id: string, label: string, values: (number | null)[], colour: Token, more?: Partial<LineSeries>): LineSeries => ({ id, name: label, unit: "MMbbl", data_class: "SCENARIO", dates: shown, values, colour, width: 1.75, ...more });
    const paths = scenarios.map((x) => (find(x.paths)?.scenario ?? []).slice(skip));
    return {
      stocks: { lines: [line("baseline", "Baseline", base, "--current", { data_class: "FORECAST", over: true }), ...scenarios.map((x, i) => line(x.letter, `${x.letter} ${x.name}`, paths[i]!, COLOURS[i]!))], scale: near([base, ...paths]) },
      change: { lines: scenarios.map((x, i) => line(x.letter, `${x.letter} ${x.name}`, paths[i]!.map((v, k) => v - base[k]!), COLOURS[i]!)), zero: true },
    };
  }, [data, focus, scenarios, dates]);
  const output = useMemo(() => ({ categories: production.map((r) => r.name), series: scenarios.map((x, i) => ({ id: x.letter, name: `${x.letter} ${x.name}`, values: production.map((r) => r.values[i] ?? 0), colour: COLOURS[i] })) }), [production, scenarios]);
  const tools = hasOutput && <Segmented small label="Show" value={show} onChange={setShow} options={[{ value: "stocks", label: "Stocks" }, { value: "output", label: "Lost output" }]} />;
  return (
    <>
      <div className={cx(s.words, dimmed(stale))} aria-live="polite" aria-busy={stale}>
        <p className={s.headline}>{sentences[0]}</p>
        <p className={s.text2}>{[...sentences.slice(1), note].join(" ")}</p>
        <Past />
      </div>
      <PanelGrid columns={`minmax(0, 1fr) ${scenarios.length > 3 ? "min(53%, 720px)" : "min(46%, 640px)"}`} className={s.rest}>
        {isOutput
          ? <Panel title="Barrels that refineries do not make" unit="MMbbl" classes="SCENARIO" note="Below zero, they make more" stale={stale} source={SOURCE} date={`Stocks to ${day(data.origin)}`} tools={tools}><BarChart label="Barrels that refineries do not make, by product" horizontal unit="MMbbl" {...output} /></Panel>
          : <Panel title={`Stocks, ${name}`} unit="MMbbl" classes={["FORECAST", "SCENARIO"]} stale={stale} source={SOURCE} date={`Stocks to ${day(data.origin)}`} tools={tools}><Pair name={name} {...view} /></Panel>}
        <Sides data={data} stale={stale} name={name} />
      </PanelGrid>
    </>
  );
}

interface Row { id: string; tip?: string; section: string; label: string; unit: string; digits?: number; numbers?: (number | null)[]; words?: string[]; isChange?: boolean; onOpen?: () => void }
/** Lines about the day of the largest gap. A scenario that leaves this place alone has no such day. */
const ON_THAT_DAY = new Set(["gap_level", "cover"]);
/** Lines whose sign says which way stocks move. */
const CHANGES = new Set(["gap", "gap_no_response", "last_change"]);

function Sides({ data, stale, name }: { data: Comparison; stale: boolean; name: string }) {
  const rows = useMemo((): Row[] => {
    const { scenarios, table, production, focus, dates } = data, here = scenarios.map((x) => x.cells.find((c) => c.region === focus.region && c.product === focus.product)), end = shortDay(dates.at(-1)!);
    const elsewhere = (scenarios[0]?.cells ?? []).flatMap((c, i): Row[] => (c.region === focus.region && c.product === focus.product) || !scenarios.some((x) => isTouched(x.cells[i])) ? [] : [{
      id: `${c.region}.${c.product}`, tip: "Largest gap to the baseline. A click compares this market.", section: "Elsewhere", label: title(c), unit: "MMbbl", numbers: scenarios.map((x) => x.cells[i]!.gap), isChange: true, onOpen: () => useApp.getState().set({ region: c.region, product: c.product }),
    }]);
    const size = (r: Row) => Math.max(...r.numbers!.map((v) => Math.abs(v ?? 0)));
    return [
      ...table.map((r): Row => ({
        id: r.id, section: "Result", label: r.label, unit: r.unit, isChange: CHANGES.has(r.id), digits: r.id === "days_below_range" ? 0 : undefined, ...(r.kind === "date"
          ? { words: r.dates.map((d, i) => (!isTouched(here[i]) ? "None" : d ? shortDay(d) : `After ${end}`)) } : { numbers: r.numbers.map((v, i) => (ON_THAT_DAY.has(r.id) && !isTouched(here[i]) ? null : v)) }),
      })),
      { id: "responses", section: "Result", label: "Responses switched on", unit: "", words: scenarios.map((x) => String(x.responses)) },
      ...production.map((r): Row => ({ id: `lost.${r.product}`, section: "Not made", label: r.name, unit: r.unit, numbers: r.values })),
      ...elsewhere.sort((a, b) => size(b) - size(a)),
    ];
  }, [data]);
  const columns = useMemo((): Column<Row>[] => [
    { id: "label", header: "Measure", width: 250, value: (r) => r.label, onOpen: (r) => r.onOpen?.(), canOpen: (r) => !!r.onOpen },
    { id: "unit", header: "Unit", width: 56, align: "left", value: (r) => r.unit },
    ...data.scenarios.map((x, i): Column<Row> => ({
      id: x.letter, header: `${x.letter} ${x.name}`, head: <span className={s.letter} style={markOf(i)}>{x.letter}</span>, about: x.name, width: 78, grow: 1, unit: (r) => r.unit, value: (r) => r.words?.[i] ?? r.numbers?.[i] ?? null,
      cell: (r) => (r.words ? r.words[i] : r.isChange ? <Delta value={r.numbers![i]} unit={r.unit} /> : r.numbers![i] === null ? <span className={s.none}>{NOT_AVAILABLE}</span> : <>{num(r.numbers![i], r.unit, r.digits)}</>),
    })),
  ], [data]);
  return (
    <Panel title="Side by side" classes="SCENARIO" note={atStart(`${FUEL[data.focus.product]}, ${PLACE[data.focus.region]}`)} stale={stale} source={SOURCE} date={`Stocks to ${day(data.origin)}`}>
      <DataTable label={`Scenarios side by side, ${name}`} columns={columns} rows={rows} rowKey={(r) => `${r.section}.${r.id}`} sectionOf={(r) => r.section} rowTip={(r) => r.tip} weight={(r) => (r.id === "gap" ? "total" : undefined)} />
    </Panel>
  );
}
