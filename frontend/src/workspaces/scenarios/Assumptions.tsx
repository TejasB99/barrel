import { useMemo, type ReactNode } from "react";
import type { Schema } from "@/api/client";
import { parseRef } from "@/app/lineage";
import { useParam } from "@/app/params";
import { change } from "@/app/scenario";
import { useApp } from "@/app/store";
import { ClassTag, cx, DataTable, day, NumberBox, num, Panel, period, TextButton, useSize, withUnit, type Column } from "@/ui";
import { responsesOf, useForms, type Forms } from "./data";
import { homeOf, putAssumption, type Home, type Range } from "./edit";
import { figureOf } from "./Fields";
import { SOURCE, type Part } from "./shared";
import type { Fields, Response, Shock } from "./words";
import s from "./scenarios.module.css";

export type Assumption = Schema<"ScenarioAssumption">;
const GROUPS: Record<string, string> = { shock: "Shocks", refining: "Refineries", demand: "Demand", response: "Responses", stocks: "Tanks", baseline: "Baseline" }, ORDER = Object.keys(GROUPS);

/** The central value where it is kept in a field of a shock or a response: its limits, and what it goes back to. */
export interface Centre { original: number; min?: number; max?: number; step?: number; digits?: number; stored?: (value: number) => number | null; note?: ReactNode }

/** Decimals for a value in a box: four figures say enough, and what the reader typed stays as it is. */
const digitsOf = (v: number) => (String(Math.abs(Number(v.toPrecision(4)))).split(".")[1] ?? "").length;
const exact = (v: number, unit: string) => num(v, unit, digitsOf(v));
/** One number of decimals for the three values of a row. Whole ones have none, and what the reader changed keeps its own. */
const digitsFor = ({ low, central, high, unit, changed }: Assumption) => { const all = [low, central, high], most = Math.max(...all.map(digitsOf)); return changed ? Math.min(most, 2) : Math.min(most, unit === "MMbbl" || unit === "times" ? 2 : unit === "kb/d" && central >= 100 ? 0 : 1); };
const stepOf = ({ unit, central }: Assumption) => (unit === "days" ? 1 : 10 ** Math.max(-2, Math.floor(Math.log10(Math.abs(central) || 1)) - 1));

interface Props {
  rows: Assumption[];
  stale: boolean;
  /** Why the chosen assumption cannot change right now. */
  isLocked?: (id: string) => boolean;
  centre?: (a: Assumption) => Centre | undefined;
  onChange: (id: string, value: Range) => void;
  source: string;
  date: string;
}

/** Width that the table needs to say where each value comes from. In less, only the chosen one says it, and so does the CSV file. */
const WIDE = 760;

/** Every assumption in one table, and beside it the chosen one, ready to change. */
export function Assumptions({ rows, stale, isLocked, centre, onChange, source, date }: Props) {
  const [box, size] = useSize<HTMLDivElement>(), isWide = size.width - 321 >= WIDE, [pick, setPick] = useParam("pick", ""), sorted = useMemo(() => [...rows].sort((a, b) => ORDER.indexOf(a.group) - ORDER.indexOf(b.group)), [rows]), chosen = sorted.find((a) => a.id === pick) ?? sorted[0];
  const columns = useMemo((): Column<Assumption>[] => {
    const value = (id: "low" | "central" | "high", header: string, about: string): Column<Assumption> => ({ id, header, about, width: 58, value: (a) => a[id], unit: (a) => a.unit, text: (a) => num(a[id], a.unit, digitsFor(a)), strong: id === "central" });
    return [
      { id: "name", header: "Assumption", width: 330, grow: 1, value: (a) => a.label },
      value("low", "Low", "The low end of the range that BARREL tests"), value("central", "Central", "The value in the scenario"), value("high", "High", "The high end of the range that BARREL tests"),
      { id: "unit", header: "Unit", width: 52, align: "left", value: (a) => a.unit },
      { id: "class", header: "Class", width: 44, align: "left", value: (a) => a.data_class, cell: (a) => <ClassTag of={a.data_class} /> },
      { id: "basis", header: "Where it comes from", width: 120, grow: 2, align: "left", value: (a) => a.basis, cell: (a) => <span className={s.cut} data-tip={a.basis}>{a.basis}</span> },
    ];
  }, []), shown = useMemo(() => (isWide ? columns : columns.filter((c) => c.id !== "basis")), [columns, isWide]);
  return (
    <div ref={box} className={cx(s.beside, size.width < 760 && s.below)}>
      <Panel title="Assumptions" classes={[...new Set(rows.map((a) => a.data_class))]} note={`${rows.length} in this result`} stale={stale} source={source} date={date} hideFooter>
        <DataTable label="Assumptions" columns={shown} fileColumns={columns} rows={sorted} rowKey={(a) => a.id} sectionOf={(a) => GROUPS[a.group] ?? a.group} selected={chosen?.id ?? null} follow onSelect={(a) => setPick(a.id)} weight={(a) => (a.changed ? "total" : undefined)} />
      </Panel>
      {chosen && <Editor key={chosen.id} a={chosen} stale={stale} isLocked={!!isLocked?.(chosen.id)} centre={centre?.(chosen)} onChange={(v) => onChange(chosen.id, v)} />}
    </div>
  );
}

