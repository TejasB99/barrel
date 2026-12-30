import { useEffect, useState } from "react";
import { useApi } from "@/api/hooks";
import type { Schema } from "@/api/client";
import { useNow } from "@/app/useNow";
import { Button, moment, Panel, TextButton } from "@/ui";
import { useZone, type useRefresh } from "./data";
import { lasted, unfinished, type Mark } from "./facts";
import { Dot } from "./parts";
import s from "./refresh.module.css";

type Status = Schema<"RefreshStatus">;

/** The run that the reader has put away. It stays away when he comes back to this screen. */
let away: string | null = null;

const MARK: Record<string, Mark> = { "new data": "ok", "nothing new": "ok", partly: "partial", failed: "down" };
const TITLE: Record<string, string> = { "new data": "New data is on screen", "nothing new": "The data was already up to date", partly: "The refresh finished in part", failed: "The refresh failed" };

/** What a refresh is doing, or how it ended: each group of sources, the time it takes, and which data is on screen meanwhile. */
export function Refresh({ status, error, onRetry, onHide }: { status: Status | undefined; error: ReturnType<typeof useRefresh>["error"]; onRetry: () => void; onHide: () => void }) {
  const [hidden, setHidden] = useState(away), [showLog, setShowLog] = useState(false), zone = useZone();
  // Somebody else may have started one, in another window. That is no failure: its progress is what the reader wants to see, and later its result.
  const isElsewhere = !!error && !!status?.running;
  useEffect(() => { if (isElsewhere) onHide(); }, [isElsewhere, onHide]);
  if (error && !isElsewhere) return (
    <Panel title="The refresh did not start" hug hideFooter tools={<><Button small icon="reset" onClick={onRetry}>Try again</Button><Button quiet small icon="close" onClick={onHide}>Hide</Button></>}>
      <div className={s.refresh} role="alert"><div className={s.said}><p><Dot mark="down" />{error.message}</p><p className={s.quiet}>The data on screen stays in use.</p></div></div>
    </Panel>
  );
  if (!status?.started_at || (!status.running && status.started_at === hidden)) return null;
  const { running, outcome, finished_at, started_at } = status;
  const hide = () => { away = started_at; setHidden(started_at); };
  return (
    <Panel title={running ? "Refresh is running" : (TITLE[outcome ?? ""] ?? "Refresh")} hug hideFooter
      note={running ? undefined : finished_at && moment(finished_at, zone)}
      tools={!running && <Button quiet small icon="close" onClick={hide}>Hide</Button>}>
      <div className={s.refresh}>
        <div className={s.said}>
          <p><Dot mark={running ? "none" : (MARK[outcome ?? ""] ?? "none")} />{status.message}</p>
          {status.reason && <p className={s.reason}>{status.reason}</p>}
          {running ? <Clock since={started_at} usual={status.usual_seconds} /> : <Kept status={status} zone={zone} />}
          {status.log.length > 0 && <TextButton className={s.more} aria-expanded={showLog} onClick={() => setShowLog(!showLog)}>{showLog ? "Hide the log" : "Show the log"}</TextButton>}
        </div>
        <Steps status={status} />
        {showLog && <pre className={s.log}>{status.log.join("\n")}</pre>}
      </div>
    </Panel>
  );
}

function Clock({ since, usual }: { since: string; usual: number | null }) {
  const now = useNow(1000);
  return <p className={s.quiet}>{lasted((now - Date.parse(since)) / 1000)} so far.{usual ? ` The last full build took ${lasted(usual)}. You can go on working.` : " You can go on working."}</p>;
}

function Kept({ status, zone }: { status: Status; zone: string | undefined }) {
  if (!status.built_at) return null;
  return <p className={s.quiet}>On screen: the data built on {moment(status.built_at, zone, true)}.{status.newest && ` Its newest EIA figures: ${status.newest.charAt(0).toLowerCase()}${status.newest.slice(1)}.`}</p>;
}

/** The groups of sources, in the order in which they are built. The names of those still to come are from the build before. */
function Steps({ status }: { status: Status }) {
  const { data } = useApi("/api/data/checks"), done = new Map(status.steps.map((x) => [x.id, x]));
  const all = [...(data?.stages ?? []).map((x) => ({ id: x.id, name: x.name })), ...status.steps.filter((x) => !data?.stages.some((y) => y.id === x.id))];
  if (!status.running && !done.size) return null;
  const last = Math.max(...all.map((x, i) => (done.has(x.id) ? i : -1)));
  return (
    <ul className={s.steps} aria-label="Groups of sources">
      {all.map(({ id, name }, i) => {
        const step = done.get(id);
        return <li key={id} data-tip={step?.error ?? undefined}><Dot mark={!step ? "none" : step.ok ? "ok" : "down"} /><span>{name}</span><small>{!step ? unfinished(status.running, status.outcome === "failed", i < last) : step.ok ? lasted(step.seconds ?? 0) : "failed"}</small></li>;
      })}
    </ul>
  );
}

/** What the button does, before somebody presses it. */
export const refreshTip = (usual: number | null | undefined) => `Asks every source for new data. ${usual ? `A full build takes about ${usual < 90 ? "a minute" : `${Math.round(usual / 60)} minutes`}. ` : ""}The data on screen stays in use until the new data has passed every check.`;
