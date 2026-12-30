import type { CSSProperties } from "react";
import { useEngine, useSite } from "@/api/snapshot";
import { Button, day, moment, month, Popover, shortDay } from "@/ui";
import { hasScreen } from "./links";
import { latestPeriod, useMeta } from "./meta";
import { usePrefs } from "./prefs";
import { ReleaseTable } from "./ReleaseTable";
import { ago, codeAt, freshnessOf } from "./site";
import { useApp } from "./store";
import { useNow } from "./useNow";
import { useOpener } from "./useOpener";
import shell from "./shell.module.css";
import s from "./site.module.css";

const mb = (bytes: number) => Math.round(bytes / 1e6);

/** How much of the calculation engine is here. The reader can go on with everything that is saved, so this stays small. */
export function EngineNote() {
  const { phase, loaded, total, what } = useEngine(), box = useOpener();
  if (phase === "loading") {
    const isStarting = loaded >= total;           // all of it is here, and Python needs some seconds more
    return (
      <span className={s.engine} role="status" data-starting={isStarting || undefined} style={{ "--part": total ? Math.min(1, loaded / total) : 0 } as CSSProperties}
        data-tip={`${what || "Loading the calculation engine"}. It works out what this site did not save. It runs in your browser, so nothing that you type leaves it. You can go on reading meanwhile.`}>
        <span>Engine</span><b>{isStarting ? "starting" : `${mb(loaded)} of ${mb(total)} MB`}</b><i />
      </span>
    );
  }
  if (phase !== "failed") return null;
  return (
    <>
      <button type="button" className={shell.fresh} {...box.button}><span className={shell.dot} data-state="partial" /><b>Engine stopped</b></button>
      {box.open && (
        <Popover anchor={box.anchor} onClose={box.close} align="end" label="Calculation engine" className={shell.sheet}>
          <h3>The calculation engine did not start</h3>
          <p>{what || "One of its files did not arrive."} Everything that is saved still works. Scenarios of your own and dates in the past need the engine.</p>
          <div className={shell.sheetFoot}><Button small onClick={() => location.reload()}>Load the page again</Button></div>
        </Popover>
      )}
    </>
  );
}

/** When new figures came in, when somebody last looked for them, and which week and month they cover. */
export function SiteFreshness() {
  const { data: meta } = useMeta(), { status, isLost } = useSite(), now = useNow(), box = useOpener(), zone = usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined;
  if (!meta) return null;
  // In a view of the past the site's own dates say nothing. The figures then end where they ended on that day.
  const { state, label, words } = freshnessOf(status, isLost, now, meta.releases.map((r) => r.next_release_at)), reach = meta.as_of ? undefined : status?.covers, week = reach?.week ?? latestPeriod(meta, "W"), last = reach?.month ?? latestPeriod(meta, "M");
  const refreshed = status?.refreshed_at ?? meta.retrieved_at, checked = status && ago(now - Date.parse(status.checked_at));
  const covers = [week && `the week to ${day(week)}`, last && month(last)].filter(Boolean).join(" and ");
  return (
    <>
      <button type="button" className={shell.fresh} aria-label="Data freshness" data-tip={meta.as_of ? undefined : `${words} They cover ${covers}.`.trim()} {...box.button}>
        {meta.as_of ? <>Weekly data to <b>{week && shortDay(week)}</b></> : (
          <><span className={shell.dot} data-state={state} />{label ? <b>{label}</b> : <><span>Data refreshed</span><b>{refreshed && shortDay(refreshed)}</b>{checked && <span className={s.more}>checked {checked}</span>}</>}</>
        )}
      </button>
      {box.open && (
        <Popover anchor={box.anchor} onClose={box.close} align="end" label="Data freshness" className={shell.sheet}>
          <h3>{meta.as_of ? `Data published by ${day(meta.as_of)}` : `Figures to ${covers}`}</h3>
          {!meta.as_of && words && <p className={s.why}>{words}</p>}
          <ReleaseTable meta={meta} zone={zone} />
          <div className={shell.rule} />
          <dl className={shell.facts}>
            {refreshed && <><dt>Refreshed</dt><dd>{moment(refreshed, zone)}</dd></>}
            {status && <><dt>Last checked</dt><dd>{moment(status.checked_at, zone)}, {checked}</dd></>}
            {status?.failed && <><dt>Last try</dt><dd>{moment(status.failed.at, zone)}<small>{status.failed.step}: {status.failed.reason}</small></dd></>}
            <dt>Data checks</dt><dd>{meta.checks_passed} of {meta.checks_total} passed</dd>
            <dt>Dataset</dt><dd>{meta.dataset_version}</dd>
            {status?.commit && <><dt>Code</dt><dd><a href={codeAt(status.commit)} target="_blank" rel="noreferrer">{status.commit}</a></dd></>}
          </dl>
          {hasScreen("about") && <div className={shell.sheetFoot}><Button small onClick={() => { box.close(); useApp.getState().open("about"); }}>About this public edition</Button></div>}
        </Popover>
      )}
    </>
  );
}
