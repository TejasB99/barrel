import { useCallback, useDeferredValue, useMemo, useRef } from "react";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { delta, dimmed, Empty, ErrorNote, num, Panel, PanelGrid, Skeleton, SplitPane, TextButton, usePanelData } from "@/ui";
import { Assumptions } from "./Assumptions";
import { Controls } from "./Controls";
import { chooseSubject, useParameters, useRun, useRunSettings, useSubject, type Result } from "./data";
import { Diagram } from "./diagram/Diagram";
import { DRAWN } from "./diagram/plan";
import { tablesOf, undrawn } from "./facts";
import { Limits, Place, Yields } from "./Place";
import { runBody, subjectText } from "./settings";
import s from "./process.module.css";
import frame from "./refineries.module.css";

/** The product of the top bar as the model names it. The model makes one gasoline and one diesel. */
export const modelProduct = (product: string): string => {
  if (/^(GASOLINE|RBOB|CBOB)/.test(product)) return "GASOLINE";
  if (/^(DIST|ULSD)/.test(product)) return "DISTILLATE";
  return product === "JET" || product === "RESID" ? product : "";
};

/** The panels under the diagram need about the same height in every window. What a tall one has to spare goes to the diagram. */
const shareAbove = () => { const room = innerHeight - 186; return Math.max(0.5, 1 - (257 + 0.15 * Math.max(0, room - 714)) / room); };

/** What a plant makes from its crude, unit by unit, and what changes when something in it changes. */
export function Process() {
  const { subject, size } = useSubject(), [run, setRun] = useRunSettings(), about = `${subjectText(subject)} ${size}`, body = useMemo(() => runBody(subject, size, run), [subject, size, run]), live = useRun(about, body);
  const product = modelProduct(useApp((a) => a.product)), [node, setNode] = useParam("node", ""), [below, setBelow] = useParam<"run" | "assumptions">("below", "run"), [, setAbout] = useParam("about", "mine"), isListed = below === "assumptions";
  const parameters = useParameters(subject, run.crude), { shown, error, stale, refused } = live, place = node || product || "GASOLINE";
  // These functions stay the same while a slider moves, so what they belong to is not drawn again for nothing.
  const latest = useRef({ run, setRun });
  latest.current = { run, setRun };
  const setRunning = useCallback((unit: string, percent: number) => { const { run: r, setRun: put } = latest.current, { [unit]: _, ...rest } = r.running; put({ ...r, running: percent >= 100 ? rest : { ...rest, [unit]: percent } }); }, []);
  const setLimit = useCallback((unit: string, kbd: number | null) => { const { run: r, setRun: put } = latest.current, { [unit]: _, ...rest } = r.limits; put({ ...r, limits: kbd === null ? rest : { ...rest, [unit]: kbd } }); }, []);
  const toggle = useCallback((unit: string, on: boolean) => setRunning(unit, on ? 100 : 0), [setRunning]), select = useCallback((id: string) => setNode(id === product ? null : id), [setNode, product]);
  const list = useCallback((unit: string) => { const { params, set } = useApp.getState(); set({ params: { ...params, below: "assumptions", about: unit } }); }, []);
  // The picture comes first, and the tables below it follow when there is time. Another plant changes all of them at once.
  const later = useDeferredValue(shown), calm = later?.plant.id === shown?.plant.id ? later : shown;

  if (error) {
    const isMissing = error.status === 404;
    return isMissing ? <Empty title="There is no model run for this plant" action={<TextButton onClick={() => chooseSubject(null, (r) => r)}>Show the whole region</TextButton>}>{error.message}</Empty> : <ErrorNote error={error} onRetry={live.retry} />;
  }
  return (
    <div className={frame.stack}>
      <Controls live={live} run={run} setRun={setRun} parameters={parameters.data} isListed={isListed} onList={() => { setAbout(null); setBelow(isListed ? null : "assumptions"); }} />
      <SplitPane id="refinery-process" direction="column" initial={shareAbove()} min={[300, 150]}>
        <Panel title="From crude to products" unit="kb/d" classes={shown?.data_class} stale={stale} note={shown && <span data-tip={shown.limitations[0]}>a yield model, not a simulator</span>} footer={shown && <Account result={shown} />}>
          {!shown ? <Skeleton rows={12} /> : (
            <>
              <Tables result={shown} />
              <div className={s.headline}><p aria-live="polite">{shown.headline}</p>{shown.data_class === "SCENARIO" && <small data-tip="A pale band shows what the usual run would send through a pipe. A pipe with light edges carries more than usual.">Pale: usual run. Light edges: more than usual</small>}</div>
              {refused && <p className={s.refused} role="alert">{refused.message} The picture shows the last run that worked.</p>}
              <Diagram result={shown} selected={place} onSelect={select} onSwitch={toggle} />
            </>
          )}
        </Panel>
        {isListed ? <Assumptions query={parameters} run={run} setRun={setRun} onClose={() => setBelow(null)} /> : !calm ? <Panel title="Details of the run"><Skeleton rows={5} /></Panel> : (
          // Until the tables have caught up with the picture they are dimmed, so nobody reads two runs as one.
          <PanelGrid className={dimmed(calm !== shown)} columns="minmax(0, 1.25fr) minmax(0, 1fr) minmax(0, 1fr)">
            <Place result={calm} place={place} running={run.running[place] ?? 100} limit={run.limits[place]} onRunning={setRunning} onLimit={setLimit} stale={stale} onPick={select} onList={list} />
            <Limits result={calm} stale={stale} />
            <Yields result={calm} stale={stale} />
          </PanelGrid>
        )}
      </SplitPane>
    </div>
  );
}

/** Gives the panel its table view and its file. */
function Tables({ result }: { result: Result }) {
  const [products, units, streams] = useMemo(() => tablesOf(result), [result]);
  usePanelData(products!);
  usePanelData(units!);
  usePanelData(streams!);
  return null;
}

/** Everything that goes in equals everything that comes out. */
function Account({ result }: { result: Result }) {
  const b = result.balance, was = result.base_balance, rest = undrawn(result, DRAWN);
  const part = (name: string, value: number, usual: number) => <span data-tip={Math.abs(value - usual) >= 0.05 ? `Usual run: ${num(usual, "kb/d")} kb/d` : undefined}>{name}<b>{num(value, "kb/d")}</b></span>;
  return (
    <div className={s.account}>
      {part("Crude", b.crude_kbd, was.crude_kbd)}<i>+</i>{part("Other feeds", b.other_feeds_kbd, was.other_feeds_kbd)}<i>{b.gain_kbd < 0 ? "\u2212" : "+"}</i>{part(b.gain_kbd < 0 ? "Volume loss" : "Volume gain", Math.abs(b.gain_kbd), Math.abs(was.gain_kbd))}
      <i>=</i>{part("Products", b.products_kbd, was.products_kbd)}<i>+</i>{part("Burnt as fuel", b.fuel_and_losses_kbd, was.fuel_and_losses_kbd)}<span>Difference<b>{delta(b.closes ? 0 : b.gap_kbd, "kb/d")}</b></span>
      <small data-tip="Hydrogen, fuel gas, sulfur and a few thin streams between units touch nearly every box. Select a unit to see them.">Not drawn: {num(rest, "kb/d")} of hydrogen, fuel gas, sulfur and other thin streams</small>
    </div>
  );
}
