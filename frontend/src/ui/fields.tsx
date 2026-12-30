import { useEffect, useId, useState, type KeyboardEvent, type ReactNode } from "react";
import { cx } from "./cx";
import { num } from "./format";
import s from "./fields.module.css";

interface AssumptionProps {
  label: string;
  value: number;
  onChange: (value: number) => void;
  unit?: string;
  /** What the value was before the user touched it. Shown next to the field, with a way back. */
  original: number;
  /** Where the default comes from, such as "EIA-820, 2026" or "Assumption: typical spot rate". */
  source: ReactNode;
  min?: number;
  max?: number;
  step?: number;
  /** Decimals to show. Left out, the field shows as many as the value has, up to four. */
  digits?: number;
  disabled?: boolean;
}

/** Accepts "1,250", "-5", a true minus sign and spaces. Returns null for anything that is not a number. */
export function parseNumber(text: string): number | null {
  const clean = text.replace(/[\s,\u00a0]/g, "").replace(/\u2212/g, "-");
  return /^[-+]?(\d+\.?\d*|\.\d+)$/.test(clean) ? Number(clean) : null;
}

/** Decimals a value needs, up to four. A field shows what was entered: "14" stays "14" and "14.25" is not rounded. */
const places = (value: number) => (String(Number(Math.abs(value).toFixed(4))).split(".")[1] ?? "").length;
const written = (value: number, unit: string, digits = places(value)) => num(value, unit, digits);
const rounded = (value: number, step: number) => Number((Math.round(value / step) * step).toFixed(8));

function useEntry({ value, onChange, unit = "", min, max, step = 1, digits }: AssumptionProps) {
  const [text, setText] = useState<string | null>(null);      // null while the field shows the saved value
  useEffect(() => setText(null), [value]);
  const typed = text === null ? value : parseNumber(text);
  const range = min !== undefined && max !== undefined ? `Enter a value from ${written(min, unit, digits)} to ${written(max, unit, digits)}.`
    : min !== undefined ? `Enter ${written(min, unit, digits)} or more.` : max !== undefined ? `Enter ${written(max, unit, digits)} or less.` : "";
  const problem = typed === null ? "Enter a number." : (min !== undefined && typed < min) || (max !== undefined && typed > max) ? range : null;
  const commit = () => { if (text !== null && !problem && typed !== null && typed !== value) onChange(typed); if (!problem) setText(null); };
  const nudge = (by: number) => {
    const next = rounded((typed ?? value) + by, step);
    onChange(Math.min(max ?? Infinity, Math.max(min ?? -Infinity, next)));
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Enter") commit();
    else if (e.key === "Escape" && text !== null) { e.preventDefault(); setText(null); }
    else if (e.key === "ArrowUp") { e.preventDefault(); nudge(e.shiftKey ? step * 10 : step); }
    else if (e.key === "ArrowDown") { e.preventDefault(); nudge(e.shiftKey ? -step * 10 : -step); }
  };
  return { shown: text ?? written(value, unit, digits), problem, setText, commit, onKeyDown };
}

function Foot({ props, problem }: { props: AssumptionProps; problem: string | null }) {
  const { value, original, onChange, unit = "", digits, source, disabled } = props;
  return (
    <div className={s.foot}>
      {problem ? <span className={s.problem} role="alert">{problem}</span> : <><span>Default {written(original, unit, digits)}</span><span>{source}</span></>}
      {value !== original && !disabled && <button type="button" className={s.reset} onClick={() => onChange(original)}>Reset</button>}
    </div>
  );
}

/** An editable assumption. Arrow keys change it by one step, Shift and an arrow by ten. */
export function NumberField(props: AssumptionProps) {
  const id = useId(), entry = useEntry(props);
  return (
    <div className={cx(s.field, props.value !== props.original && s.changed)}>
      <label className={s.label} htmlFor={id}>{props.label}</label>
      <span className={cx(s.entry, entry.problem && s.bad)}>
        <input id={id} inputMode="decimal" autoComplete="off" value={entry.shown} disabled={props.disabled} aria-invalid={!!entry.problem}
          onChange={(e) => entry.setText(e.target.value)} onFocus={(e) => e.target.select()} onBlur={entry.commit} onKeyDown={entry.onKeyDown} />
        {props.unit && <span className={s.unit}>{props.unit}</span>}
      </span>
      <Foot props={props} problem={entry.problem} />
    </div>
  );
}

