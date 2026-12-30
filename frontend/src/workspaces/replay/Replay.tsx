import { memo, useCallback, useDeferredValue, useMemo, useState } from "react";
import { useMeta, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { periodAt } from "@/app/periods";
import { useApp } from "@/app/store";
import type { OwnHistory } from "@/map/data";
import { MapStage } from "@/map/MapStage";
import { Button, day, Empty, ErrorNote, inSentence, MethodNotes, moment, Segmented, Skeleton, SplitPane } from "@/ui";
import { cx } from "@/ui/cx";
import { useArrival, useBlind, useFrames, useTime, type Subject } from "./data";
import { drawingOf, stormsOf } from "./facts";
import { FigureChart, FigureList } from "./Figures";
import { openingDate, sharedDate, type Frames } from "./time";
import { TimeStrip } from "./TimeStrip";
import s from "./replay.module.css";

/** The map draws itself. It must not follow every change around it. */
const Stage = memo(MapStage);
const Chart = memo(FigureChart), List = memo(FigureList);
const NO_STORMS = () => [];

/** The market week by week. The date on screen comes first, then the map, one figure over time, all figures, and the news. */
export function Replay({ subject, onChoose, onAutopsy }: { subject: Subject; onChoose: () => void; onAutopsy: () => void }) {
  const { library, period, event, isLost } = subject;
  useArrival(subject);
  const isBlind = useBlind(), hasDate = useApp((a) => a.asOf !== null || a.at !== null), { query, frames, stale } = useFrames(period, isBlind, hasDate);
  const open = frames && period ? Math.max(0, frames.dates.findLastIndex((d) => d <= period.open)) : 0, time = useTime(frames, isBlind, open), { i, go } = time;
  const [line, setLine] = useParam("line", "stocks"), region = useApp((a) => a.region), product = useApp((a) => a.product), vocab = useVocab(), [pointed, setPointed] = useState<string | null>(null);
  // While time runs, the date and the map come first and the panels beside them a moment later. On the way back they never wait: they would show a week that is still to come.
  const late = useDeferredValue(i), k = i === null || late === null ? i : Math.min(i, late);
  // A market without the figure that the reader chose shows its stocks.
  const drawn = useMemo(() => (frames && k !== null ? drawingOf(frames, region, line, k, isBlind) ?? drawingOf(frames, region, "stocks", k, isBlind) : null), [frames, region, line, k, isBlind]);
  const pick = useCallback((d: string) => { if (frames) go(frames.dates.findIndex((x) => x >= d)); }, [frames, go]);
  const lit = pointed ?? (drawn?.id.startsWith("route:") ? drawn.id.slice("route:".length) : null);

  const start = period?.start, history = useMemo((): OwnHistory | null => (start ? { data: frames, storms: frames ? stormsOf(frames) : NO_STORMS, asOf: start } : null), [frames, start]);
  const setMode = (blind: boolean) => { if (period) useApp.getState().set(frames && i !== null ? sharedDate(frames, i, blind) : openingDate(period.open, blind)); };

  if (library.error) return <ErrorNote error={library.error} onRetry={() => void library.refetch()} />;
  if (isLost || (library.data && !period)) {
    return (
      <Empty title={isLost ? "This event is not in the library" : "There are no weeks to replay"} action={<><Button onClick={onChoose}>Choose an event or dates</Button>{event && <Button quiet onClick={onAutopsy}>Open its autopsy</Button>}</>}>
        {isLost ? "The link may be older than the library." : event ? "The event has not begun yet, or EIA has published no week since then." : "The first week must come before the last one, and EIA must have published it."}
      </Empty>
    );
  }
  const problem = query.error && !query.isFetching ? query.error : null, isRefused = !!problem && problem.status >= 400 && problem.status < 500;
  // A product without weekly stocks has nothing to replay in any weeks. The one that it belongs to has, or one that the event touched.
  const isStocked = (id: string) => (vocab.product(id)?.stock_regions.length ?? 0) > 1, other = isStocked(product) ? undefined : [vocab.product(product)?.parent ?? "", ...(event?.products ?? []), "DISTILLATE"].find(isStocked), name = other && vocab.product(other)?.name;
  const way = !isRefused ? undefined : name ? <Button onClick={() => useApp.getState().set({ product: other })}>Show {inSentence(name)}</Button> : <Button onClick={onChoose}>Choose an event or other dates</Button>;
  return (
    <div className={s.replay}>
      <Moment frames={frames} i={i} isBlind={isBlind} onMode={setMode} stale={stale} hasFailed={!!problem} />
      <div className={s.main}>
        {problem ? <ErrorNote error={problem} onRetry={() => void query.refetch()} title={isRefused ? "There is nothing to replay" : undefined} action={way} /> : (
          <SplitPane id="replay" initial={0.56} min={[420, 400]}>
            <Stage preset="replay" height="100%" history={history} scenario={null} highlight={lit} />
            {frames && k !== null ? (
              <SplitPane id="replay-side" direction="column" initial={0.42} min={[180, 150]}>
                <Chart frames={frames} i={k} isBlind={isBlind} drawn={drawn} main={event ? event.id : null} code={event?.code ?? null} onPickDate={isBlind ? undefined : pick} stale={stale} />
                <List frames={frames} i={k} isBlind={isBlind} drawn={drawn} onLine={setLine} onGo={go} onPoint={setPointed} stale={stale} />
              </SplitPane>
            ) : <Loading />}
          </SplitPane>
        )}
      </div>
      <TimeStrip frames={frames} time={time} isBlind={isBlind} open={open} />
    </div>
  );
}

function Loading() {
  return <div className={s.loading}><p role="status">Collecting the figures of each week. The first time takes up to half a minute.</p><Skeleton rows={12} /></div>;
}

/** A mark beside a day that EIA does not state. The tip gives the reason in the words of the server. */
const UNSURE: Record<string, string | undefined> = { latest: "at the latest", news: "from news reports", rule: "usual day" };

/** The week on screen, when its report came out, and what that report said. */
function Moment({ frames, i, isBlind, onMode, stale, hasFailed }: { frames: Frames | null; i: number | null; isBlind: boolean; onMode: (blind: boolean) => void; stale: boolean; hasFailed: boolean }) {
  const vocab = useVocab(), bases = useMeta().data?.release_bases, product = useApp((a) => a.product), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), has = frames !== null && i !== null;
  const basis = has ? frames.release_basis[i]! : "", aside = UNSURE[basis];
  return (
    <header className={cx(s.moment, stale && s.dim)} aria-label="The week on screen">
      <div className={s.when}>
        <b>{has ? `Week to ${day(frames.dates[i]!)}` : at ? `Week to ${day(periodAt(at, "W"))}` : asOf ? `As of ${day(asOf)}` : "Loading"}</b>
        <span data-tip={aside && `When the report came out: ${bases?.[basis]}.`}>
          {has ? <>{isBlind ? `Known on ${moment(frames.clocks[i]!, "America/New_York", true)}` : `With hindsight. Published on ${day(frames.released[i]!)}`}{aside && ` (${aside})`}</> : "\u00a0"}
        </span>
      </div>
      <p className={s.headline}>{has ? frames.headlines[i] : hasFailed ? "" : `Loading ${inSentence(vocab.product(product)?.name ?? "")}`}</p>
      <MethodNotes parts={[{ title: "What this replay shows", lines: [frames?.mode_note, frames?.revised_note] }, { title: "What to know about it", lines: frames?.notes }]} />
      <Segmented label="What the replay shows" value={isBlind ? "blind" : "research"} onChange={(v) => onMode(v === "blind")} options={[
        { value: "blind", label: "Blind", tip: frames?.mode === "blind" ? frames.mode_note : "Only what was public on the date on screen." },
        { value: "research", label: "Research", tip: frames?.mode === "research" ? frames.mode_note : "Everything, with later figures marked as hindsight." },
      ]} />
    </header>
  );
}
