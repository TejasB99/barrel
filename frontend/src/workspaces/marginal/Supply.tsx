import { useMemo, useState } from "react";
import { laterDate, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, Empty, ErrorNote, inSentence, Panel, PanelGrid, Segmented, Skeleton, SplitPane, TextButton, useSize } from "@/ui";
import { bodyOf, settle, useAsk } from "./ask";
import { useCatalogue, useSourcing } from "./data";
import { pickedOf, placesOf, routesOf } from "./facts";
import { Question } from "./Question";
import { Ranking } from "./Ranking";
import { Stack } from "./Stack";
import { MapHere } from "./Stage";
import { Trip } from "./Trip";
import { Unpriced } from "./Unpriced";
import { WhatIf } from "./WhatIf";
import s from "./supply.module.css";

/** The tests and the curve of a larger volume stand one above the other from this height, and side by side from this width. With less room a switch shows one of them. */
const TALL = 500, WIDE = 1000;

/** The question that the address asks, and its answer. It asks nothing while the other tab is open. */
export function useSupplyTab(isOn: boolean) {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), { ask, change } = useAsk(), catalogue = useCatalogue(), { to, grade } = settle(ask, product, region, catalogue.data);
  return { ask, change, catalogue, to, grade, ...useSourcing(isOn && grade ? bodyOf(ask, { to, grade }) : null) };
}

/**
 * Where the next barrel comes from. The order of reading:
 * 1. the large figure and its sentence: what the barrel costs, from where, and when it lands;
 * 2. the ranking, with every cost on one scale;
 * 3. the origins that wait for a price, and what they would have to cost to win;
 * 4. whether the answer survives other assumptions, and what a larger volume would cost;
 * 5. at the right, the trips on the map, and the chosen one line by line.
 */
export function Supply({ ask, change, catalogue, to, grade, query, shown: answer, stale, refused, failed: broken }: ReturnType<typeof useSupplyTab>) {
  const product = useApp((a) => a.product), set = useApp((a) => a.set), vocab = useVocab();
  const [chosen, setChosen] = useParam("pick", ""), [pointed, setPointed] = useState<string | null>(null), option = answer && pickedOf(answer, chosen), id = option?.id, [below, setBelow] = useParam<"tests" | "volume">("below", "tests"), [measure, { width, height }] = useSize<HTMLDivElement>(), both = height >= TALL ? "rows" : width >= WIDE ? "columns" : null;
  const routes = useMemo(() => (answer ? routesOf(answer, id) : null), [answer, id]), places = useMemo(() => (answer ? placesOf(answer) : null), [answer]);

  if (!grade) {
    const name = vocab.product(product)?.name;
    return <Empty title={`BARREL has no trip costs${name ? ` for ${inSentence(name)}` : " for this product"}`} action={<Button small onClick={() => set({ product: "DISTILLATE" })}>Show distillate</Button>}>This screen covers gasoline, distillate and jet fuel. Crude oil moves on other pipelines and in other ships.</Empty>;
  }
  const failed = catalogue.error ?? broken, retry = () => { if (catalogue.error) void catalogue.refetch(); void query.refetch(); };
  if (failed && !answer) return <ErrorNote error={failed} onRetry={retry} />;
  const { asOf, at } = useApp.getState(), later = refused && !answer && laterDate(at, asOf, "M");
  if (later) return <Empty title="There is no answer for this date" action={<Button small onClick={() => set(later.patch)}>{at ? "Decide today" : later.label}</Button>}>{refused!.message}</Empty>;

  const choose = <Segmented small label="View" value={below} onChange={setBelow} options={[{ value: "tests", label: "Tests" }, { value: "volume", label: "Larger volume" }]} />;
  const tests = answer && <WhatIf answer={answer} stale={stale} tools={!both && choose} onPick={setChosen} onPoint={setPointed} />, curve = answer && <Stack answer={answer} stale={stale} picked={id} tools={!both && choose} onPick={setChosen} onPoint={setPointed} />;

  return (
    <div className={s.supply}>
      {catalogue.data ? <Question catalogue={catalogue.data} ask={ask} change={change} to={to} grade={grade} answer={answer} /> : <div className={s.question} aria-busy="true" />}
      {refused && <p className={s.refused} role="alert">{refused.message} {ask.edits.length > 0 && refused.status === 404 ? <TextButton onClick={() => change({ edits: [] })}>Remove your changes to costs</TextButton> : answer && "The figures below are the ones from before."}</p>}
      {broken && <p className={s.refused} role="alert">{broken.message} The figures below are the ones from before. <TextButton onClick={retry}>Try again</TextButton></p>}
      {!answer || !catalogue.data ? (!refused && <Skeleton rows={14} />) : (
        <SplitPane id="marginal" direction="row" initial={0.645} min={[500, 372]}>
          <SplitPane id="marginal-tables" direction="column" initial="content" most={0.55} min={[150, 180]}>
            <Ranking answer={answer} stale={stale} picked={id} onPick={setChosen} onPoint={setPointed} />
            <SplitPane id="marginal-open" direction="column" initial="content" most={0.66} min={[110, !both && below === "volume" ? 220 : 110]}>
              <Unpriced answer={answer} ask={ask} change={change} stale={stale} picked={id} onPick={setChosen} onPoint={setPointed} />
              <div ref={measure}>{both ? <PanelGrid columns={both === "columns" ? "minmax(0, 1fr) minmax(0, 1fr)" : undefined} rows={both === "rows" ? "auto minmax(0, 1fr)" : undefined}>{tests}{curve}</PanelGrid> : below === "volume" ? curve : tests}</div>
            </SplitPane>
          </SplitPane>
          <SplitPane id="marginal-detail" direction="column" initial={0.38} min={[160, 200]}>
            <Panel title="Routes" note={`Trips to ${answer.destination.name}. The paths are illustrative.`}>
              <MapHere preset="sourcing" routes={routes} places={places} highlight={pointed} onSelect={(hit) => { if (hit.layer !== "sourcing") return false; setChosen(hit.id); return true; }} />
            </Panel>
            {option ? <Panel title={option.source} note={option.route} classes="SCENARIO" stale={stale} source="public tariffs, freight studies and EIA"><Trip answer={answer} option={option} catalogue={catalogue.data} ask={ask} change={change} /></Panel>
              : <Panel title="Costs"><Empty title={`There is no trip to ${answer.destination.name}`}>{answer.headline}</Empty></Panel>}
          </SplitPane>
        </SplitPane>
      )}
    </div>
  );
}