function Editor({ a, stale, isLocked, centre, onChange }: { a: Assumption; stale: boolean; isLocked: boolean; centre?: Centre; onChange: (value: Range) => void }) {
  const { unit, low, central, high, original } = a, own = centre?.original ?? original?.central ?? central, step = stepOf(a), isMoved = Math.abs(central - own) > 1e-9, isRanged = !!original && (Math.abs(original.low - low) > 1e-9 || Math.abs(original.high - high) > 1e-9);
  // What equals BARREL's own value is stored as nothing, so that it follows the data and does not count as changed.
  const stored = (id: "low" | "central" | "high", v: number) => (id === "central" && centre ? (centre.stored?.(v) ?? null) : original && v === original[id] ? null : v);
  const box = (id: "low" | "central" | "high", label: string, value: number, min: number | null | undefined, max: number | null | undefined, isOwn: boolean) => (
    <label><span>{label}</span><NumberBox label={`${label} value: ${a.label}`} value={value} width={62} disabled={isLocked} changed={isOwn} min={min ?? undefined} max={max ?? undefined} step={(id === "central" && centre?.step) || step} digits={(id === "central" && centre?.digits) || digitsOf(value)} onChange={(v) => v !== null && onChange({ [id]: stored(id, v) })} /></label>
  );
  return (
    <Panel title="Selected assumption" classes={a.data_class} stale={stale} padded>
      <div className={s.words2}>
        <strong>{a.label}</strong>
        <div className={s.range}>
          {box("low", "Low", low, a.least, central, isRanged && original.low !== low)}
          {box("central", "Central", central, centre ? centre.min : a.least, centre ? centre.max : a.most, isMoved)}
          {box("high", "High", high, central, a.most, isRanged && original.high !== high)}
          <span>{unit}</span>
        </div>
        {(isMoved || isRanged) && !isLocked && (
          <p>{isMoved ? `The central value was ${withUnit(own, unit, digitsOf(own))}.` : `BARREL's range is ${exact(original!.low, unit)} to ${withUnit(original!.high, unit, digitsOf(original!.high))}.`} <TextButton onClick={() => onChange({ low: null, high: null, ...(isMoved && { central: centre ? stored("central", own) : null }) })}>Put back</TextButton></p>
        )}
        {isLocked && <p>The responses are being worked out again. You can change them in a moment.</p>}
        <p>{a.basis}{a.in_band && " The range is part of the 80% band."}</p>
        {a.refs.length > 0 && <p className={s.sources}>Open the reports: {a.refs.map((ref, i) => { const p = parseRef(ref); return <span key={ref}>{i > 0 && ", "}<TextButton onClick={() => useApp.getState().explain(ref)}>{p ? period(p.period, p.body.startsWith("W") ? "W" : "M") : "source"}</TextButton></span>; })}</p>}
        {centre?.note}
      </div>
    </Panel>
  );
}

/** The assumptions of the scenario on screen. The value of a shock or a response is stored in the shock or the response itself. */
export function AssumptionsTab({ result, stale, state }: Part) {
  const forms = useForms(state), [, setRow] = useParam("row", ""), { spec } = state, isOwn = !!spec?.responses;
  if (!spec || !forms) return null;
  const centre = (a: Assumption): Centre | undefined => {
    const home = homeOf(a.id, spec, result), figure = home && figureIn(home, forms, state, result);
    return home && figure ? { original: figure.original, min: figure.min, max: figure.max, step: figure.step, digits: figure.digits, stored: figure.stored, note: <p><TextButton onClick={() => setRow(home.id)}>{home.list === "shock" ? "Open the shock" : "Open the response"}</TextButton></p> } : undefined;
  };
  return (
    <Assumptions rows={result.assumptions} stale={stale} centre={centre} isLocked={(id) => stale && !isOwn && id.startsWith("response.")} source={SOURCE} date={`Stocks to ${day(result.baseline.origin)}`}
      onChange={(id, value) => change(state, (x) => {
        // A value with a field of its own and a range around it are two changes, stored in two places.
        const { central, ...range } = value, moved = "central" in value ? putAssumption(x, result, id, { central }) : x;
        return Object.keys(range).length ? putAssumption(moved, result, id, range) : moved;
      })} />
  );
}

function figureIn(home: Home, forms: Forms, state: Part["state"], result: Part["result"]) {
  const { options } = forms, all = home.item as unknown as Fields;
  const field = home.list === "shock" ? options.shocks.find((x) => x.type === home.item.type)?.fields.find((f) => f.name === home.field) : options.response_fields.find((f) => f.name === home.field);
  const known = home.list === "shock" ? forms.shock(home.item as Shock) : forms.response(home.item as Response, responsesOf(state.spec!, result).find((x) => x.spec.id === home.id)?.used, state.spec!.horizon_days);
  return field ? figureOf(field, all, known) : null;
}
