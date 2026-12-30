import { useMemo, useState } from "react";
import { laterDate, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, Empty, ErrorNote, inSentence, Legend, month, num, Panel, Skeleton, SplitPane, TextButton, useSize, type LegendItem } from "@/ui";
import { paint } from "@/ui/colour";
import { Below, type View } from "./Below";
import { useNetwork, type Network as Answer } from "./data";
import { CountryDetail, MovementDetail, RegionDetail } from "./Detail";
import { Movements } from "./Movements";
import { patternOnMap, regionOf, STEPS, valueOnMap } from "./pattern";
import { networkOf, planBody, usePlan } from "./plan";
import { Rules } from "./Rules";
import { MapHere } from "./Stage";
import n from "./network.module.css";
import s from "./supply.module.css";

const LISTS: View[] = ["limits", "why", "tests", "prices"];
/** From this height the worth of a barrel in each region has a panel of its own, above the other lists. */
const TALL = 860;
const KEY: LegendItem[] = [{ id: "more", label: "More barrels than in the month", colour: "--current", mark: "dash" }, { id: "less", label: "Fewer", colour: "--below", mark: "dash" }];

/** The question that the address asks, and its answer. It asks nothing while the other tab is open. */
export function useNetworkTab(isOn: boolean) {
  const product = useApp((a) => a.product), at = useApp((a) => a.at), { plan, change } = usePlan(), kind = networkOf(product), body = useMemo(() => (isOn && kind ? planBody(plan, kind, at) : null), [isOn, plan, kind, at]);
  return { plan, change, kind, ...useNetwork(body) };
}

/**
 * The cheapest way to supply every region in one month, beside what happened. The order of reading:
 * 1. the large figure and its sentence: how much less the cheapest pattern costs;
 * 2. each movement, by the region that it enters: what moved, what the model would move, and what holds it;
 * 3. what one more barrel would save in each region, and on demand the limits, the reasons, the tests and the prices;
 * 4. at the right, both patterns on the map, and the chosen movement or region with the figures that the reader can change.
 */
export function Network({ plan, change, kind, query, shown: net, stale, refused, failed, onMethod }: ReturnType<typeof useNetworkTab> & { onMethod: () => void }) {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), set = useApp((a) => a.set), vocab = useVocab();
  const [on, setOn] = useParam("on", ""), [view, setView] = useParam<View>("list", "regions"), [pointed, setPointed] = useState<string | null>(null), [measure, { height }] = useSize<HTMLDivElement>();
  const impact = useMemo(() => (net ? patternOnMap(net) : null), [net]), values = useMemo(() => (net ? valueOnMap(net, paint) : null), [net]), flow = net?.flows.find((f) => f.id === on);

  if (!kind) {
    const name = vocab.product(product)?.name;
    return <Empty title={`BARREL has no transport costs${name ? ` for ${inSentence(name)}` : " for this product"}`} action={<Button small onClick={() => set({ product: "DISTILLATE" })}>Show distillate</Button>}>The network model covers gasoline, distillate, ULSD and jet fuel.</Empty>;
  }
  if (refused && !net) {
    const later = laterDate(at, asOf, "M");
    return <Empty title="The model cannot run for this choice" action={later && <Button small onClick={() => set(later.patch)}>{later.label}</Button>}>{refused.message}</Empty>;
  }
  if (failed && !net) return <ErrorNote error={failed} onRetry={() => void query.refetch()} />;

  /** A region takes the place of the chosen movement at the right. Both change in one step, so the screen never shows half of it. */
  const goTo = (id: string) => { const { on: _, ...params } = useApp.getState().params; set({ region: id, params }); }, shared = { plan, change, stale };
  const isTall = height >= TALL, lists = net && { net, ...shared, region, picked: flow?.id, onRegion: goTo, onPick: setOn, onPoint: setPointed }, r = net?.regions.find((x) => x.id === regionOf(region));
  return (
    <div className={s.supply}>
      <Rules plan={plan} change={change} net={net} />
      {(refused ?? failed) && <p className={s.refused} role="alert">{(refused ?? failed)!.message} The figures below are the ones from before. {failed && <TextButton onClick={() => void query.refetch()}>Try again</TextButton>}</p>}
      {!net || !lists ? <Skeleton rows={14} /> : (
        <SplitPane id="network" direction="row" initial={0.56} min={[520, 380]}>
          <div ref={measure}>
            {height > 0 && (
              <SplitPane id={isTall ? "network-tall" : "network-tables"} direction="column" initial="content" most={isTall ? 0.56 : 0.66} min={[190, 170]}>
                <Movements net={net} region={region} stale={stale} picked={flow?.id} onPick={setOn} onPoint={setPointed} onMethod={onMethod} />
                {isTall ? (
                  <SplitPane id="network-lists" direction="column" initial="content" most={0.6} min={[150, 150]}>
                    <Below {...lists} views={["regions"]} view="regions" onView={setView} />
                    <Below {...lists} views={LISTS} view={view === "regions" ? "limits" : view} onView={setView} />
                  </SplitPane>
                ) : <Below {...lists} views={["regions", ...LISTS]} view={view} onView={setView} />}
              </SplitPane>
            )}
          </div>
          <SplitPane id="network-detail" direction="column" initial={0.46} min={[180, 220]}>
            <Panel title="What the cheapest pattern changes" unit="kb/d" classes="SCENARIO" note={`${net.product_name}, ${month(net.period)}. The paths are illustrative.`} stale={stale} footer={<Key of={net} />}>
              <MapHere preset="network" scenario={impact} measure={values} highlight={pointed ?? flow?.id ?? null} onSelect={(hit) => {
                if (hit.kind === "flow" && net.flows.some((f) => f.id === hit.id)) { setOn(hit.id); return true; }
                if (hit.kind === "region") { goTo(hit.id); return true; }
                return false;
              }} />
            </Panel>
            {flow ? <MovementDetail net={net} {...shared} flow={flow} onClose={() => setOn(null)} /> : r ? <RegionDetail net={net} {...shared} region={r} onPick={setOn} /> : <CountryDetail net={net} stale={stale} />}
          </SplitPane>
        </SplitPane>
      )}
    </div>
  );
}

/** What the ribbons and the shading mean. Not every mode of the map draws both. */
function Key({ of: { regions } }: { of: Answer }) {
  const [mode] = useParam("map", "terminal"), hasShades = mode === "terminal" || mode === "fundamentals", values = regions.map((r) => r.one_more.value.value).filter((v): v is number => v !== null);
  return (
    <div className={n.map}>
      {mode !== "fundamentals" && <Legend items={KEY} />}
      {hasShades && values.length > 0 && <span className={n.ramp}>One more barrel would save {num(Math.min(...values), "$/bbl")}<span aria-hidden="true">{STEPS.map((c) => <i key={c} style={{ background: `var(${c})` }} />)}</span>{num(Math.max(...values), "$/bbl")} $/bbl</span>}
    </div>
  );
}
