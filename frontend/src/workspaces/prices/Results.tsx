import { useMemo } from "react";
import { LineChart } from "@/charts";
import { cx, DataTable, day, Delta, delta, Num, num, Panel, useSize, type Column } from "@/ui";
import { signClass } from "@/ui/figures";
import type { Answer } from "./data";
import { keyOf, money, UNITS, UNIT_KEYS, type UnitKey } from "./deal";
import s from "./results.module.css";

interface Props { answer: Answer; unit: UnitKey; stale: boolean; /** "USGC ULSD to NYH ULSD", for the names of the files. */ route: string }

/** "+$869,941": the sign, the currency, the amount. */
const dollars = (value: number) => delta(value, "kb").replace(/\d/, (first) => `$${first}`);

/** What the comparison is, then what it is worth. The statement comes first, because the figure means nothing without it. */
export function Margin({ answer, unit, stale }: Omit<Props, "route">) {
  const { margin, cargo, risk, outcome, warnings } = answer, others = UNIT_KEYS.filter((u) => u !== unit), sign = delta(margin[unit], UNITS[unit])[0];
  // The headline repeats the figure and then names what was left out. The figure is below, so only the rest is needed.
  const left = answer.headline.split(". ").slice(1).join(". ");
  return (
    <Panel title="Margin" unit={UNITS[unit]} classes={answer.data_class} hug stale={stale}>
      <div className={s.verdict}>
        <p className={s.statement}>{answer.statement}</p>
        <div className={s.lead}>
          <Num value={margin[unit]} unit={UNITS[unit]} change lead showUnit className={sign === "+" ? s.above : sign === "\u2212" ? s.below : undefined} />
          <span>{others.map((u) => <span key={u}><Delta value={margin[u]} unit={UNITS[u]} /> {UNITS[u]}</span>)}{cargo && <span><b className={signClass(cargo.margin_usd, "kb")}>{dollars(cargo.margin_usd)}</b> on {num(cargo.volume_bbl, "kb")} bbl</span>}</span>
        </div>
        {left && <p>{left}</p>}
        {outcome && <p className={s.fact}>{outcome.text}</p>}
        {risk && typeof risk.share_wiped_out === "number" && <p className={s.fact}>{risk.text}</p>}
        {warnings.map((w) => <p key={w} className={s.warning}>{w}</p>)}
      </div>
    </Panel>
  );
}

interface Limit { id: string; label: string; limit: number | null; now: number | null; room: number | null }

/** How far each price can move before the margin is gone. */
export function BreakEven({ answer, unit, stale, route }: Props) {
  const rows = useMemo((): Limit[] => {
    const now = (id: string) => answer.lines.find((l) => l.id === id)?.value[unit] ?? null, { freight, destination, origin } = answer.break_even;
    const row = (id: string, label: string, limit: number | null, way: 1 | -1): Limit => { const n = now(id); return { id, label, limit, now: n, room: limit === null || n === null ? null : (limit - n) * way }; };
    return [row("freight", "Highest freight", freight[unit], 1), row("destination", "Lowest destination price", destination[unit], -1), row("origin", "Highest origin price (netback)", origin[unit], 1)];
  }, [answer, unit]);
  const columns = useMemo((): Column<Limit>[] => [
    { id: "label", header: "Break-even", width: 150, grow: 1, value: (r) => r.label },
    { id: "limit", header: "Limit", about: "At this price the margin is zero", unit: UNITS[unit], hideUnit: true, width: 64, strong: true, value: (r) => r.limit },
    { id: "now", header: "Now", unit: UNITS[unit], hideUnit: true, width: 64, value: (r) => r.now },
    { id: "room", header: "Room", about: "How far it can move against you before the margin is gone", unit: UNITS[unit], hideUnit: true, width: 64, change: true, value: (r) => r.room },
  ], [unit]);
  // A highest freight below zero is a sum, not a rate that anybody can pay. Say what it means.
  return <Panel title="Break-even prices" unit={UNITS[unit]} classes={answer.data_class} hug stale={stale} file={`${route}, break-even prices`} footer={answer.break_even.freight.bbl! < 0 ? "At this destination price, no freight rate makes the move pay." : undefined}><DataTable label="Break-even prices" columns={columns} rows={rows} rowKey={(r) => r.id} /></Panel>;
}

