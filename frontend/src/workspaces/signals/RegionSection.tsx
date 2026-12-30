import { useApi } from "@/api/hooks";
import side from "@/app/side.module.css";
import { useApp } from "@/app/store";
import { Button, cx, day, delta, dimmed, ErrorNote, Num, num, Skeleton } from "@/ui";
import { useCoverage, useStale, useSubject } from "./data";

/** The tightness of the region on screen, for the panel beside every workspace. Nothing appears where there is no score. */
export default function RegionSection({ product, region }: { product: string; region: string }) {
  const { at, week, key } = useSubject(), here = useApp((a) => a.workspace === "signals");
  const { query: known, ready, gap, early } = useCoverage("tightness", { product, region, week }), query = useApi("/api/signals/tightness", { product, region, at }, { enabled: ready }), stale = useStale(query, key), d = query.data, failed = [known, query].find((x) => x.error);
  if (gap || early) return null;
  if (failed?.error) return <section className={side.section}><ErrorNote inline error={failed.error} title="The tightness score could not be loaded" onRetry={() => void failed.refetch()} /></section>;
  if (!d) return <section className={side.section}><Skeleton rows={4} /></section>;
  return (
    <section className={cx(side.section, dimmed(stale))}>
      <p className={side.title}>Tightness score</p>
      <div className={side.lead}><Num of={d.score} unit="" digits={0} /><small>of 100, {d.band_label.toLowerCase()}</small><small className={side.when}>{day(d.at)}</small></div>
      <p className={side.meaning}>{delta(d.change_1w, "", 0)} on the week and {delta(d.change_4w, "", 0)} over four weeks. {d.limitations[0]}</p>
      <table className={side.lines} style={{ marginTop: 8 }}>
        <thead><tr><th>Part</th><th data-tip="0 is loose and 100 is tight, against the same weeks in the last five years">Score</th><th data-tip="What the part adds to 50 or takes from it">Points</th></tr></thead>
        <tbody>{d.parts.filter((p) => p.points !== null).map((p) => <tr key={p.id}><td data-tip={p.sentence}>{p.label}</td><td>{num(p.tightness, "", 0)}</td><td>{delta(p.points, "", 1)}</td></tr>)}</tbody>
      </table>
      {!here && <p style={{ marginTop: 8 }}><Button small onClick={() => useApp.getState().open("signals")}>Open market signals</Button></p>}
    </section>
  );
}
