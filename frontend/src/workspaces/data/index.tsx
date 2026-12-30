import { SNAPSHOT } from "@/api/snapshot";
import { useParam } from "@/app/params";
import { Button, Tabs, Workspace } from "@/ui";
import { Checks } from "./Checks";
import { Coverage } from "./Coverage";
import { useNews, useRefresh } from "./data";
import { Methods } from "./Methods";
import { Refresh, refreshTip } from "./Refresh";
import { Revisions } from "./Revisions";
import { Sources } from "./Sources";
import s from "./data.module.css";

const VIEWS = [
  { value: "sources", label: "Sources", View: Sources }, { value: "coverage", label: "Coverage", View: Coverage }, { value: "checks", label: "Checks", View: Checks },
  { value: "revisions", label: "Revisions", View: Revisions }, { value: "methods", label: "Methods", View: Methods },
] as const;
type ViewName = (typeof VIEWS)[number]["value"];

/** Where the figures come from, how old they are, what is missing, how they were tested and how they are worked out. */
export default function DataAndMethods() {
  const [tab, setTab] = useParam<ViewName>("tab", "sources"), { reach, next, isOffline } = useNews(), refresh = useRefresh(), running = !!refresh.status?.running || refresh.isStarting;
  const { value, View } = VIEWS.find((v) => v.value === tab) ?? VIEWS[0];
  return (
    <Workspace title="Data and methods" subtitle={`${reach} ${next}`.trim()}
      tools={SNAPSHOT ? undefined : isOffline ? <span className={s.offline}>BARREL works offline, so it cannot ask for new data.</span>
        : <Button icon="reset" disabled={running} onClick={refresh.start} data-tip={refreshTip(refresh.status?.usual_seconds)}>{running ? "Refreshing" : "Refresh data"}</Button>}>
      <div className={s.screen}>
        <Tabs<ViewName> label="View" value={value} onChange={setTab} options={VIEWS.map((v) => ({ value: v.value, label: v.label }))} />
        <Refresh status={refresh.status} error={refresh.error} onRetry={refresh.start} onHide={refresh.forget} />
        <div className={s.view}><View /></div>
      </div>
    </Workspace>
  );
}
