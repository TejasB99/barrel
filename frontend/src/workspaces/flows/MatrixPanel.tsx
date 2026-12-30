import { useMemo, useRef, useState } from "react";
import { useApi } from "@/api/hooks";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, DataTable, delta, Empty, ErrorNote, month, num, Panel, Popover, Segmented, Skeleton, useSize, type Column } from "@/ui";
import { inText, useNames, type Flows } from "./data";
import { awayOf, cellOf, classesIn, matrix, origins, REGIONS, shade, STEPS, verdict, type MatrixRow, type Network } from "./facts";
import s from "./flows.module.css";

type By = "all" | "pipeline" | "marine" | "rail";
const BY: { value: By; label: string }[] = [{ value: "all", label: "All" }, { value: "pipeline", label: "Pipeline" }, { value: "marine", label: "Tanker and barge" }, { value: "rail", label: "Rail" }];
/** One kind of transport inside a sentence: "by rail", "no rail movements". */
const WAY: Record<string, { by: string; kind: string }> = { pipeline: { by: "by pipeline", kind: "pipeline" }, marine: { by: "by tanker and barge", kind: "tanker or barge" }, rail: { by: "by rail", kind: "rail" } };
const OPEN = new Set(["imports"]), SHUT = new Set<string>();
/** Room for each heading, also when it is bold. */
const WIDTHS: Record<(typeof REGIONS)[number], number> = { P1: 74, P2: 64, P3: 76, P4: 100, P5: 78 }, OUT = { shipments: 72, exports: 62 };
/** Where the barrels came from gets the room that the figures leave, up to the longest name of a trade region. */
const nameWidth = (width: number) => Math.max(116, Math.min(204, width - [...Object.values(WIDTHS), ...Object.values(OUT)].reduce((a, b) => a + b)));
/** The heading of the table, a row, and how many countries of origin have to be in view before they open by themselves. */
const HEAD = 45, ROW = 24, SOME = 3;

/** Who supplies whom, for all five regions at once. Colour marks what is unusual for the month. */
export function MatrixPanel({ flows }: { flows: Flows }) {
  const { product, at, net, corridor, pick } = flows, names = useNames(), [by, setBy] = useParam<By>("by", "all"), [asked, setAsked] = useParam<"" | "open" | "shut">("origins", ""), [measure, body] = useSize<HTMLDivElement>();
  const one = useApi("/api/flows/network", { product, at, mode: by, scope: "domestic" }, { enabled: by !== "all" }), query = by === "all" ? { data: net, error: flows.error, stale: flows.stale, retry: flows.retry } : { data: one.data, error: one.error, stale: one.isPlaceholderData, retry: () => void one.refetch() };
  const { data } = query, mode = data?.mode ?? "all", way = WAY[mode], rows = useMemo(() => (data ? matrix(data, mode) : []), [data, mode]), trade = useMemo(() => (data && mode === "all" ? origins(data) : []), [data, mode]);
  // The countries of origin stay folded until the reader opens them, or until there is room for a few of them.
  const wide = asked ? asked === "open" : trade.length > 0 && body.height >= HEAD + ROW * (rows.length + Math.min(SOME, trade.length));
  const hover = useApp((a) => a.hover), pointed = useApp((a) => a.hoverRegion), region = useApp((a) => a.region), selectRegion = useApp((a) => a.selectRegion);

  const columns = useMemo((): Column<MatrixRow>[] => {
    const cell = (id: string) => (r: MatrixRow) => r.cells[id], text = (id: string) => (r: MatrixRow) => (r.cells[id] ? num(r.cells[id].value, "kb/d") : "");
    const base = (id: string) => ({
      id, unit: "kb/d", hideUnit: true, value: (r: MatrixRow) => cell(id)(r)?.value, text: text(id), lineage: (r: MatrixRow) => (cell(id)(r)?.edge ? null : (cell(id)(r)?.explain ?? cell(id)(r)?.ref)), onOpen: (r: MatrixRow) => { const e = cell(id)(r)!.edge!; pick(`${e.origin}>${e.destination}`); }, canOpen: (r: MatrixRow) => !!cell(id)(r)?.edge,
      tone: (r: MatrixRow) => { const v = cell(id)(r)?.edge?.volume; return v && shade(v); }, tip: (r: MatrixRow) => tipOf(r, id),
    });
    return [
      { id: "name", header: "From", width: nameWidth(body.width), value: (r) => r.name, onOpen: (r) => selectRegion(r.id), canOpen: (r) => r.kind === "region" },
      ...REGIONS.map((id) => ({ ...base(id), header: names.region(id), group: "To", width: WIDTHS[id], grow: 1, strong: id === region })),
      { ...base("shipments"), header: "Shipments", about: "To all other regions", width: OUT.shipments, grow: 1, ...(mode === "all" && { group: "Out of the region" }) },
      ...(mode === "all" ? [{ ...base("exports"), header: "Exports", group: "Out of the region", about: "To other countries", width: OUT.exports, grow: 1 }] : []),
    ];
  }, [names, pick, region, selectRegion, body.width, mode]);

  const place = data && corridor ? cellOf(corridor, wide && mode === "all", net ?? data) : null, title = "Who supplies whom", what = data && names.product(data.product), note = what && [what, way?.by].filter(Boolean).join(", ");
  const none = !!way && !!data && !data.edges.length, shown = none ? [] : [...rows, ...(wide ? trade : [])];
  return (
    <Panel title={title} unit={none ? undefined : "kb/d"} classes={classesIn(shown.flatMap((r) => Object.values(r.cells).filter((c) => c !== undefined)))} note={note} stale={query.stale} source="EIA" date={data && month(data.period)} tools={<Segmented small label="Transport" value={by} onChange={setBy} options={BY} />}
      footer={data && !none && <Notes net={data} />}>
      {query.error ? <ErrorNote error={query.error} onRetry={query.retry} /> : !data ? <Skeleton rows={9} /> : none ? (
        <Empty title={`No ${way.kind} movements`} action={<Button small onClick={() => setBy(null)}>Show all transport</Button>}>EIA reports none for {inText(what!)} in {month(data.period)}.{mode === "rail" && " Of the products in BARREL, it measures rail for crude oil, ethanol, biodiesel and renewable diesel only."}</Empty>
      ) : (
        <div ref={measure} className={s.fill}><DataTable label={`${title}, ${note}, ${month(data.period)}`} columns={columns} rows={rows} rowKey={(r) => r.id} weight={(r) => (r.kind === "total" ? "total" : undefined)} selectedCell={place} open={wide ? OPEN : SHUT} onOpenChange={(o) => setAsked(o.size ? "open" : "shut")}
          childrenOf={(r) => (r.kind !== "imports" ? undefined : trade.length ? trade : (data.notes.find((n) => n.includes("by country"))?.split(/(?<=\.) /)[0] ?? "EIA lists no countries of origin for this month."))}
          rowTip={(r) => (r.kind === "net" ? "What came from other regions minus what went to them" : r.kind === "total" ? "Receipts from the other four regions, and shipments and exports of all five" : undefined)}
          onHover={(r) => hover(r?.kind === "region" ? r.id : null)} pointed={pointed} /></div>
      )}
    </Panel>
  );
}

