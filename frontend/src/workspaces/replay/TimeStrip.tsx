import { useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { useShortcut } from "@/app/keys";
import { textWidth } from "@/charts/axis";
import { useClock } from "@/map/hud/clock";
import { Button, day, IconButton, LinkButton, month, Popover, publisher, Segmented, shortDay, shortMonth, useSize } from "@/ui";
import { Icon } from "@/ui/icons";
import { SPEEDS, type Time } from "./data";
import { marksOf, newsUntil, whenOf, type News } from "./facts";
import { nextNews, type Frames } from "./time";
import s from "./time.module.css";

/** The id of the strip. It takes the focus after the reader chose something to replay, so that the keys of the replay work at once. */
export const TIME = "replay-time";
const PLAY = "M5 3.2v9.6L12.6 8z", PAUSE = "M5.2 3.5v9M10.8 3.5v9";
const LANE = 17, PAD = 12;
/** Rows for the names of events. With hindsight there are more of them. */
const lanesFor = (isBlind: boolean) => (isBlind ? 2 : 3);

interface Props { frames: Frames | null; time: Time; isBlind: boolean; /** The week to which Reset goes back. */ open: number }

/** The one time control: it moves the map, the chart, the figures and the news together. */
export function TimeStrip({ frames, time, isBlind, open }: Props) {
  const { i, last, playing, speed, setSpeed, go, step, toggle } = time, ready = frames !== null && i !== null, next = ready ? nextNews(frames.events, i) : null;
  const toNews = () => { if (next !== null) go(next); }, reset = () => go(open);
  useShortcut(" ", playing ? "Stop the replay" : "Play the replay", toggle, ready);
  useShortcut("[", "Back one week", () => step(-1), ready);
  useShortcut("]", "Forward one week", () => step(1), ready);
  useShortcut("n", "Go to the next news", toNews, next !== null);
  useShortcut("0", "Reset the replay to its first week", reset, ready);
  return (
    <section id={TIME} tabIndex={-1} className={s.strip} aria-label="Time">
      <div className={s.controls}>
        <IconButton icon="left" label="Back one week ( [ )" disabled={!ready || i === 0} onClick={() => step(-1)} />
        <button type="button" className={s.play} disabled={!ready} onClick={toggle} data-tip={playing ? "Stop here (Space)" : i === last ? "Play again from the start (Space)" : "Play (Space)"}><Icon path={playing ? PAUSE : PLAY} />{playing ? "Pause" : "Play"}</button>
        <IconButton icon="right" label="Forward one week ( ] )" disabled={!ready || i === last} onClick={() => step(1)} />
        <Segmented small label="Weeks in one second" value={`${speed}`} onChange={(v) => setSpeed(Number(v))} options={SPEEDS.map((v) => ({ value: `${v}`, label: `${v}`, tip: v === 1 ? "One week in one second" : `${v} weeks in one second` }))} />
        <span className={s.unit}>weeks a second</span>
        <Button small quiet icon="reset" disabled={!ready || (i === open && !playing)} onClick={reset} data-tip="Back to the week on which the replay opened (0)">Reset</Button>
        <Button small quiet disabled={next === null} onClick={toNews} data-tip={next === null ? (ready ? "Nothing new became public in the weeks that remain." : undefined) : "Go to the next week in which something became public (N)"}>Next news</Button>
        <span className={s.count}>{ready ? `Week ${i + 1} of ${last + 1}` : ""}</span>
      </div>
      <Track frames={frames} time={time} isBlind={isBlind} />
      <NewsLines frames={frames} i={i} isBlind={isBlind} isPlaying={playing} />
      <p className={s.note}>{frames ? frames.revised_note : "\u00a0"}</p>
    </section>
  );
}

/** The weeks from left to right, with the events on them. Drag it, or use the arrow keys. */
function Track({ frames, time: { i, last, drag, go }, isBlind }: Pick<Props, "frames" | "time" | "isBlind">) {
  const LANES = lanesFor(isBlind), AXIS = LANES * LANE, [box, size] = useSize<HTMLDivElement>(), width = size.width, isReady = frames !== null && i !== null && width > 0;
  const x = useMemo(() => (n: number) => PAD + (last ? n / last : 0) * Math.max(0, width - 2 * PAD), [last, width]);
  const events = frames?.events, marks = useMemo(() => (events && i !== null && width ? marksOf(events, i, isBlind, x, width - 4, LANES, (t) => textWidth(t, 11)) : []), [events, i, isBlind, x, width, LANES]);
  const months = useMemo(() => {
    if (!frames || !width) return [];
    const all = frames.dates.flatMap((d, n) => (n > 0 && d.slice(0, 7) !== frames.dates[n - 1]!.slice(0, 7) ? [{ d, n }] : [])), gap = (width / Math.max(1, last)) * 4.35, every = [1, 2, 3, 6, 12].find((k) => gap * k >= 34) ?? 12;
    return all.filter(({ d }) => (Number(d.slice(5, 7)) - 1) % every === 0).map(({ d, n }) => ({ n, text: d.slice(5, 7) === "01" ? d.slice(0, 4) : shortMonth(d), isYear: d.slice(5, 7) === "01" }));
  }, [frames, width, last]);

  // The marker follows the clock by itself, thirty times a second. The rest of the strip changes once a week.
  const now = useRef<HTMLElement>(null), past = useRef<SVGRectElement>(null);
  useLayoutEffect(() => {
    if (!isReady) return;
    const put = () => {
      const { week } = useClock.getState();
      if (week === null) return;
      const at = x(Math.min(week, last));
      if (now.current) now.current.style.transform = `translateX(${at}px)`;
      past.current?.setAttribute("width", `${Math.max(0, at - PAD)}`);
    };
    put();
    return useClock.subscribe(put);
  }, [isReady, x, last]);

  return (
    <div ref={box} className={s.track} style={{ height: AXIS + 24 }}>
      {isReady && (
        <>
          <svg width={width} height={AXIS + 24} aria-hidden="true">
            <rect ref={past} x={PAD} y={AXIS + 4} height={3} className={s.past} />
            <path d={`M${PAD} ${AXIS + 5.5}H${width - PAD}`} className={s.rule} />
            {months.map(({ n, text, isYear }) => <g key={n} data-year={isYear}><path d={`M${x(n).toFixed(1)} ${AXIS + 6}v4`} className={s.tick} /><text x={x(n)} y={AXIS + 20} textAnchor="middle">{text}</text></g>)}
          </svg>
          <i ref={now} className={s.now} />
          <input type="range" min={0} max={last} step={1} value={i} aria-label="Week on screen" aria-valuetext={`Week to ${day(frames.dates[i]!)}`} onChange={(e) => drag(Number(e.target.value))} />
          {marks.map(({ event, from, to, lane, room }) => (
            <button key={event.id} type="button" className={s.mark} data-later={from > i} data-case={event.kind === "market"} data-bare={lane === null} style={{ left: x(from), top: lane === null ? AXIS : lane * LANE + 1, width: Math.max(room, 8), "--span": to === null ? "0px" : `${Math.max(2, x(to) - x(from))}px` } as CSSProperties}
              onClick={() => go(from)} aria-label={`${event.title}, first public in the week to ${day(frames.dates[from]!)}`} data-tip={`${event.title}\n${event.first_public ? `First public on ${day(event.first_public)}` : `Known by ${day(frames.released[from]!)}`}`}>
              {lane !== null && <span>{event.title}</span>}
            </button>
          ))}
        </>
      )}
    </div>
  );
}

/** Two lines of news, so that the picture above never moves. What is new is bright. What came before is grey and stays until something new comes. */
const LINES = 2;
function NewsLines({ frames, i, isBlind, isPlaying }: Pick<Props, "frames" | "isBlind"> & { i: number | null; isPlaying: boolean }) {
  const button = useRef<HTMLButtonElement>(null), [open, setOpen] = useState(false);
  // The first week of a replay holds old news only.
  const all = useMemo(() => (frames && i !== null ? newsUntil(frames.events, i, isBlind) : []), [frames, i, isBlind]), fresh = i ? all.filter((n) => n.frame === i).length : 0, shown = all.slice(0, LINES);
  const head = !frames ? "News" : fresh ? `${isBlind ? "New this week" : "In this week"}${fresh > LINES ? `: ${fresh}` : ""}` : all.length ? (isBlind ? "Nothing new. Before:" : "Nothing this week. Before:") : "No news yet";
  return (
    <div className={s.news} aria-live={isPlaying ? "off" : "polite"}>
      <ul>
        {shown.map((n, k) => <li key={`${n.id} ${n.text}`} data-fresh={k < fresh}><b>{k === 0 ? head : k === fresh ? "Before:" : ""}</b><Item news={n} isBlind={isBlind} year={frames!.dates[i!]!.slice(0, 4)} /></li>)}
        {!all.length && <li><b>{head}</b>{frames && <p>{isBlind ? "Nothing about a documented event had become public by this week." : "No documented event had begun by this week."}</p>}</li>}
      </ul>
      {all.length > shown.length && <Button ref={button} small quiet aria-expanded={open} onClick={() => setOpen(!open)}>All {all.length} so far</Button>}
      {open && frames && (
        <Popover anchor={button} onClose={() => setOpen(false)} side="top" align="end" label="News up to the week on screen" className={s.all}>
          <h3>{isBlind ? `Public by ${day(frames.released[i ?? 0]!)}` : `Up to the week to ${day(frames.dates[i ?? 0]!)}`}</h3>
          <ul>{all.map((n, k) => <li key={`${n.id} ${n.date} ${n.text}`}>{n.id !== all[k - 1]?.id && <h4>{n.event}</h4>}<Item news={n} isBlind={isBlind} isListed /></li>)}</ul>
        </Popover>
      )}
    </div>
  );
}

/** One piece of news. It says when something came out later than the date it stands under, or what earlier month it is about. */
function Item({ news: n, isBlind, isListed, year }: { news: News; isBlind: boolean; /** In the list the event has a heading of its own. */ isListed?: boolean; /** The year on screen. News of another one names it. */ year?: string }) {
  const when = whenOf(n, isBlind), aside = !n.public || n.date === n.public ? "" : !isBlind ? `Public on ${day(n.public)}.` : n.date.slice(0, 7) !== n.public.slice(0, 7) ? `(${month(n.date)})` : "";
  return (
    <>
      <time dateTime={when}>{when.slice(0, 4) === year ? shortDay(when) : day(when)}</time>
      <p data-tip-cut={isListed ? undefined : `${n.event}. ${n.text} ${aside}`}>{!isListed && `${n.event}. `}{n.text}{aside && <em> {aside}</em>}</p>
      {n.url ? <LinkButton quiet small href={n.url} target="_blank" rel="noreferrer" data-tip={`Open the source: ${n.source}`}>{publisher(n.source!)}</LinkButton> : n.source && <span data-tip={n.source}>{publisher(n.source)}</span>}
    </>
  );
}
