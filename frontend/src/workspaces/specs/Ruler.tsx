import { memo, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { addDays } from "@/app/periods";
import { Button, cx, day as dayName, IconButton, shortDay } from "@/ui";
import { Swatch } from "./LimitMap";
import type { LimitClass, RuleMap } from "./data";
import { limitColour } from "./limits";
import { DayButton } from "./pickers";
import { blockOf, dayAt, daysIn, middleOf, placeOf, stepMonth, today } from "./when";
import s from "./specs.module.css";

interface RulerProps {
  map: RuleMap;
  classes: ReadonlyMap<string, LimitClass>;
  year: number;
  day: string;
  now: string;
  range: { first: string; last: string };
  /** Days that the list of dates points at. */
  mark: { start: string; end: string } | null;
  /** Width of the axis in pixels, so that marks beside each other can share one place to point at. */
  width: number;
  /** While the reader drags: the map follows, and nothing else asks the server. */
  onDrag: (day: string | null) => void;
  /** The day that the reader settled on. With `soon`, wait for the next key first. */
  onPick: (day: string, soon?: boolean) => void;
  onTurn: (step: 1 | -1) => void;
}

/**
 * The year as a slider. The height of each colour is the share of US demand under that limit, so the season shows as a
 * block that grows and shrinks. It stands on the months of the calendar below, and both have the same line for the day.
 */
export function Ruler({ map, classes, year, day, now, range, mark, width, onDrag, onPick, onTurn }: RulerProps) {
  const box = useRef<HTMLDivElement>(null), dragged = useRef<string | null>(null), pressed = useRef(0), [isHeld, setHeld] = useState(false);
  const at = `${(middleOf(day, year) * 100).toFixed(3)}%`, inRange = (d: string) => (d < range.first ? range.first : d > range.last ? range.last : d);

  const find = (e: PointerEvent) => { const r = box.current!.getBoundingClientRect(); return inRange((e.target as HTMLElement).dataset?.day ?? dayAt((e.clientX - r.left) / r.width, year)); };
  const down = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    setHeld(true);
    pressed.current = e.clientX;
    onDrag((dragged.current = find(e)));
  };
  // A hand is never quite still. Until it really moves, a click on a mark stays on the day of the mark.
  const move = (e: PointerEvent) => { if (dragged.current && Math.abs(e.clientX - pressed.current) > 3) { pressed.current = -1e4; onDrag((dragged.current = find(e))); } };
  const up = () => { if (dragged.current) onPick(dragged.current); dragged.current = null; setHeld(false); };
  const cancel = () => { if (dragged.current) onDrag(null); dragged.current = null; setHeld(false); };
  const key = (e: KeyboardEvent) => {
    const by = e.shiftKey ? 7 : 1;
    const next = { ArrowRight: () => addDays(day, by), ArrowUp: () => addDays(day, by), ArrowLeft: () => addDays(day, -by), ArrowDown: () => addDays(day, -by), PageUp: () => stepMonth(day, 1), PageDown: () => stepMonth(day, -1), Home: () => `${year}-01-01`, End: () => `${year}-12-31` }[e.key];
    if (!next || e.ctrlKey || e.metaKey || e.altKey) return;
    e.preventDefault();
    onPick(inRange(next()), true);
  };

  return (
    <div className={s.ruler}>
      <div className={s.when}>
        <div className={s.steps}>
          <IconButton small icon="left" label="Back to the last change of a limit ( [ )" onClick={() => onTurn(-1)} />
          <DayButton label="Choose the day on screen" day={day} range={range} onPick={onPick} />
          <IconButton small icon="right" label="On to the next change of a limit ( ] )" onClick={() => onTurn(1)} />
          {day !== now && <Button quiet small data-tip={`Show ${dayName(now)}`} onClick={() => onPick(inRange(now))}>{now === today() ? "Today" : shortDay(now)}</Button>}
        </div>
        <span className={s.hint}>Share of US demand by limit</span>
      </div>
      <div ref={box} className={cx(s.strip, isHeld && s.held)} role="slider" tabIndex={0} aria-label="Day of the year" aria-valuemin={1} aria-valuemax={daysIn(year)} aria-valuenow={Math.round(placeOf(day, year) * daysIn(year)) + 1} aria-valuetext={dayName(day)}
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={cancel} onKeyDown={key}>
        <Season spans={map.spans} classes={classes} year={year} />
        <Turns turns={map.turns} year={year} width={width} />
        {mark && <i className={s.marked} style={blockOf(mark, year)} />}
        <i className={s.needle} style={{ left: at }} />
        <b className={s.flag} style={{ left: `clamp(18px, ${at}, calc(100% - 18px))` }}>{shortDay(day)}</b>
      </div>
    </div>
  );
}

/** The tightest limits stand at the bottom, so their height can be read from the line below them. */
const Season = memo(function Season({ spans, classes, year }: { spans: RuleMap["spans"]; classes: ReadonlyMap<string, LimitClass>; year: number }) {
  return spans.map((span) => (
    <span key={span.start} className={s.span} style={blockOf(span, year)}>
      {span.classes.flatMap(({ id, share }) => { const c = classes.get(id); return c && share.value && (c.e10 !== null || id === "unknown") ? [{ c, share: share.value }] : []; }).sort((a, b) => a.c.order - b.c.order)
        .map(({ c, share }) => <span key={c.id} style={{ height: `${share}%` }}><Swatch tone={limitColour(c)} className={s.fills} /></span>)}
    </span>
  ));
});

/** The days on which a limit changes. Two that lie closer than a pointer can tell share one place, and a click there goes to the first. */
const Turns = memo(function Turns({ turns, year, width }: { turns: RuleMap["turns"]; year: number; width: number }) {
  const groups = useMemo(() => {
    const out: { at: number; days: string[]; text: string[] }[] = [];
    for (const { date, text } of turns) {
      const at = placeOf(date, year), last = out.at(-1);
      if (last && (at - last.at) * width < 9) { last.days.push(date); last.text.push(text); } else out.push({ at, days: [date], text: [text] });
    }
    return out;
  }, [turns, year, width]);
  return groups.map((g) => (
    <span key={g.days[0]} className={s.turn} style={{ left: `${g.at * 100}%` }} data-day={g.days[0]} data-tip={g.text.join("\n")}>
      {g.days.map((d) => <i key={d} style={{ left: (placeOf(d, year) - g.at) * width + 4 }} />)}
    </span>
  ));
});
