import { useParam } from "@/app/params";
import { Tabs, Workspace } from "@/ui";
import { Accuracy } from "./Accuracy";
import { ForwardBalance } from "./ForwardBalance";
import { Models } from "./Models";
import { NextReport } from "./NextReport";
import { Outlook } from "./Outlook";
import { Record } from "./Record";
import s from "./forecasts.module.css";

const VIEWS = [
  { value: "next", label: "Next EIA report", View: NextReport }, { value: "outlook", label: "Outlook", View: Outlook }, { value: "balance", label: "Forward balance", View: ForwardBalance },
  { value: "accuracy", label: "Accuracy", View: Accuracy }, { value: "record", label: "Record", View: Record }, { value: "models", label: "Models", View: Models },
] as const;
type ViewName = (typeof VIEWS)[number]["value"];

/** Where stocks and flows are heading, how sure that is, and how good past forecasts have been. */
export default function Forecasts() {
  const [tab, setTab] = useParam<ViewName>("tab", "next"), { value, View } = VIEWS.find((v) => v.value === tab) ?? VIEWS[0];
  return (
    <Workspace title="Forecasts">
      <div className={s.screen}>
        <Tabs label="Forecasts" value={value} onChange={setTab} options={VIEWS.map((v) => ({ value: v.value, label: v.label }))} />
        <div className={s.view}><View /></div>
      </div>
    </Workspace>
  );
}
