import { useEffect, useMemo, useRef, useState, type PointerEvent, type ReactNode } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useShortcut } from "@/app/keys";
import { parseRef } from "@/app/lineage";
import { useVocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { Button, Segmented, day, useSize, withUnit } from "@/ui";
import { Icon } from "@/ui/icons";
import { dateOf, weekOf } from "../data";
import { SPEEDS, runClock, stopClock, useClock, type Speed } from "./clock";
import s from "./hud.module.css";

const PLAY = "M5 3.2v9.6L12.6 8z", PAUSE = "M5.2 3.5v9M10.8 3.5v9";
/** Keyboard steps in a row count as one move: the figures load when the reader stops. */
const REST_MS = 450;

type Playback = Schema<"Playback">;

/** Weekly stocks behind the slider: those of the chosen region, or of the country if EIA has none for it. */
function useStocks(regions: Schema<"RegionsResponse"> | null) {
  const region = useApp((a) => a.region), vocab = useVocab();
  const own = regions?.regions.find((r) => r.id === region && r.stocks?.ref), found = own ?? regions?.regions.find((r) => r.id === "US");
  const key = found?.stocks?.ref ? parseRef(found.stocks.ref)?.body : undefined;
  const { data, isPlaceholderData } = useApi("/api/series", { keys: key ?? "", start: "2016-01-01" }, { enabled: !!key });
  const line = key && !isPlaceholderData ? data?.lines[0] : undefined;
  return line && found && regions ? { line, name: `${vocab.region(found.id)?.short ?? found.short} ${(vocab.product(regions.product)?.short ?? "").toLowerCase()} stocks` } : null;
}

/**
 * Ten years of weeks along the bottom of the map. While time runs only the map moves. When it stops, the date on screen
 * becomes the shared date, and every other screen follows.
 */
export function TimeBar({ data, regions, gap, children }: {
  data: Playback | null;
  regions: Schema<"RegionsResponse"> | null;
  /** Why there is no history for this product. */
  gap?: string;
  /** Controls of the screen, at the right end. */
  children?: ReactNode;
}) {
  const at = useApp((a) => a.at), { week, playing, speed } = useClock(), stocks = useStocks(regions);
  const [track, size] = useSize<HTMLDivElement>(), [over, setOver] = useState<number | null>(null), timer = useRef(0), shared = useRef(at);
  const last = data ? data.dates.length - 1 : 0, rest = data ? weekOf(data, at) : 0, shown = Math.min(Math.floor(week ?? rest), last);

  const settle = (to: number) => {
    clearTimeout(timer.current);
    if (!data) return stopClock();
    shared.current = dateOf(data, to);
    useClock.setState({ week: to, playing: false, held: false });
    useApp.getState().set({ at: shared.current });
  };
  const latest = useRef(settle);
  useEffect(() => { latest.current = settle; });

  const toggle = () => {
    if (!data) return;
    if (playing) return settle(shown);
    const from = week ?? rest;
    useClock.setState({ week: from >= last ? 0 : from, playing: true, held: false });
  };
  const drag = (to: number) => {
    clearTimeout(timer.current);
    useClock.setState({ week: to, playing: false, held: true });
    timer.current = window.setTimeout(() => latest.current(to), REST_MS);
  };
  useShortcut(" ", playing ? "Stop the history on the map" : "Play ten years of history on the map", toggle, !!data);

  useEffect(() => (playing && last ? runClock(last, () => latest.current(last)) : undefined), [playing, last]);
  // Somebody chose another date, for example in the top bar. It wins over the clock.
  useEffect(() => { if (at !== shared.current) { shared.current = at; stopClock(); } }, [at]);
  useEffect(() => () => { clearTimeout(timer.current); stopClock(); }, []);

  const x = (i: number) => (last ? (i / last) * size.width : 0);
  const drawing = useMemo(() => (data && stocks && size.width ? draw(data.dates, stocks.line, size.width) : null), [data, stocks?.line, size.width]);
  const years = useMemo(() => (data ? data.dates.flatMap((d, i) => (i > 0 && d.slice(0, 4) !== data.dates[i - 1]!.slice(0, 4) ? [{ year: d.slice(0, 4), i }] : [])) : []), [data]);
  const point = (e: PointerEvent<HTMLElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    setOver(Math.max(0, Math.min(last, Math.round(((e.clientX - box.left) / box.width) * last))));
  };
  const read = over ?? shown, value = data && stocks ? stocks.line.values[stocks.line.dates.indexOf(data.dates[read]!)] : null;

  return (
    <div className={s.time} role="group" aria-label="Time">
      <button type="button" className={s.play} disabled={!data} aria-label={playing ? "Stop" : "Play ten years of history"} data-tip={playing ? "Stop here (Space)" : "Play ten years of history (Space)"} onClick={toggle}>
        <Icon path={playing ? PAUSE : PLAY} size={16} />
      </button>
      <div className={s.speed} data-tip="Weeks of history in one second">
        <Segmented<`${Speed}`> small label="Weeks a second" value={`${speed}`} onChange={(v) => useClock.setState({ speed: Number(v) as Speed })} options={SPEEDS.map((v) => ({ value: `${v}`, label: `${v}` }))} />
        <span>weeks/s</span>
      </div>
      <div ref={track} className={s.track} onPointerMove={point} onPointerLeave={() => setOver(null)}>
        {data ? (
          <>
            <svg width={size.width} height={size.height} aria-hidden="true">
              {drawing && <path d={drawing.area} className={s.past} style={{ clipPath: `inset(0 ${Math.max(0, size.width - x(shown)).toFixed(1)}px 0 0)` }} />}
              {years.map(({ year, i }) => <g key={year}><path d={`M${x(i).toFixed(1)} 0V46`} className={s.year} />{size.width / years.length > 34 && <text x={x(i) + 4} y={42}>{year}</text>}</g>)}
              {drawing && <path d={drawing.line} className={s.stocks} />}
              {over !== null && over !== shown && <path d={`M${x(over).toFixed(1)} 0V46`} className={s.over} />}
              <path d={`M${x(shown).toFixed(1)} 0V46`} className={s.now} />
            </svg>
            <p className={s.reading} data-side={x(read) > size.width / 2 ? "left" : "right"}>
              {stocks ? <>{stocks.name}{over !== null || week !== null ? <>, {day(data.dates[read]!)}: <b>{withUnit(value, stocks.line.unit)}</b></> : null}</> : null}
            </p>
            <input type="range" min={0} max={last} step={1} value={shown} aria-label="Week on the map" aria-valuetext={`Week to ${day(data.dates[shown]!)}`}
              onChange={(e) => drag(Number(e.target.value))} onPointerUp={() => { if (useClock.getState().held) settle(shown); }} onBlur={() => { if (useClock.getState().held) settle(shown); }} />
          </>
        ) : <p className={s.reading}>{gap ?? "Loading the history"}</p>}
      </div>
      <div className={s.when}>
        <b>{data ? day(data.dates[shown]!) : at ? day(at) : ""}</b>
        {data && (shown < last || week !== null) ? <Button quiet small onClick={() => settle(last)}>Latest</Button> : <span>latest week</span>}
      </div>
      {children && <div className={s.foot}>{children}</div>}
    </div>
  );
}

/** The line keeps clear of the words above it and of the years below it. */
const TOP = 18, BOTTOM = 32;
/** The line and the area under it, on the weeks of the slider. A gap in the figures stays a gap. */
function draw(weeks: readonly string[], line: Schema<"Line">, width: number) {
  const at = new Map(line.dates.map((d, i) => [d, line.values[i] ?? null])), values = weeks.map((d) => at.get(d) ?? null);
  const known = values.filter((v) => v !== null), low = Math.min(...known), high = Math.max(...known), last = weeks.length - 1;
  if (!known.length) return null;
  let path = "", area = "", start = 0, open = false;
  const x = (i: number) => ((i / last) * width).toFixed(1);
  values.forEach((v, i) => {
    if (v !== null) {
      const at = `${x(i)} ${(BOTTOM - ((v - low) / (high - low || 1)) * (BOTTOM - TOP)).toFixed(1)}`;
      if (!open) start = i;
      path += `${open ? "L" : "M"}${at}`;
      area += open ? `L${at}` : `M${x(i)} 46L${at}`;
      open = true;
    }
    if (open && (v === null || i === last)) { area += `L${x(v === null ? i - 1 : i)} 46H${x(start)}Z`; open = false; }
  });
  return { line: path, area };
}
