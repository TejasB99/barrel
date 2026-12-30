import { useMemo, type ReactNode } from "react";
import { cx, DataTable, num, Panel, type Column } from "@/ui";
import type { Result } from "./data";
import { gapText, shortRoute } from "./facts";
import s from "./supply.module.css";

type Case = Result["sensitivity"][number];

/** Whether the answer survives a change in one kind of assumption. */
export function WhatIf({ answer: r, stale, tools, onPick, onPoint }: { answer: Result; stale: boolean; tools?: ReactNode; onPick: (id: string) => void; onPoint: (id: string | null) => void }) {
  const best = r.options.find((o) => o.rank === 1), base = best?.landed.value ?? null, moved = r.sensitivity.filter((c) => c.changes_winner).length, to = r.destination.name;
  const isBarred = r.options.length > 0 && [...r.options, ...r.needs_price].every((o) => o.specification.status === "failed");
  const columns = useMemo((): Column<Case>[] => [
    { id: "label", header: "Test", width: 212, grow: 1, value: (c) => c.label },
    { id: "name", header: "Next barrel from", width: 210, grow: 1.4, align: "left", value: (c) => c.name,
      cell: (c) => <span className={cx(s.next, c.changes_winner && s.moved)}><span data-tip-cut={c.name ?? undefined}>{!c.changes_winner ? "the same option" : c.name ? shortRoute(c.name, to) : "nothing arrives in time"}</span>{c.hypothetical && <i className={cx(s.tag, s.made)} data-tip="Its price at the origin is a hypothetical example.">example</i>}</span> },
    { id: "landed", header: "Landed", width: 56, unit: "$/bbl", hideUnit: true, value: (c) => c.landed.value, text: (c) => (c.landed.value === null ? "" : num(c.landed.value, "$/bbl")) },
    { id: "change", header: "Change", width: 58, unit: "$/bbl", hideUnit: true, value: (c) => (c.landed.value === null || base === null ? null : c.landed.value - base), text: (c) => (c.landed.value === null || base === null ? "" : gapText(c.landed.value - base)), about: "Against the landed cost at the top of the ranking" },
  ], [base, to]);
  return (
    <Panel title="What would change the answer" unit="$/bbl" classes="SCENARIO" stale={stale} tools={tools} note={best && (moved ? `${moved} of ${r.sensitivity.length} tests move the next barrel to another origin or ship` : "No test moves the next barrel")}>
      <DataTable label="What would change the answer" columns={columns} rows={r.sensitivity} rowKey={(c) => c.id} onSelect={(c) => { if (c.option) onPick(c.option); }} onHover={(c) => onPoint(c?.option ?? null)} rowTip={(c) => c.text}
        empty={`Nothing is ranked, so there is no answer to test. ${isBarred ? "Choose another grade or place." : "Type a price or choose a later date."}`} />
    </Panel>
  );
}
