import { Dialog, Kbd } from "@/ui";
import { useKeys } from "./keys";
import { WORKSPACES } from "./registry";
import s from "./shell.module.css";

const TABLE: [string[], string][] = [
  [["Arrows"], "Move from cell to cell"], [["Enter"], "Open the lineage of a figure"], [["Right", "Left"], "Open or close a row, in the first column"],
  [["Page Up", "Page Down"], "Move a screen at a time"], [["Home", "End"], "First or last column"],
];
const Row = ({ keys, children }: { keys: string[]; children: string }) => <li><span>{children}</span><span>{keys.map((k, i) => <Kbd key={i}>{k}</Kbd>)}</span></li>;

/** Works while the pointer or the focus is in a panel, so the live list does not always have it. */
const FULL = { key: "f", label: "Show the panel under the pointer in full screen" };

/** Every shortcut that works on the current screen. It reads the live list, so it cannot fall out of date. */
export function HelpSheet({ onClose }: { onClose: () => void }) {
  const shortcuts = useKeys((k) => k.shortcuts), seen = new Set<string>();
  const live = [FULL, ...shortcuts].toReversed().filter((x) => !seen.has(x.key) && seen.add(x.key)).toReversed();
  return (
    <Dialog title="Keyboard shortcuts" width={640} onClose={onClose}>
      <div className={s.keys}>
        <section><h3>Everywhere</h3><ul>{live.map((x) => <Row key={x.key} keys={[x.key === " " ? "Space" : x.key.toUpperCase()]}>{x.label}</Row>)}<Row keys={["Esc"]}>Close what is open</Row></ul></section>
        <section><h3>In a table</h3><ul>{TABLE.map(([keys, text]) => <Row key={text} keys={keys}>{text}</Row>)}</ul></section>
        <section style={{ gridColumn: "1 / -1" }}><h3>Go to a screen</h3><ul style={{ columns: 2, columnGap: 28 }}>{WORKSPACES.map((w) => <Row key={w.id} keys={["G", w.key.toUpperCase()]}>{w.label}</Row>)}</ul></section>
      </div>
    </Dialog>
  );
}