interface BoxProps extends Pick<AssumptionProps, "unit" | "min" | "max" | "step" | "digits" | "disabled"> {
  /** Read aloud. The words beside the box name it for everybody else. */
  label: string;
  /** Null shows an empty box with the placeholder in grey. */
  value: number | null;
  /** Null when the reader empties the box: use what stood there before. */
  onChange: (value: number | null) => void;
  placeholder?: string;
  /** The reader changed it. */
  changed?: boolean;
  tip?: string;
  /** Room for the figure, in pixels. */
  width?: number;
  /** 20 px high, for a line of a table. */
  small?: boolean;
}

/** One number in a table or in a row of inputs. The caller names it, says what stood there before and offers the way back. */
export function NumberBox({ label, value, onChange, unit = "", min = -Infinity, max = Infinity, step = 1, digits, placeholder, changed, tip, width = 48, small, disabled }: BoxProps) {
  const [text, setText] = useState<string | null>(null), show = (n: number) => written(n, unit, digits);
  useEffect(() => setText(null), [value]);
  const typed = text === null ? value : text.trim() ? parseNumber(text) : null, isEmpty = text !== null && !text.trim();
  const problem = text === null || isEmpty ? null : typed === null ? "Enter a number." : typed >= min && typed <= max ? null : min > -Infinity && max < Infinity ? `Enter a value from ${show(min)} to ${show(max)}.` : typed < min ? `Enter ${show(min)} or more.` : `Enter ${show(max)} or less.`;
  const commit = () => { if (problem) return; setText(null); if (text !== null && typed !== value) onChange(typed); };
  const key = (e: KeyboardEvent<HTMLInputElement>) => {
    const box = e.currentTarget;
    if (e.key === "Enter") { commit(); requestAnimationFrame(() => box.select()); }
    else if (e.key === "Escape" && text !== null) { e.preventDefault(); setText(null); requestAnimationFrame(() => box.select()); }
    else if ((e.key === "ArrowUp" || e.key === "ArrowDown") && typeof typed === "number") { e.preventDefault(); onChange(Math.min(max, Math.max(min, rounded(typed + step * (e.key === "ArrowUp" ? 1 : -1) * (e.shiftKey ? 10 : 1), step)))); }
  };
  return (
    <span className={cx(s.box, small && s.low, changed && s.own, problem && s.bad)} data-tip={problem ?? tip}>
      <input aria-label={label} inputMode="decimal" autoComplete="off" spellCheck={false} style={{ width }} value={text ?? (value === null ? "" : show(value))} placeholder={placeholder} disabled={disabled} aria-invalid={!!problem || undefined}
        onChange={(e) => setText(e.target.value)} onFocus={(e) => e.target.select()} onBlur={commit} onKeyDown={key} />
      {unit && <span className={s.unit}>{unit}</span>}
      {problem && <span className="sr" role="alert">{problem}</span>}
    </span>
  );
}

/**
 * An assumption with a known range. The thin mark on the track is the default. `compact` puts it on one line for a row of
 * a table: the caller then names the row, says where the defaults come from once, and gives one way back for all of them.
 */
export function Slider(props: AssumptionProps & { min: number; max: number; compact?: boolean }) {
  const id = useId(), entry = useEntry(props), { min, max, step = 1, value, original, onChange, unit = "", digits, compact } = props;
  const share = Math.min(1, Math.max(0, (original - min) / (max - min || 1)));
  return (
    <div className={cx(s.field, value !== original && s.changed, compact && s.compact)}>
      <label className={compact ? "sr" : s.label} htmlFor={id}>{props.label}</label>
      <span className={cx(s.entry, s.plain, entry.problem && s.bad)}>
        <input id={id} inputMode="decimal" autoComplete="off" value={entry.shown} disabled={props.disabled} aria-invalid={!!entry.problem}
          onChange={(e) => entry.setText(e.target.value)} onFocus={(e) => e.target.select()} onBlur={entry.commit} onKeyDown={entry.onKeyDown} />
        {unit && <span className={s.unit}>{unit}</span>}
      </span>
      <span className={s.track}>
        {/* The thumb is 8 px wide, so its centre travels from 4 px to the width minus 4 px. */}
        <span className={s.default} style={{ left: `calc(4px + (100% - 8px) * ${share})` }} />
        <input type="range" aria-label={props.label} aria-valuetext={written(value, unit, digits)} min={min} max={max} step={step} value={value} disabled={props.disabled} onChange={(e) => onChange(Number(e.target.value))} />
      </span>
      {(!compact || entry.problem) && <Foot props={props} problem={entry.problem} />}
    </div>
  );
}