/** What a cell says when the pointer rests on it. */
function tipOf(r: MatrixRow, column: string): string | undefined {
  const c = r.cells[column], v = c?.edge?.volume;
  if (!c) return column === r.id ? "Movements inside a region are not reported." : undefined;
  if (c.value === null || !v) return c.value === null ? c.why : undefined;
  const usual = awayOf(v) !== null ? `${delta(awayOf(v), "%", 0)}% against the five-year average of ${num(v.avg, "kb/d")}. ` : "";
  return `${c.edge!.origin_name} to ${c.edge!.destination_name}: ${usual}${typeof c.edge!.high.value === "number" ? `Highest in five years: ${num(c.edge!.high.value, "kb/d")} in ${month(c.edge!.high.month!)}.` : ""}`;
}

/** What the colours mean, and whether the movements add up. */
function Notes({ net }: { net: Network }) {
  const [open, setOpen] = useState(false), anchor = useRef<HTMLButtonElement>(null), c = net.conservation;
  return (
    <div className={s.sum}>
      <span className={s.scale} data-tip={`A difference under ${STEPS.least} kb/d has no colour. Over a month that is about one pipeline batch.`}>Against the 5-yr average: {([["lower", `${STEPS.strong}% below`], ["low", `${STEPS.light}% below`], ["high", `${STEPS.light}% above`], ["higher", `${STEPS.strong}% above`]] as const).map(([tone, words]) => <span key={tone}><i className={s[tone]} />{words}</span>)}</span>
      {c && c.checks.length > 0 && <Button ref={anchor} quiet small className={s.plain} aria-expanded={open} onClick={() => setOpen(!open)}>{verdict(c.checks)}</Button>}
      {net.mode !== "all" && <span>Imports and exports are left out, because BARREL has no split of them by transport.</span>}
      {open && c && (
        <Popover anchor={anchor} onClose={() => setOpen(false)} label="Do the movements add up?" side="top" className={s.checks}>
          <h3>Do the movements add up?</h3>
          <table><thead><tr><th>Check</th><th>Gap, {month(net.period)}</th><th>Largest in {c.checks[0]!.months_checked} months</th></tr></thead>
            <tbody>{c.checks.map((x) => x.passed === null ? <tr key={x.id}><td>{x.name}</td><td colSpan={2}>EIA has no figures to compare</td></tr> : <tr key={x.id}><td>{x.name}</td><td>{num(x.gap_kb, "kb")} kb</td><td>{num(x.largest_kb, "kb")} kb{(x.largest_kb ?? 0) >= 0.5 && x.largest_month ? `, ${month(x.largest_month)}` : ""}</td></tr>)}</tbody></table>
          <p>A check fails if the gap is more than {num(c.tolerance_kb, "kb")} thousand barrels in the month. {c.note}</p>
        </Popover>
      )}
    </div>
  );
}
