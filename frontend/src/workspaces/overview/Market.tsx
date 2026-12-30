import { lazy, Suspense, type ReactNode } from "react";
import { Boundary } from "@/app/Boundary";
import { useParam } from "@/app/params";
import { Button, Empty, Segmented, SplitPane, useSize } from "@/ui";
import { Changes } from "./Changes";
import { bandFor, linesFor, sharesFor, WIDE } from "./facts";
import { PriceLine } from "./PriceLine";
import { Regions } from "./Regions";
import { Watching } from "./Watching";
import s from "./overview.module.css";

// The map loads beside the tables and has a boundary of its own, so the figures are there first and never depend on it.
const MapStage = lazy(async () => ({ default: (await import("@/map/MapStage")).MapStage }));
/** The room of the map before it is there. The way to the brief stands where it will stay. */
const Room = ({ views, children }: { views: ReactNode; children?: ReactNode }) => <div className={s.room} aria-busy={!children || undefined}>{views}{children}</div>;

/**
 * What matters now. Reading order: the map (where stocks stand against normal, what moves, what is out of the ordinary), then
 * the regions in figures, then what the last report changed beside the watchlist, and one line of prices at the foot.
 */
export function Market({ switcher }: { switcher: ReactNode }) {
  const [box, { width, height }] = useSize<HTMLDivElement>(), [list, setList] = useParam<"changes" | "watch">("list", "changes");
  const shares = sharesFor(width), views = <div className={s.views}>{switcher}</div>, choose = <Segmented small label="List" value={list} onChange={setList} options={[{ value: "changes", label: "Changes" }, { value: "watch", label: "Watchlist" }]} />;
  return (
    <div className={s.market}>
      <h1 className="sr">Overview of the market</h1>
      <div ref={box} className={s.main}>
        {height > 0 && (
          <SplitPane id="overview" direction="column" initial={1 - (bandFor(height) + 1) / height} min={[240, 124]}>
            <Boundary instead={(again) => <Room views={views}><Empty title="The map stopped working" action={<Button icon="reset" onClick={again}>Try again</Button>}>The figures below do not depend on it.</Empty></Room>}>
              <Suspense fallback={<Room views={views} />}><MapStage preset="overview" corner={views} /></Suspense>
            </Boundary>
            <SplitPane id="overview.band" initial={shares.regions} min={[330, 420]}>
              <Regions room={linesFor(height)} />
              {width < WIDE ? (list === "watch" ? <Watching switcher={choose} /> : <Changes switcher={choose} />)
                : <SplitPane id="overview.lists" initial={shares.changes} min={[420, 340]}><Changes /><Watching /></SplitPane>}
            </SplitPane>
          </SplitPane>
        )}
      </div>
      <PriceLine />
    </div>
  );
}
