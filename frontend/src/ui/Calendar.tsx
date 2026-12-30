import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { addDays, monthEnd } from "@/app/periods";
import { cx } from "./cx";
import { IconButton } from "./controls";
import { day, month } from "./format";
import s from "./Calendar.module.css";

type Level = "days" | "months" | "years";
interface CalendarProps {
  /** What the user is choosing: a month, a week that ends on a Friday, or a single day. */
  unit: "month" | "week" | "day";
  value: string;
  min: string;
  max: string;
  onPick: (date: string) => void;
}

const MONTHS = Array.from({ length: 12 }, (_, i) => month(`2000-${String(i + 1).padStart(2, "0")}-15`).slice(0, 3));
const yearOf = (iso: string) => Number(iso.slice(0, 4)), monthOf = (iso: string) => Number(iso.slice(5, 7)) - 1;
const inYear = (y: number) => [`${y}-01-01`, `${y}-12-31`] as const;

/** Choose a period. Click the heading to move out to months, then years, for a quick jump far back. */
export function Calendar({ unit, value, min, max, onPick }: CalendarProps) {
  const base: Level = unit === "month" ? "months" : "days";
  const [level, setLevel] = useState<Level>(base);
  const [view, setView] = useState({ year: yearOf(value), month: monthOf(value) });
  const grid = useRef<HTMLDivElement>(null), moved = useRef(false);

  const decade = Math.floor(view.year / 12) * 12;
  const turn = (step: number) => setView((v) => {
    if (level === "years") return { ...v, year: v.year + step * 12 };
    if (level === "months") return { ...v, year: v.year + step };
    const m = v.year * 12 + v.month + step;
    return { year: Math.floor(m / 12), month: ((m % 12) + 12) % 12 };
  });
  const span = level === "years" ? [`${decade}-01-01`, `${decade + 11}-12-31`] : level === "months" ? inYear(view.year) : [monthEnd(view.year, view.month - 1), monthEnd(view.year, view.month)];
  const title = level === "years" ? `${decade} to ${decade + 11}` : level === "months" ? String(view.year) : `${MONTHS[view.month]} ${view.year}`;

  // Start with the focus on the chosen period, and keep it in the grid after a keyboard move.
  useEffect(() => {
    const cells = grid.current;
    (cells?.querySelector<HTMLElement>("[aria-current=date]") ?? (moved.current ? cells?.querySelector<HTMLElement>("button:not(:disabled)") : null))?.focus({ preventScroll: true });
    moved.current = false;
  }, [level, view]);

  const key = (e: KeyboardEvent) => {
    const across = level === "days" ? (unit === "week" ? 1 : 7) : 4;
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: across, ArrowUp: -across }[e.key];
    if (e.key === "PageDown" || e.key === "PageUp") { e.preventDefault(); moved.current = true; return turn(e.key === "PageDown" ? 1 : -1); }
    if (!step) return;
    e.preventDefault();
    const cells = [...grid.current!.querySelectorAll<HTMLButtonElement>("button:not(:disabled)")], next = cells.indexOf(document.activeElement as HTMLButtonElement) + step;
    if (cells[next]) cells[next].focus();
    else { moved.current = true; turn(step > 0 ? 1 : -1); }
  };

  const first = `${view.year}-${String(view.month + 1).padStart(2, "0")}-01`, weekday = new Date(`${first}T00:00:00Z`).getUTCDay();
  // EIA's week runs from Saturday to Friday, so the date that names it comes last.
  const start = addDays(first, unit === "week" ? -((weekday + 1) % 7) : -((weekday + 6) % 7));
  return (
    <div className={s.calendar} onKeyDown={key}>
      <div className={s.head}>
        <IconButton small icon="left" label="Earlier" disabled={span[0]! < min} onClick={() => turn(-1)} />
        <button type="button" className={s.title} disabled={level === "years"} aria-live="polite" onClick={() => setLevel(level === "days" ? "months" : "years")}>{title}</button>
        <IconButton small icon="right" label="Later" disabled={span[1]! >= max} onClick={() => turn(1)} />
      </div>
      <div ref={grid} className={level === "days" ? s.days : s.months}>
        {level === "years" && Array.from({ length: 12 }, (_, i) => decade + i).map((y) => (
          <button key={y} type="button" className={s.cell} disabled={inYear(y)[1] < min || inYear(y)[0] > max} aria-current={y === yearOf(value) ? "date" : undefined}
            onClick={() => { setView({ ...view, year: y }); setLevel("months"); }}>{y}</button>
        ))}
        {level === "months" && MONTHS.map((name, m) => {
          const end = monthEnd(view.year, m), opening = `${end.slice(0, 7)}-01`;
          return (
            <button key={name} type="button" className={s.cell} disabled={end < min || (unit === "month" ? end > max : opening > max)} aria-current={end.slice(0, 7) === value.slice(0, 7) ? "date" : undefined}
              onClick={() => { if (unit === "month") return onPick(end); setView({ year: view.year, month: m }); setLevel("days"); }}>{name}</button>
          );
        })}
        {level === "days" && (unit === "week" ? ["Sa", "Su", "Mo", "Tu", "We", "Th", "Fr"] : ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]).map((d) => <span key={d}>{d}</span>)}
        {level === "days" && unit === "week" && Array.from({ length: 6 }, (_, w) => addDays(start, w * 7 + 6)).filter((friday) => addDays(friday, -6) <= monthEnd(view.year, view.month) && monthOf(friday) === view.month).map((friday) => (
          <button key={friday} type="button" className={s.week} disabled={friday < min || friday > max} aria-current={friday === value ? "date" : undefined} aria-label={`Week ending ${day(friday)}`} onClick={() => onPick(friday)}>
            {Array.from({ length: 7 }, (_, i) => <i key={i}>{Number(addDays(friday, i - 6).slice(8))}</i>)}
          </button>
        ))}
        {level === "days" && unit === "day" && Array.from({ length: 42 }, (_, i) => addDays(start, i)).map((d) => (
          <button key={d} type="button" className={cx(s.cell, monthOf(d) !== view.month && s.outside)} disabled={d < min || d > max} aria-current={d === value ? "date" : undefined} aria-label={day(d)} onClick={() => onPick(d)}>{Number(d.slice(8))}</button>
        ))}
      </div>
    </div>
  );
}
