import { useState } from "react";
import { laterDate, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, day, Empty, month, PanelGrid, Skeleton, SplitPane, Tabs, TextButton, useSize, Workspace } from "@/ui";
import { CorridorPanel } from "./CorridorPanel";
import { inText, useFlows, useNames, type Tab } from "./data";
import { DependencePanel } from "./DependencePanel";
import { MatrixPanel } from "./MatrixPanel";
import { MethodDialog } from "./MethodDialog";
import { SupplyPanel } from "./SupplyPanel";
import { TradePanel } from "./TradePanel";
import s from "./flows.module.css";

/**
 * Who supplies whom. The order of reading:
 * 1. the sentence over the diagram, which gives the answer in words;
 * 2. the diagram: where this region's barrels came from and where they went;
 * 3. the chosen corridor beside it: this month against its past;
 * 4. below: the same question for all regions, how much each depends on others, and the trade with other countries.
 */
export default function PhysicalFlows() {
  const flows = useFlows(), { net, product, region, at } = flows, vocab = useVocab(), names = useNames(), set = useApp((a) => a.set), freq = useApp((a) => a.freq), asOf = useApp((a) => a.asOf), mode = useApp((a) => a.mode);
  const [tab, setTab] = useParam<Tab>("tab", "regions"), [method, setMethod] = useState(false), [measure, below] = useSize<HTMLDivElement>();
  const p = vocab.product(product), r = vocab.region(region), title = "Physical flows";

  // The names say which questions make sense for a product and a region, so nothing is asked before they are here.
  if (!vocab.products.length) return <Workspace title={title}><Skeleton rows={12} /></Workspace>;
  if (r?.parent && r.parent !== "US") {
    return <Workspace title={title}><Empty title={`There are no flows for ${r.short} alone`} action={<Button small onClick={() => set({ region: r.parent! })}>Show {names.region(r.parent)}</Button>}>EIA reports movements between whole regions. {r.short} is part of the {names.region(r.parent)}, and its receipts by sea are in the detail of a corridor into the {names.region(r.parent)}.</Empty></Workspace>;
  }
  const none = net && !net.edges.length && !flows.stale, missing = flows.error?.status === 404 || none;
  if (missing) {
    // A product without movements needs another product. A date before the first figure needs another date.
    const later = p?.monthly_regions.length ? laterDate(at, asOf, freq) : null, up = p?.parent ?? null;
    return (
      <Workspace title={title}>
        <Empty title={later ? "There are no flows for this month" : `There are no flows for ${inText(p?.name ?? product)}`} action={later ? <Button small onClick={() => set(later.patch)}>{later.label}</Button> : up && <Button small onClick={() => set({ product: up })}>Show {inText(names.product(up))}</Button>}>
          {none ? `EIA reports no movements between regions and no trade for ${month(net.period)}. ${net.notes[0] ?? ""}` : flows.error!.message}
        </Empty>
      </Workspace>
    );
  }

  const three = below.width >= 1640, two = below.width >= 1000, matrix = <MatrixPanel flows={flows} />, dependence = <DependencePanel flows={flows} />, trade = <TradePanel flows={flows} />, on = two && tab === "dependence" ? "regions" : tab;
  const tabs = [{ value: "regions" as const, label: "Between regions" }, ...(two ? [] : [{ value: "dependence" as const, label: "Dependence" }]), { value: "trade" as const, label: "Trade with other countries" }];
  return (
    <Workspace title={title} subtitle={net && <>{names.product(net.product)}, {names.region(region)}, {month(net.period)}. <span data-tip={net.release_basis === "rule" ? "EIA's normal schedule. The exact time of this release is not on record." : undefined}>Published {day(net.released_at)}.</span>{mode !== "historical" && ` Reported figures, not the ${mode}.`}{freq === "W" && <> EIA publishes movements by month only. <TextButton onClick={() => set({ freq: "M" })}>Show monthly</TextButton></>}</>}
      tools={net && <Button quiet small onClick={() => setMethod(true)}>Method and limits</Button>}>
      <SplitPane id="flows" direction="column" initial={0.56} min={[280, 240]}>
        <SplitPane id="flows-top" direction="row" initial={0.62} min={[440, 330]}>
          <SupplyPanel flows={flows} />
          <CorridorPanel flows={flows} />
        </SplitPane>
        <div ref={measure}>
          {below.width > 0 && (three ? <PanelGrid columns="minmax(668px, 1.1fr) minmax(452px, 0.92fr) minmax(0, 1.3fr)">{matrix}{dependence}{trade}</PanelGrid> : (
            <div className={s.turns}>
              <Tabs label="Below the diagram" value={on} onChange={setTab} options={tabs} />
              {on === "trade" ? trade : on === "dependence" ? dependence : two ? <PanelGrid columns="minmax(668px, 1fr) minmax(0, 1fr)">{matrix}{dependence}</PanelGrid> : matrix}
            </div>
          ))}
        </div>
      </SplitPane>
      {method && net && <MethodDialog net={net} onClose={() => setMethod(false)} />}
    </Workspace>
  );
}
