import { moment, period } from "@/ui";
import type { Meta } from "./meta";
import s from "./shell.module.css";

/** The two EIA reports: how far they reach, when they came out, and when the next ones are due. */
export function ReleaseTable({ meta, zone }: { meta: Meta; zone?: string }) {
  return (
    <table className={s.releases}>
      <thead><tr><th>EIA report</th><th>Data to</th><th>Published</th><th>Next</th></tr></thead>
      <tbody>
        {meta.releases.map((r) => (
          <tr key={r.freq}>
            <td>{r.name}</td><td>{period(r.period, r.freq)}</td><td>{moment(r.released_at, zone)}<small>{meta.release_bases[r.basis]}</small></td>
            <td>{moment(r.next_release_at, zone)}<small>{period(r.next_period, r.freq)}, {meta.release_bases[r.next_basis]}</small></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
