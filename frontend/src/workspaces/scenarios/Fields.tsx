import { useEffect, useId, useMemo, useState, type ReactNode } from "react";
import type { Schema } from "@/api/client";
import { useOpener } from "@/app/useOpener";
import { Calendar, Checkbox, Combobox, cx, day, Icon, IconButton, NumberField, Popover, Segmented, Select, TextButton, type Option } from "@/ui";
import { entered, FLOW_NAME, flowBehind, inputDigits, type Fields, type Options, type Shock } from "./words";
import s from "./scenarios.module.css";

type Spec = Schema<"ScenarioField">;

/** A label with a control at its right end, in the rhythm of `NumberField`. */
export function Line({ label, tip, isChanged, foot, children }: { label: string; tip?: string | null; isChanged?: boolean; foot?: ReactNode; children: ReactNode }) {
  return (
    <div className={cx(s.line, isChanged && s.changed)}>
      <span className={s.lineLabel} data-tip={tip || undefined}>{label}</span>{children}
      {foot && <div className={s.lineFoot}>{foot}</div>}
    </div>
  );
}

/** A day, chosen from a calendar. */
export function DateField({ label, tip, value, original, min, max, onChange }: { label: string; tip?: string | null; value: string; original: string; min: string; max: string; onChange: (date: string) => void }) {
  const box = useOpener(), isChanged = value !== original;
  return (
    <Line label={label} tip={tip} isChanged={isChanged} foot={isChanged && <>Default {day(original)} <TextButton onClick={() => onChange(original)}>Reset</TextButton></>}>
      <button type="button" className={s.date} aria-label={`${label}: ${day(value)}`} {...box.button}><Icon name="calendar" size={12} />{day(value)}</button>
      {box.open && <Popover anchor={box.anchor} onClose={box.close} label={label}><Calendar unit="day" value={value} min={min} max={max} onPick={(d) => { box.close(); box.anchor.current?.focus(); onChange(d); }} /></Popover>}
    </Line>
  );
}

/** One line of text. It counts when the user presses Enter or leaves the field. */
export function TextField({ label, tip, value, placeholder, onChange, wide }: { label: string; tip?: string | null; value: string; placeholder?: string; onChange: (text: string) => void; wide?: boolean }) {
  const [text, setText] = useState(value), id = useId();
  useEffect(() => setText(value), [value]);
  const commit = () => { if (text.trim() !== value) onChange(text.trim()); };
  return (
    <div className={cx(s.line, wide && s.wide)}>
      <label className={s.lineLabel} htmlFor={id} data-tip={tip || undefined}>{label}</label>
      <input id={id} className={s.text} value={text} maxLength={80} placeholder={placeholder} autoComplete="off" spellCheck={false} onChange={(e) => setText(e.target.value)} onBlur={commit} onKeyDown={(e) => { if (e.key === "Enter") commit(); }} />
    </div>
  );
}

/** What the form knows beyond the fields themselves. */
export interface Known {
  options: Options;
  plants: Option[];
  /** The values that "Reset" brings back: those of the scenario this one was made from, or BARREL's defaults. */
  before?: Fields;
  /** BARREL's own figure for a field that may stay empty. */
  usual: (name: string) => number | null | undefined;
}

const tenth = (x: number) => Math.round(x * 10) / 10;
/** BARREL's own figure with the decimals that the unit has on screen: 303 and not 302.938 kb/d. */
const neat = (x: number, unit: string) => (unit === "kb/d" && Math.abs(x) >= 100 ? Math.round(x) : tenth(x));
/** Where BARREL's own figure for an empty field comes from. */
const ownValue = (name: string, all: Fields): string => name === "utilization_pct" ? "the region's average over four weeks" : name === "limit_kbd" ? (all.type === "demand" ? "1% of demand" : "half of the room in five years")
  : name === "max_days" ? "to the end of the scenario" : name === "capacity_kbd" ? "BARREL's example" : "BARREL's value";
const STEP: Record<string, number> = { "kb/d": 10, "%": 1, days: 1, points: 1 };

/** One field of a shock or a response, drawn from the server's description of it. */
export function Field({ spec, all, known, onChange }: { spec: Spec; all: Fields; known: Known; onChange: (patch: Fields) => void }) {
  const { name, kind, title, about, choices } = spec, value = all[name], set = (v: unknown) => onChange({ [name]: v }), first = known.before?.[name] ?? spec.default;
  if (kind === "switch") return <div className={s.line}><Checkbox checked={!!value} onChange={set}>{title}</Checkbox></div>;
  if (kind === "text") return <TextField label={title} tip={about} value={String(value ?? "")} placeholder={known.options.shocks.find((x) => x.type === all.type)?.name} onChange={(t) => set(t || (spec.optional ? null : ""))} />;
  if (kind === "date") {
    const { first_start: min, last_day: max, default_start: usual } = known.options;
    return <DateField label={title} tip={about} value={String(value ?? usual)} original={String(first ?? usual)} min={min} max={max} onChange={set} />;
  }
  if (kind === "refinery") {
    return (
      <Line label={title}>
        <Combobox label={title} width={180} clearable value={(value as string | null) ?? null} options={known.plants} placeholder="Any plant, by size" onChange={(id) => onChange({ [name]: id, capacity_kbd: id ? null : known.before?.capacity_kbd ?? known.usual("capacity_kbd") })} />
      </Line>
    );
  }
  if (kind === "refineries") return <Plants title={title} tip={about} chosen={(value as string[] | null) ?? []} plants={known.plants} onChange={set} />;
  if (kind === "choice") {
    const list = spec.optional ? [{ value: "", label: "BARREL's choice" }, ...choices.map((c) => ({ value: c.id, label: c.label }))] : choices.map((c) => ({ value: c.id, label: c.label }));
    return <Line label={title} tip={about} isChanged={known.before && value !== known.before[name]}><Select label={title} width={180} value={String(value ?? "")} options={list} onChange={(v) => set(v || null)} /></Line>;
  }
  return <Amount spec={spec} all={all} known={known} onChange={onChange} />;
}

