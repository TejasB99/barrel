import { create } from "zustand";

/** Weeks of history for each second on the clock. */
export const SPEEDS = [4, 8, 16] as const;
export type Speed = (typeof SPEEDS)[number];

/**
 * Time on the map while the reader plays or drags it. Then only the map moves: the shared date stays, because every
 * change of it asks the server for new figures. When the reader stops, the shared date takes over and `week` clears.
 */
interface Clock {
  /** Position in the playback answer. It may lie between two weeks. Null: the map shows the shared date. */
  week: number | null;
  playing: boolean;
  /** The reader holds the slider. */
  held: boolean;
  speed: Speed;
}

export const useClock = create<Clock>()(() => ({ week: null, playing: false, held: false, speed: 8 }));

/** Between two pictures. The map does not need more than 30 a second, and the chip needs a rest. */
const PAUSE_MS = 1000 / 31;

/** Run until the last week, or until the function that this returns is called. A screen with its own time control gives its own speed. */
export function runClock(last: number, onEnd: () => void, speedNow: () => number = () => useClock.getState().speed): () => void {
  let raf = 0, before = performance.now();
  const tick = (now: number) => {
    raf = requestAnimationFrame(tick);
    if (now - before < PAUSE_MS) return;
    // A tab in the background gets no pictures. Time must not leap when it comes back.
    const seconds = Math.min((now - before) / 1000, 0.25), { week } = useClock.getState();
    before = now;
    if (week === null) return;
    const next = Math.min(week + seconds * speedNow(), last);
    useClock.setState({ week: next });
    if (next === last) { cancelAnimationFrame(raf); onEnd(); }
  };
  raf = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(raf);
}

/** Leave history at once and show the shared date. */
export const stopClock = () => useClock.setState({ week: null, playing: false, held: false });
