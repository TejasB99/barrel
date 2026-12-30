import { useState } from "react";
import { useIsPublic } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, day, month, Tabs, TextButton, Workspace } from "@/ui";
import { useFreshAsk } from "./ask";
import { useKnown } from "./data";
import { Method, methodOfNetwork, methodOfSupply } from "./Method";
import { Network, useNetworkTab } from "./Network";
import { useFreshPlan } from "./plan";
import { Supply, useSupplyTab } from "./Supply";
import s from "./supply.module.css";

type Tab = "supply" | "network";
const TABS: { value: Tab; label: string }[] = [{ value: "supply", label: "Supply options" }, { value: "network", label: "Network" }];

/** Where the next barrel comes from, and the cheapest way to supply every region. */
export default function Marginal() {
  const [tab, setTab] = useParam<Tab>("tab", "supply"), isNetwork = tab === "network", known = useKnown(), freq = useApp((a) => a.freq), mode = useApp((a) => a.mode), set = useApp((a) => a.set), isPublic = useIsPublic(), [isOpen, setIsOpen] = useState(false);
  useFreshAsk();
  useFreshPlan();
  const supply = useSupplyTab(!isNetwork), network = useNetworkTab(isNetwork), { shown: net } = network, catalogue = supply.catalogue.data;
  const method = isNetwork ? net && methodOfNetwork(net) : catalogue && methodOfSupply(catalogue, supply.shown);
  return (
    <Workspace title="Marginal barrel"
      subtitle={!isNetwork ? (known ? `Decided on ${day(known)}, with what was known then.` : isPublic ? "Decided today, with the prices that you type." : "Decided today, with the latest published prices.")
        : net && <>{net.product_name}, {month(net.period)}. Published {day(net.released_at)}.{mode !== "historical" && ` Reported figures, not the ${mode}.`}{freq === "W" && <> EIA publishes movements by month only. <TextButton onClick={() => set({ freq: "M" })}>Show monthly</TextButton></>}</>}
      tools={<Button quiet small disabled={!method} onClick={() => setIsOpen(true)}>Method and limits</Button>}>
      <div className={s.screen}>
        <Tabs label="View" value={isNetwork ? "network" : "supply"} onChange={setTab} options={TABS} />
        <div className={s.view}>{isNetwork ? <Network {...network} onMethod={() => setIsOpen(true)} /> : <Supply {...supply} />}</div>
      </div>
      {isOpen && method && <Method {...method} onClose={() => setIsOpen(false)} />}
    </Workspace>
  );
}
