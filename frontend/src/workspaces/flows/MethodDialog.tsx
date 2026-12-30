import { Dialog } from "@/ui";
import type { Network } from "./facts";
import s from "./flows.module.css";

/** How the figures are made, what they do not say, and what nobody publishes. All of it is in the server's words. */
export function MethodDialog({ net, onClose }: { net: Network; onClose: () => void }) {
  return (
    <Dialog title="Method and limits" width={680} onClose={onClose}>
      <div className={s.method}>
        <h3>How the figures are made</h3><ul>{net.method.map((m) => <li key={m}>{m}</li>)}</ul>
        <h3>What they do not say</h3><ul>{net.limitations.map((m) => <li key={m}>{m}</li>)}</ul>
        <h3>What EIA does not publish</h3><dl>{net.unavailable.map((u) => <div key={u.field}><dt>{u.field.charAt(0).toUpperCase() + u.field.slice(1)}</dt><dd>{u.reason}</dd></div>)}</dl>
        <p>Source: {net.source}</p>
      </div>
    </Dialog>
  );
}
