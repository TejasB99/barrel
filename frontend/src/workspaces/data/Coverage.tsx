import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { atStart, Button, Empty, inSentence, Loaded, Panel, period, SplitPane, usePanelData } from "@/ui";
import { cellId, firstCell, type Cell } from "./facts";
import { Line } from "./Line";
import { Matrix } from "./Matrix";
import s from "./coverage.module.css";

type Answer = Schema<"Coverage">;

/** What exists for a product: from when to when each line runs in each region, and where the holes are. */
export function Coverage() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), freq = useApp((a) => a.freq), asOf = useApp((a) => a.asOf), vocab = useVocab();
  const query = useApi("/api/data/coverage", { product, freq }), name = vocab.product(product)?.name ?? product, shown = useLabel(query, name), [id, setId] = useParam("cell", "");
  const cell = useMemo(() => { const cells = query.data?.cells ?? []; return cells.find((c) => cellId(c) === id) ?? firstCell(cells, region); }, [query.data, id, region]);
  const how = query.data?.freq === "W" ? "Weekly" : "Monthly";
  return (
    <Loaded query={query} rows={14} empty={(d) => !d.cells.length && <Nothing name={inSentence(shown)} freq={d.freq} isTooEarly={asOf !== null && (d.freq === "M" || !!vocab.product(d.product)?.weekly_regions.length)} />}>
      {(d) => (
        <SplitPane id="data-coverage" direction="column" initial="content" most={0.72} min={[190, 196]}>
          <Panel title={`${how} figures for ${inSentence(shown)}`} classes="REPORTED" stale={query.isPlaceholderData} source="EIA" date={`Newest ${d.freq === "M" ? "month" : "week"}: ${period(d.latest, d.freq)}`}
            footer="Each bar runs from the first figure to the last on one time axis. A break in a bar is a period without a figure. A light tick is a date on which EIA changed what the line holds.">
            <Export data={d} />
            <Matrix data={d} selected={cell ? cellId(cell) : null} isChosen={!!cell && cellId(cell) === id} onSelect={(c) => setId(cellId(c))} />
          </Panel>
          {cell ? <Line cell={cell} data={d} onSelect={(c) => setId(cellId(c))} /> : <div />}
        </SplitPane>
      )}
    </Loaded>
  );
}

/** Either EIA never publishes this product for the chosen frequency, or the reader has gone back to a time before the first figure. */
function Nothing({ name, freq, isTooEarly }: { name: string; freq: string; isTooEarly: boolean }) {
  const { set } = useApp.getState(), [now, other, by] = freq === "W" ? ["weekly", "monthly", "month"] : ["monthly", "weekly", "week"];
  return (
    <Empty title={`There are no ${now} figures for ${name}`}
      action={isTooEarly ? <Button onClick={() => set({ asOf: null })}>Back to today</Button> : <Button onClick={() => set({ freq: freq === "W" ? "M" : "W" })}>{`Show ${other} figures`}</Button>}>
      {isTooEarly ? "EIA had published none by the date on screen." : `EIA reports this product by ${by} only.`}
    </Empty>
  );
}

const STATUS: Record<string, string> = { complete: "no gaps", gaps: "has gaps", ended: "ended", none: "not published" };

function Export({ data }: { data: Answer }) {
  const vocab = useVocab();
  usePanelData(useMemo(() => ({
    name: "Coverage",
    columns: [{ label: "Product" }, { label: "Line" }, { label: "Region" }, { label: "Status" }, { label: "First figure", freq: data.freq }, { label: "Last figure", freq: data.freq }, { label: "Figures" }, { label: "Of these, zero" }, { label: "Blank in between" }, { label: "Periods since the last figure" }, { label: "Gaps" }, { label: "Reason" }, { label: "Changes of definition" }, { label: "Series" }],
    rows: () => data.cells.map((c: Cell) => [vocab.product(c.product)?.name ?? c.product, c.component_name, vocab.region(c.region)?.name ?? c.region, atStart(STATUS[c.status] ?? c.status), c.start, c.end, c.observations, c.zeros, c.missing, c.silent,
      (c.gaps ?? []).map((g) => (g.periods === 1 ? g.start : `${g.start} to ${g.end}`)).join("; "), c.reason, c.changes.map((x) => `${x.date}: ${x.what}`).join(" "), c.key]),
  }), [data, vocab]), "table");
  return <span className={s.none} />;
}
