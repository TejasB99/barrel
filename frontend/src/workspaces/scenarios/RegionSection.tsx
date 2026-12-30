import { of, useScenarioHere } from "@/app/scenario";
import side from "@/app/side.module.css";
import { useApp } from "@/app/store";
import { Button, Delta, ErrorNote, Num, Skeleton, cx, day, dimmed, shortSpan } from "@/ui";
import { balanceOf } from "./shared";

const LINES = ["total_supply", "total_disposition", "stocks_end", "days_supply"];

/** Before the published figures, because the reader turned the scenario on. */
export const first = true;

/** The scenario that the reader shows everywhere, for the region in the side panel. Nothing appears in the other modes. */
export default function RegionSection({ product, region }: { product: string; region: string }) {
  const at = useApp((a) => a.at), isLab = useApp((a) => a.workspace === "scenarios"), here = useScenarioHere({ product, region, at });
  if (!here) return null;
  const { name, gap, error, retry, result, isCurrent } = here;
  if (gap) return <section className={side.section}><p className={side.title}>Scenario: {name}</p><p>{gap.reason}</p><p style={{ marginTop: 8 }}><Button small onClick={() => useApp.getState().set(gap.fix.patch)}>{gap.fix.label}</Button></p></section>;
  if (error) return <section className={side.section}><ErrorNote inline error={error} title="The scenario has no result" onRetry={retry} /></section>;
  const cell = result && of(result.cells, region, product), reading = result && of(result.readings, region, product), balance = result && balanceOf(result, region, product);
  if (!cell || !reading || !balance) return <section className={side.section}><Skeleton rows={5} /></section>;
  return (
    <section className={cx(side.section, dimmed(!isCurrent))}>
      <p className={side.title}>Scenario: {name}</p>
      <div className={side.lead}><Delta value={cell.gap} unit="MMbbl" /><small>MMbbl against its baseline</small>{cell.changed && <small className={side.when}>{day(cell.gap_date)}</small>}</div>
      <p className={side.meaning}>{reading.headline}</p>
      <table className={side.lines} style={{ marginTop: 8 }}>
        <thead><tr><th>{shortSpan(balance.period.start, balance.period.end)}</th><th>Baseline</th><th>Scenario</th><th>Change</th></tr></thead>
        <tbody>{balance.rows.filter((r) => LINES.includes(r.id)).map((r) => { const f = balance.figure(r.id)!; return <tr key={r.id}><td>{r.label}, {r.unit}</td><td><Num value={f.baseline} unit={r.unit} /></td><td><Num value={f.scenario} unit={r.unit} /></td><td><Delta value={f.change} unit={r.unit} /></td></tr>; })}</tbody>
      </table>
      {!isLab && <p style={{ marginTop: 8 }}><Button small onClick={() => useApp.getState().open("scenarios")}>Open the scenario</Button></p>}
    </section>
  );
}