interface GridRow { freight: number; margins: number[]; now: boolean }

const FREIGHT = 72, EACH = 56;
/**
 * The margin at other freight rates and sale prices, with as many sale prices around today's as fit. The deal on the worksheet is in bold.
 * The unit is the one of the answer, so old figures never stand under a new unit.
 */
export function Grid({ answer, stale, route }: Omit<Props, "unit">) {
  const [measure, size] = useSize<HTMLDivElement>(), reach = Math.max(1, Math.floor(((size.width || Infinity) - FREIGHT - EACH) / EACH / 2));
  const { grid } = answer, unit = keyOf(grid.unit), middle = useMemo(() => {
    const at = answer.lines.find((l) => l.id === "destination")?.value[unit] ?? 0, gaps = grid.destination.map((d) => Math.abs(d - at));
    return gaps.indexOf(Math.min(...gaps));
  }, [answer, grid, unit]);
  const rows = useMemo(() => {
    const freight = answer.lines.find((l) => l.id === "freight")?.value[unit] ?? 0, gaps = grid.freight.map((f) => Math.abs(f - freight)), nearest = gaps.indexOf(Math.min(...gaps));
    return grid.freight.map((f, i): GridRow => ({ freight: f, margins: grid.margin[i] ?? [], now: i === nearest }));
  }, [answer, grid, unit]);
  const columns = useMemo((): Column<GridRow>[] => [
    { id: "freight", header: "Freight", unit: UNITS[unit], hideUnit: true, width: FREIGHT, value: (r) => r.freight, cell: (r) => <span className={cx(s.freight, r.now && s.here)}>{money(r.freight, unit)}</span> },
    ...grid.destination.flatMap((d, i): Column<GridRow>[] => (Math.abs(i - middle) > reach ? [] : [{
      id: String(i), header: money(d, unit), group: "Destination price", unit: UNITS[unit], hideUnit: true, width: EACH, grow: 1, strong: i === middle, value: (r) => r.margins[i], tone: (r) => ((r.margins[i] ?? 0) < 0 ? "low" : undefined),
      cell: (r) => <span className={r.now && i === middle ? s.here : undefined}>{num(r.margins[i], UNITS[unit])}</span>,
    }])),
  ], [grid, unit, middle, reach]);
  return <Panel title="Margin by freight and destination price" unit={UNITS[unit]} classes={answer.data_class} hug stale={stale} file={`${route}, margin by freight and destination price`}><div ref={measure}><DataTable label="Margin by freight and destination price" columns={columns} rows={rows} rowKey={(r) => String(r.freight)} /></div></Panel>;
}

/** The effect of one small change at a time. */
export function Moves({ answer, unit, stale, route }: Props) {
  const columns = useMemo((): Column<Answer["sensitivities"][number]>[] => [
    { id: "label", header: "If one thing changes", width: 250, grow: 1, value: (r) => r.label },
    { id: "value", header: "Margin", unit: UNITS[unit], hideUnit: true, width: 84, change: true, value: (r) => r.value[unit] },
  ], [unit]);
  return <Panel title="What moves the margin" unit={UNITS[unit]} classes={answer.data_class} stale={stale} file={`${route}, what moves the margin`}><DataTable label="What moves the margin" columns={columns} rows={answer.sensitivities} rowKey={(r) => r.id} /></Panel>;
}

/** The same costs, if there are any, against the prices of every day in five years. */
export function PastDays({ history, loaded, stale, route, onPick }: { history: NonNullable<Answer["history"]>; loaded: string; stale: boolean; route: string; onPick: (date: string) => void }) {
  const lines = useMemo(() => [{ ...history.line, colour: "--current" as const, width: 1.5 }], [history]);
  return (
    <Panel title="This move on past days" unit={history.line.unit} classes={history.line.data_class} stale={stale} source="EIA daily spot prices and the costs above" date={`to ${day(loaded)}`} footer="EIA daily spot prices and the costs above. A click on a day loads the barrel on that day." file={`${route}, past days`}>
      <p className={s.past}>{history.text}</p>
      <LineChart label={`${history.line.name}, daily, five years`} lines={lines} zero onPickDate={onPick} />
    </Panel>
  );
}
