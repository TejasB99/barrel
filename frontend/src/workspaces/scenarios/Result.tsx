import { lazy, Suspense, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { Boundary } from "@/app/Boundary";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { leaveScenario, of, runNow, scenarioGap, undo, useDrafts, type ScenarioState } from "@/app/scenario";
import { useApp } from "@/app/store";
import { Button, cx, day, delta, dimmed, Empty, ErrorNote, Panel, PanelGrid, shortDay, Skeleton, SplitPane, Tabs, TextButton, useSize } from "@/ui";
import { AssumptionsTab } from "./Assumptions";
import { Paths } from "./Charts";
import { BalanceTab, BarrelsTab, MatrixTab, SensitivityTab } from "./Tables";
import { usePlace } from "./data";
import { Facts } from "./Facts";
import { Past } from "./Past";
import { isTouched, onDay, TALL, type Part, type Place } from "./shared";
import { title } from "./words";
import s from "./scenarios.module.css";

// The map loads beside the answer and has a boundary of its own, so the figures are there first and never depend on it.
const MapStage = lazy(async () => ({ default: (await import("@/map/MapStage")).MapStage }));

export type Tab = "balance" | "matrix" | "barrels" | "assumptions" | "sensitivity";
const TABS: { value: Tab; label: string }[] = [
  { value: "balance", label: "Balance" }, { value: "matrix", label: "Regions and products" }, { value: "barrels", label: "Barrels lost and replaced" }, { value: "assumptions", label: "Assumptions" }, { value: "sensitivity", label: "What matters most" },
];

/** From this width on, the balance stays in view and another view of the result stands beside it. */
const ROOMY = 1800;

/** What the scenario does to the region and product on screen, then everywhere else. */
export function Result({ state }: { state: ScenarioState }) {
  const [box, size] = useSize<HTMLDivElement>(), isRoomy = size.width >= ROOMY;
  const place = usePlace(), vocab = useVocab(), gap = scenarioGap(vocab, place.product, place.region), { result, error, isCurrent, id } = state, [wanted, setTab] = useParam<Tab>("tab", "balance"), tab = isRoomy && wanted === "balance" ? "matrix" : wanted, canUndo = useDrafts((d) => !!d.drafts[id]?.past.length), [chosen, setPicked] = useParam("day", "");
  const props = { result: result!, place, stale: !isCurrent, state }, cell = result ? of(result.cells, place.region, place.product) : undefined;
  // The words and the charts come first. The map and the tables take longer to draw: they follow a moment later, and stay dimmed until then.
  const later = useDeferredValue(result) ?? result, side = { ...props, result: later!, stale: !isCurrent || later !== result };
  // The map follows the headline: the day of the largest gap, unless the reader picked another day on the charts.
  const picked = result?.dates.includes(chosen) ? chosen : "", date = picked || (isTouched(cell) ? cell.gap_date : result?.overlay.end) || "";
  if (error && !state.spec && error.status === 404) {
    return <div className={s.result}><Empty title="This scenario is not here" action={<Button onClick={leaveScenario}>Show a ready-made one</Button>}>{error.message}</Empty></div>;
  }
  if (error) {
    return <div className={s.result}><ErrorNote error={error} title={error.status >= 400 && error.status < 500 ? "The scenario cannot run like this" : undefined} onRetry={state.retry} action={canUndo && <Button icon="back" onClick={() => undo(id)}>Undo the last change</Button>} /></div>;
  }
  if (!result) return <div className={s.result}><Skeleton rows={16} /></div>;
  return (
    <div ref={box} className={s.result}>
      {state.asked !== state.spec && <Due id={id} />}
      <Words {...props} />
      <div className={s.rest}>
        {gap ? <Empty title="No scenario for this choice" action={<Button onClick={() => useApp.getState().set(gap.fix.patch)}>{gap.fix.label}</Button>}>{gap.reason}</Empty> : (
          <SplitPane id="scenarios" direction="column" initial={size.height > TALL ? 0.66 : 0.54} min={[230, 150]}>
            <PanelGrid columns="minmax(0, 1.5fr) minmax(0, 1fr)">
              <Paths {...props} isPartial={state.isPartial} day={picked || null} onDay={(d) => setPicked(d === cell?.gap_date ? null : d)} />
              <Impact {...side} date={date} isPicked={!!picked} onReset={() => setPicked(null)} />
            </PanelGrid>
            <div className={cx(s.views, isRoomy && s.two)}>
              {isRoomy && <BalanceTab {...side} />}
              <div className={s.tabbed}>
                <Tabs label="Details" value={tab} onChange={setTab} options={isRoomy ? TABS.slice(1) : TABS} />
                {tab === "matrix" ? <MatrixTab {...side} /> : tab === "barrels" ? <BarrelsTab {...side} /> : tab === "assumptions" ? <AssumptionsTab {...side} /> : tab === "sensitivity" ? <SensitivityTab {...side} /> : <BalanceTab {...side} />}
              </div>
            </div>
          </SplitPane>
        )}
      </div>
    </div>
  );
}

/** The reader runs scenarios by hand, so the figures below belong to the inputs before the last change. */
function Due({ id }: { id: string }) {
  const auto = useDrafts((d) => d.auto);
  return !auto && <p className={s.due} role="status">You changed the inputs, so the result below is out of date. <TextButton onClick={() => runNow(id)}>Run scenario</TextButton></p>;
}

/** The result in one sentence of the server, the facts behind it, and where the largest gap is if it is not here. */
function Words({ result, place, stale, state }: Part) {
  const reading = of(result.readings, place.region, place.product), { largest } = result, there = of(result.cells, largest.region, largest.product), set = useApp((a) => a.set), back = useWayToLargest(state, place);
  const auto = useDrafts((d) => d.auto), isElsewhere = isTouched(there) && (largest.region !== place.region || largest.product !== place.product);
  return (
    <div className={cx(s.words, dimmed(stale))} aria-live="polite" aria-busy={stale && (auto || state.isRunning)}>
      {reading && <p className={s.headline}>{reading.headline}</p>}
      {reading && <Facts facts={reading.facts} />}
      {isElsewhere && <p className={s.aside}>The largest gap is in {title(largest)}: {delta(there.gap, "MMbbl")} MMbbl on {shortDay(there.gap_date)}. <TextButton onClick={() => set({ region: largest.region, product: largest.product })}>Show it</TextButton></p>}
      {!isElsewhere && back && <p className={s.aside}>BARREL moved to the largest gap, because this scenario hardly touches {title(back)}. <TextButton onClick={() => set(back)}>Go back</TextButton></p>}
      <Past />
    </div>
  );
}

/** A scenario that was just chosen may not touch what is on screen. BARREL then moves to its largest gap, and remembers where the reader was. */
function useWayToLargest({ id, result, isCurrent }: ScenarioState, place: Place): Place | null {
  const seen = useRef(id), [back, setBack] = useState<(Place & { id: string }) | null>(null);
  useEffect(() => {
    if (!result || !isCurrent || seen.current === id) return;
    const isSame = id.startsWith("draft.") && id.endsWith(seen.current) || seen.current === "";
    seen.current = id;
    const here = of(result.cells, place.region, place.product), { region, product } = result.largest, there = of(result.cells, region, product);
    if (isSame || !here || !there?.changed || Math.abs(here.gap) >= 0.05 * Math.abs(there.gap)) return;
    setBack({ ...place, id });
    useApp.getState().set({ region, product });
  }, [id, result, isCurrent, place]);
  return back && back.id === id ? { region: back.region, product: back.product } : null;
}

/**
 * Where stocks and movements change on one day, on the map. A click on a region shows it here, without opening the side
 * panel. If the scenario leaves this product alone, the map has only the reported stocks to show, and the title says so.
 */
function Impact({ result, place, stale, date, isPicked, onReset }: Part & { date: string; isPicked: boolean; onReset: () => void }) {
  const at = useApp((a) => a.at), shown = useMemo(() => onDay(result, date), [result, date]), isChanged = result.overlay.cells.some((c) => c.product === place.product);
  return (
    <Panel title={isChanged ? `Stock changes on ${shortDay(date)}` : `Reported stocks on ${shortDay(result.baseline.origin)}`} classes={isChanged ? "SCENARIO" : "REPORTED"} stale={stale} tools={isPicked && isChanged && <Button small quiet data-tip="Back to the day of the largest gap" onClick={onReset}>Largest gap</Button>}>
      {at ? <Empty title={`The map stands at ${day(at)}`} action={<Button onClick={() => useApp.getState().set({ at: null })}>Show the latest</Button>}>A scenario starts from the latest stocks, so a map of an earlier date cannot show it.</Empty>
        : (
          <Boundary instead={(again) => <Empty title="The map stopped working" action={<Button icon="reset" onClick={again}>Try again</Button>}>The figures beside it do not depend on it.</Empty>}>
            <Suspense fallback={<div aria-busy="true" />}><MapStage preset="scenario" height="100%" measure={isChanged ? "scenario" : "normal"} scenario={shown} onSelect={(hit) => { if (hit.kind !== "region") return false; useApp.getState().set({ region: hit.id.slice(0, 2) }); return true; }} /></Suspense>
          </Boundary>
        )}
    </Panel>
  );
}
