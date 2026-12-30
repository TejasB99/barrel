import { useMemo } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/api/client";
import { useParam } from "@/app/params";
import { Button, ClassTag, DataTable, day, Loaded, num, NumberBox, Panel, publisher, Select, TextButton, type Column } from "@/ui";
import type { Parameters } from "./data";
import type { Run } from "./settings";
import s from "./process.module.css";

type Parameter = Parameters["parameters"][number];

/** Decimals that a value needs to show what it is. */
const digitsOf = (v: number) => (Math.abs(v) >= 99.95 ? 0 : Math.abs(v) >= 9.995 ? 1 : 2);

/** Every number that the model uses for this plant, with its range and its source. Any of them can be changed. */
export function Assumptions({ query, run, setRun, onClose }: { query: UseQueryResult<Parameters, ApiError>; run: Run; setRun: (run: Run) => void; onClose: () => void }) {
  const [about, setAbout] = useParam("about", "mine"), { data } = query, own = run.own;
  const set = (id: string, value: number | null) => { const { [id]: _, ...rest } = run.own; setRun({ ...run, own: value === null ? rest : { ...rest, [id]: value } }); };
  const groups = useMemo(() => new Map(data?.groups.map((g) => [g.id, g.name])), [data]), units = useMemo(() => new Map(data?.units.map((u) => [u.id, u.name])), [data]), sources = useMemo(() => new Map(data?.sources.map((x) => [x.id, x])), [data]);
  const mine = Object.keys(own).length, view = about === "mine" && !mine ? "all" : about;
  const rows = useMemo(() => (data?.parameters ?? []).filter((p) => (view === "all" ? true : view === "mine" ? p.id in own : view.startsWith("group.") ? p.group === view.slice(6) : p.process === view)), [data, view, own]);
  const columns = useMemo((): Column<Parameter>[] => [
    { id: "name", header: "Assumption", width: 330, grow: 2, value: (p) => p.name },
    {
      id: "yours", header: "Value", width: 92, value: (p) => own[p.id] ?? p.value,
      cell: (p) => <NumberBox small label={`${p.name}, ${p.unit}`} value={own[p.id] ?? p.value} digits={digitsOf(own[p.id] ?? p.value)} step={Math.abs(p.value) >= 10 ? 1 : 0.1} width={54} changed={p.id in own} onChange={(v) => set(p.id, v === null || Math.abs(v - p.value) < 1e-9 ? null : v)} />,
    },
    { id: "back", header: "Usual", width: 78, value: (p) => p.value, cell: (p) => (p.id in own ? <TextButton data-tip="Back to the usual value" onClick={() => set(p.id, null)}>{num(p.value, "", digitsOf(p.value))}</TextButton> : <span className={s.quiet}>{num(p.value, "", digitsOf(p.value))}</span>) },
    { id: "low", header: "Low", width: 60, value: (p) => p.low, text: (p) => (p.low === null ? "" : num(p.low, "", digitsOf(p.low))) }, { id: "high", header: "High", width: 60, value: (p) => p.high, text: (p) => (p.high === null ? "" : num(p.high, "", digitsOf(p.high))) },
    { id: "unit", header: "Unit", width: 150, grow: 0.6, align: "left", value: (p) => p.unit },
    {
      id: "source", header: "Source", width: 250, grow: 2, align: "left", value: (p) => (p.source ? sources.get(p.source)?.publisher : p.basis === "assumption" ? "BARREL's assumption" : null),
      cell: (p) => { const from = p.source ? sources.get(p.source) : undefined, words = [from?.publisher, from?.title, p.note].filter(Boolean).join("\n"); return <span className={s.source} data-tip={words || undefined}><ClassTag of={p.data_class} /><span>{from?.url ? <a href={from.url} target="_blank" rel="noreferrer">{publisher(from.publisher ?? "")}</a> : p.basis === "assumption" ? "Assumption" : (from?.publisher ?? "")}{p.note && <i className={s.quiet}> {p.note}</i>}</span></span>; },
    },
  ], [own, sources, run]);
  const options = [
    ...(mine ? [{ value: "mine", label: `Yours (${mine})` }] : []), { value: "all", label: "All assumptions" }, ...[...groups].map(([id, name]) => ({ value: `group.${id}`, label: name, group: "By kind" })),
    ...[...units].filter(([id]) => data?.parameters.some((p) => p.process === id)).map(([id, name]) => ({ value: id, label: name, group: "By unit" })),
  ];
  return (
    <Panel title="Assumptions of the model" note={data?.note} stale={query.isPlaceholderData} source="Public technical documents and BARREL's own assumptions, each named in its row" date={data && `Checked on ${day(data.checked)}`}
      tools={<><Select small label="Which assumptions" prefix="Show" value={options.some((o) => o.value === view) ? view : "all"} onChange={setAbout} options={options} />{mine > 0 && <Button small onClick={() => setRun({ ...run, own: {} })}>Usual values</Button>}<Button small quiet onClick={onClose}>Close</Button></>}>
      <Loaded query={query} rows={8}>{() => <DataTable label="Assumptions of the process model" columns={columns} rows={rows} rowKey={(p) => p.id} sectionOf={view === "all" || view === "mine" ? (p) => groups.get(p.group) ?? "" : undefined} empty="You have changed none of them." />}</Loaded>
    </Panel>
  );
}