/** The figure in a field: its limits, what "Reset" brings back, and how to store a new value. Null while BARREL's own value is not known. */
export function figureOf(spec: Spec, all: Fields, known: Known) {
  const { name, optional } = spec, isSize = name === "size", share = isSize && all.unit === "%", unit = isSize ? String(all.unit) : (spec.unit ?? ""), flow = isSize ? flowBehind(all as unknown as Shock, known.options) : null;
  const worked = known.usual(name), usual = typeof worked === "number" ? neat(worked, unit) : worked, own = all[name] as number | null | undefined, given = known.before?.[name] as number | null | undefined, isConverted = isSize && !!known.before && known.before.unit !== all.unit;
  // The first size may be in the other unit. It is then shown as the same amount in this one.
  const before = isConverted && flow && typeof given === "number" ? tenth(share ? (100 * given) / flow : (flow * given) / 100) : given;
  const original = optional ? before ?? usual ?? own : before ?? (spec.default as number | null), value = own ?? original, isBarrels = !!optional && typeof before !== "number";
  if (typeof value !== "number" || typeof original !== "number") return null;
  return {
    value, original, unit, flow, share, isBarrels, min: (share ? spec.pct_low : spec.low) ?? undefined, max: (share ? spec.pct_high : spec.high) ?? undefined, step: STEP[unit] ?? 1, digits: spec.kind === "whole number" ? 0 : inputDigits(value) === undefined ? 1 : undefined,
    /** BARREL's own value is stored as nothing, so that it follows the data. */
    stored: (v: number) => (isBarrels && name !== "capacity_kbd" && v === usual ? null : v),
  };
}

/** A figure. An empty optional one shows the value that BARREL uses, and typing over it makes it the user's own. */
function Amount({ spec, all, known, onChange }: { spec: Spec; all: Fields; known: Known; onChange: (patch: Fields) => void }) {
  const { name, title } = spec, figure = figureOf(spec, all, known);
  if (!figure) return null;
  const { value, original, unit, flow, share, isBarrels, min, max, step, digits, stored } = figure;
  const what = FLOW_NAME[(all as unknown as Shock).type];
  const source = flow && what ? (share ? `${entered(Math.round((flow * Math.abs(value)) / 100), "kb/d")} of ${what}` : `${entered(tenth((100 * Math.abs(value)) / flow), "%")} of ${what}`) : isBarrels ? ownValue(name, all) : "";
  return (
    <>
      <NumberField label={title} value={value} original={original} source={source} {...{ unit, min, max, step, digits }} onChange={(v) => onChange({ [name]: stored(v) })} />
      {name === "size" && (
        <Line label="Size as">
          <Segmented small label="Unit of the size" value={String(all.unit) as "kb/d" | "%"} options={[{ value: "kb/d", label: "kb/d" }, { value: "%", label: "% of baseline" }]}
            onChange={(u) => { const same = flow ? (u === "%" ? (100 * value) / flow : (flow * value) / 100) : u === "%" ? Math.sign(value) * 10 : Math.sign(value) * 100, [least, most] = u === "%" ? [spec.pct_low, spec.pct_high] : [spec.low, spec.high]; onChange({ unit: u, size: Math.min(most ?? Infinity, Math.max(least ?? -Infinity, tenth(same))) }); }} />
        </Line>
      )}
    </>
  );
}

function Plants({ title, tip, chosen, plants, onChange }: { title: string; tip?: string | null; chosen: string[]; plants: Option[]; onChange: (ids: string[]) => void }) {
  const left = useMemo(() => plants.filter((p) => !chosen.includes(p.value)), [plants, chosen]);
  return (
    <Line label={title} tip={tip}>
      <Combobox label="Add a refinery" width={180} value={null} options={left} placeholder={chosen.length ? "Add another" : "A share of the region"} onChange={(id) => id && onChange([...chosen, id])} />
      {chosen.length > 0 && <ul className={s.chosen}>{chosen.map((id) => { const name = plants.find((p) => p.value === id)?.label ?? id; return <li key={id}><span data-tip-cut={name}>{name}</span><IconButton small icon="close" label={`Take out ${name}`} onClick={() => onChange(chosen.filter((x) => x !== id))} /></li>; })}</ul>}
    </Line>
  );
}
