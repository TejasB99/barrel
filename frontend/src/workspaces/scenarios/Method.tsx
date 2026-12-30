import type { Schema } from "@/api/client";
import type { ScenarioResult } from "@/app/scenario";
import { Button, day, Dialog, withUnit } from "@/ui";
import s from "./scenarios.module.css";

/** How the baseline, the band and the account work, and what the model leaves out. All of it in the server's words. */
export function Method({ result: { baseline, band, accounting, limits }, onClose }: { result: ScenarioResult; onClose: () => void }) {
  return (
    <Dialog title="Method and limits" width={640} onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
      <div className={s.words2}>
        <h3>Baseline</h3>
        <p>{baseline.method}</p>
        <p>Stocks are known to {day(baseline.origin)} and monthly flows to {day(baseline.flows_through)}. {baseline.usual_miss_note}</p>
        {band && <><h3>{band.level}% band, from {band.draws} runs</h3><p>It covers: {band.covers}</p><p>It leaves out: {band.leaves_out}</p><p>{band.note}</p></>}
        <h3>Do the barrels add up?</h3>
        <p>{accounting.note}</p>
        <h3>Limits</h3>
        <ul>{limits.map((x) => <li key={x}>{x}</li>)}</ul>
      </div>
    </Dialog>
  );
}

/** The same for the answer to a reverse test: what happened when BARREL ran it forwards, what the band covers, and what the answer leaves out. */
export function ReverseMethod({ data: { status, check, timing, range, limits }, onClose }: { data: Schema<"ReverseResult">; onClose: () => void }) {
  const level = check && `${withUnit(check.level, "MMbbl")} on ${day(check.date)}`, target = check && withUnit(check.target, "MMbbl");
  return (
    <Dialog title="Method and limits" width={640} onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
      <div className={s.words2}>
        <h3>Does the answer hold?</h3>
        <p>{!check ? "No change is needed, so there is nothing to test." : status === "solved" ? `BARREL ran the answer forwards as a scenario with no response. Stocks then reach ${level}, and the target for that day is ${target}.${check.closes ? " The barrels add up on every day." : ""}` : `Even with the largest change that BARREL tries, stocks reach only ${level}. The target for that day is ${target}.`}</p>
        <p>{timing.note}</p>
        <h3>{range.level}% band, from {range.draws} runs</h3>
        <p>It covers: {range.covers}</p>
        <p>It leaves out: {range.leaves_out}</p>
        <h3>Limits</h3>
        <ul>{limits.map((x) => <li key={x}>{x}</li>)}</ul>
      </div>
    </Dialog>
  );
}
