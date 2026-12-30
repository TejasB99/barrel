import { lazy, Suspense, useCallback, useMemo, useState, type CSSProperties } from "react";
import { useApi } from "@/api/hooks";
import { inPlace, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { SeasonalChart } from "@/charts";
import { Button, cx, DataTable, day, Empty, ErrorNote, inSentence, num, NumberBox, Panel, Segmented, Select, Skeleton, SplitPane, TextButton, usePanelData, useSize, type Column, type Option } from "@/ui";
import { useRoom, type Ranked } from "@/workspaces/flows/columns";
import { modelRegion, useKnown, useThen, type List, type Row } from "./data";
import { active, clearFilters, queryOf, setFilter, slateOf, useDirectory, type Filters } from "./filters";
import { StatusMark } from "./StatusMark";
import s from "./directory.module.css";

const MapStage = lazy(async () => ({ default: (await import("@/map/MapStage")).MapStage }));
type Lens = "units" | "output";

/** Short names over narrow columns, with the width of each. The tooltip has the full name. */
const UNIT_HEADS: Record<string, [string, number]> = { VDU: ["Vacuum", 56], COKER: ["Coker", 50], FCC: ["FCC", 46], HCU: ["Hydro\u00adcracker", 58], REFORMER: ["Reformer", 60], ALKY: ["Alky", 44], ISOM: ["Isom", 44] };
/** Height of the table without its rows, and the least height of a chart that is worth reading. */
const AROUND = 124, ROW = 24, CHART = 176;

/** Every refinery that fits the filters, on the map and in a table, with what was reported about them. */
export function Directory() {
  const { filters, region, query, every, isBare } = useDirectory(), vocab = useVocab(), place = vocab.region(region), [lens, setLens] = useParam<Lens>("lens", "units"), refinery = useApp((a) => a.refinery), [pointed, setPointed] = useState<string | null>(null);
  const data = isBare ? undefined : query.data, stale = query.isPlaceholderData, rows = data?.refineries ?? NONE, [box, size] = useSize<HTMLDivElement>(), isWide = size.width >= 760, { selectRefinery, set } = useApp.getState();
  const all = useMemo(() => (data ? columnsFor(data, lens, isWide) : []), [data, lens, isWide]), about = place ? inPlace(place) : "", highlight = useMemo(() => (pointed ? { kind: "refinery" as const, id: pointed } : null), [pointed]);
  const ids = useMemo(() => (isBare ? new Set<string>() : data ? new Set(data.refineries.map((r) => r.id)) : null), [data, isBare]), places = useMemo(() => (rows.length ? rows.map(({ lon, lat }) => ({ lon, lat })) : null), [rows]);
  const known = useKnown(), room = useRoom(all, size.width), hasRoom = !query.error && !!(data || isBare) && size.height - AROUND - rows.length * ROW >= CHART;
  const parent = place?.parent, wider = parent && vocab.region(parent), point = useCallback((r: Row | null) => setPointed(r?.id ?? null), []);

  // A name that the reader looks for often belongs to another region.
  const isLost = region !== "US" && active(filters).length > 0 && (isBare || (!!data && !stale && !rows.length)), far = useApi("/api/refineries", queryOf(filters, {}), { enabled: isLost, ...useThen() }), found = far.isPlaceholderData ? undefined : far.data?.refineries, first = found?.slice(0, 3).map((r) => r.name) ?? [];
  const nothing = isBare && !active(filters).length ? (
    <Empty title={`There is no refinery ${about}`} action={wider && <Button small onClick={() => set({ region: wider.id })}>Show {wider.id === "US" ? "the United States" : wider.name}</Button>}>EIA lists none there. The region takes its fuel from others.</Empty>
  ) : (
    <Empty title={`No refinery ${about} fits these filters`} action={<>{isLost && !!found?.length && <Button small onClick={() => set({ region: "US" })}>Show {found.length === 1 ? "it" : `all ${found.length}`}</Button>}<Button small quiet={isLost && !!found?.length} onClick={clearFilters}>Clear the filters</Button></>}>
      {!isLost ? (every.data ? `EIA lists ${every.data.total.count} sites in the country.` : "") : !found ? "" : found.length ? `Elsewhere: ${first.join(", ")}${found.length > first.length ? ` and ${found.length - first.length} more` : ""}.` : "None fits in the rest of the country either."}
    </Empty>
  );

  return (
    <div className={s.page}>
      <FilterBar filters={filters} options={every.data?.options} />
      <SplitPane id="refinery-list" initial={0.65} min={[420, 260]}>
        <div ref={box} className={s.list}>
          <Panel title={`Refineries ${about}`} classes={["REPORTED", "DERIVED", "ESTIMATED"]} hug stale={stale} note={data && active(filters).length > 0 ? "filtered" : undefined} source={data?.source} date={data && `Capacity on ${day(data.capacity_date)}`}
            tools={<Segmented small label="Columns" value={lens} onChange={setLens} options={[{ value: "units", label: "Reported units", tip: "Capacity of each main unit, from EIA's list" }, { value: "output", label: "Estimated output", tip: "Crude run and yields from the process model at the region's average rate" }]} />}
            footer={data && rows.length > 0 && <div className={s.total}><b>{data.total.text}</b>{lens === "output" && " Runs and yields are estimates: regional averages applied to each site."}{known !== null && data.released > known && ` ${data.note}`}</div>}>
            {query.error ? <ErrorNote error={query.error} onRetry={() => void query.refetch()} /> : isBare || (data && !rows.length) ? nothing : !data ? <Skeleton rows={12} /> : (
              <DataTable label={`Refineries ${about}`} {...room} rows={rows} rowKey={(r) => r.id} sortable selected={refinery} follow onSelect={(r) => selectRefinery(r.id)} onHover={point} rowTip={(r) => `${r.operator}, part of ${r.parent}`} wrapHead />
            )}
          </Panel>
          {hasRoom && <Utilization region={modelRegion(region)} />}
        </div>
        <SplitPane id="refinery-side" direction="column" initial={0.56} min={[220, 120]}>
          <div className={s.map}>
            <Suspense fallback={<Skeleton rows={8} />}><MapStage preset="refineries" height="100%" plants={ids} places={places} highlight={highlight} /></Suspense>
          </div>
          {query.error ? <Panel title={`Reported events ${about}`}><p className={s.words}>The reports come with the list of refineries.</p></Panel> : <Reported data={data} isBare={isBare} stale={stale} about={about} />}
        </SplitPane>
      </SplitPane>
    </div>
  );
}
const NONE: Row[] = [];

/** The filters in one row. Each one says how many refineries it would leave in the whole country. */
function FilterBar({ filters: f, options: o }: { filters: Filters; options: List["options"] | undefined }) {
  const [text, setText] = useState<string | null>(null), vocab = useVocab(), region = useApp((a) => a.region), units = f.unit ? f.unit.split(".") : [];
  const all = (label: string): Option => ({ value: "", label }), from = (list: { id: string; name: string; count: number }[] | undefined, none: string): Option[] => [all(none), ...(list ?? []).map((x) => ({ value: x.id, label: x.name, hint: String(x.count) }))];
  const pick = (name: keyof Filters) => (value: string) => setFilter({ [name]: value });
  return (
    <div className={s.filters} role="group" aria-label="Filters">
      <label className={s.find}><input type="search" aria-label="Find a refinery" placeholder="Name, company or place" value={text ?? f.q ?? ""} maxLength={80} autoComplete="off" spellCheck={false}
        onChange={(e) => { setText(e.target.value); setFilter({ q: e.target.value.trim() }); }} onBlur={() => setText(null)} onKeyDown={(e) => { if (e.key === "Escape" && (text ?? f.q)) { e.preventDefault(); setText(null); setFilter({ q: "" }); } }} /></label>
      <Select label="Region" value={region} onChange={(id) => useApp.getState().set({ region: id })} options={vocab.regions.map((r) => ({ value: r.id, label: r.name, brief: r.short, hint: o?.padd.find((p) => p.id === r.id)?.count.toString() }))} />
      <Select label="State" value={f.st ?? ""} onChange={pick("st")} options={from(o?.state, "Any state")} />
      <Select label="Company" value={f.op ?? ""} width={134} onChange={pick("op")} options={from(o?.operator, "Any company")} />
      <Select label="Has a unit" value="" onChange={(id) => setFilter({ unit: id && !units.includes(id) ? [...units, id].join(".") : (f.unit ?? "") })} options={[{ value: "", label: units.length ? "And a unit" : "Any units" }, ...(o?.unit ?? []).filter((u) => !units.includes(u.id)).map((u) => ({ value: u.id, label: u.name, hint: String(u.count) }))]} />
      {units.map((u) => <button key={u} type="button" className={s.chip} onClick={() => setFilter({ unit: units.filter((x) => x !== u).join(".") })} aria-label={`Do not ask for a ${inSentence(o?.unit.find((x) => x.id === u)?.name ?? u)}`}>{o?.unit.find((x) => x.id === u)?.name ?? u}<i aria-hidden="true">{"\u00d7"}</i></button>)}
      <Select label="Class" value={f.kind ?? ""} onChange={pick("kind")} options={from(o?.kind, "Any class")} />
      <Select label="Makes most of, estimated" value={f.main ?? ""} onChange={pick("main")} options={from(o?.main_product, "Any main product").map((x) => (x.value ? { ...x, brief: `Mostly ${inSentence(x.label)}` } : x))} />
      <Select label="EIA's label" value={f.eia ?? ""} onChange={pick("eia")} options={from(o?.eia_class, "Any label by EIA").map((x) => (x.value ? { ...x, label: `${x.label} on EIA's list`, brief: `EIA: ${x.label.toLowerCase()}` } : x))} />
      <Select label="Status report" value={f.status ?? ""} onChange={pick("status")} options={from(o?.status, "Any status")} />
      <span className={s.size}><span>Crude</span><NumberBox label="Smallest crude capacity, thousand barrels a day" value={f.min ? Number(f.min) : null} placeholder="0" onChange={(v) => setFilter({ min: v ? String(v) : "" })} min={0} max={2000} step={10} width={30} /><span>to</span><NumberBox label="Largest crude capacity, thousand barrels a day" value={f.max ? Number(f.max) : null} placeholder={o ? num(o.largest_kbd, "", 0) : ""} onChange={(v) => setFilter({ max: v === null ? "" : String(v) })} min={0} max={2000} step={10} unit="kb/d" width={30} /></span>
      {active(f).length > 0 && <TextButton onClick={clearFilters}>Clear</TextButton>}
    </div>
  );
}

/** How much each column matters. A narrow table leaves out the last ones first, so that no column is cut at its edge. */
const NEED: Record<Lens, string[]> = {
  units: ["name", "capacity", "state", "padd_share", "FCC", "COKER", "HCU", "padd", "kind", "complexity", "VDU", "REFORMER", "ALKY", "company", "ISOM", "site"],
  output: ["name", "capacity", "run", "diesel", "slate", "gasoline", "jet", "padd_share", "state", "main", "padd", "company", "site"],
};
const columnsFor = (data: List, lens: Lens, isWide: boolean): Ranked<Row>[] => everyColumn(data, lens, isWide).map((c) => ({ ...c, need: NEED[lens].indexOf(c.id) }));

function everyColumn(data: List, lens: Lens, isWide: boolean): Column<Row>[] {
  const note = new Map(data.columns.map((c) => [c.id, c.note])), isOne = new Set(data.refineries.map((r) => r.padd)).size < 2;
  const head: Column<Row>[] = [
    { id: "name", header: "Refinery", width: 170, grow: 1, value: (r) => r.name, cell: (r) => <span className={s.name}><StatusMark of={r.status} closed={!!r.closed} /><span data-tip-cut={r.name}>{r.name}</span>{r.closed && <i>closed</i>}{r.eia_class === "idle" && <i data-tip="Idle on the day of EIA's list. That is not a present status.">idle in list</i>}</span> },
    { id: "state", header: "State", width: 44, align: "left", value: (r) => r.state }, ...(isOne ? [] : [{ id: "padd", header: "PADD", width: 44, value: (r: Row) => Number(r.padd.slice(1)), text: (r: Row) => r.padd.slice(1) }]),
    { id: "capacity", header: "Crude capacity", width: 62, unit: "kb/d", hideUnit: true, strong: true, about: `${note.get("capacity_kbd")} kb/d`, value: (r) => r.capacity_kbd || null, text: (r) => (r.capacity_kbd ? num(r.capacity_kbd, "kb/d") : "none") }, { id: "padd_share", header: "Share of PADD", width: 58, unit: "%", hideUnit: true, about: note.get("share_of_padd_pct"), value: (r) => r.share_of_padd_pct, text: (r) => (r.share_of_padd_pct === null ? "" : `${num(r.share_of_padd_pct, "%")}%`) },
  ];
  // Whose it is and where it stands. The name often says both, so these come last.
  const tail: Column<Row>[] = [
    { id: "company", header: "Company", width: 150, grow: 0.7, align: "left", value: (r) => r.parent, cell: (r) => <span className={s.cut} data-tip-cut={r.parent}>{r.parent}</span> }, { id: "site", header: "Town", width: 116, grow: 0.5, align: "left", value: (r) => r.site, cell: (r) => <span className={s.cut} data-tip-cut={r.site}>{r.site}</span> },
  ];
  if (lens === "output") {
    return [
      ...head, { id: "run", header: "Crude run, est.", width: 60, unit: "kb/d", hideUnit: true, about: note.get("throughput_kbd"), value: (r) => r.throughput_kbd, text: (r) => (r.throughput_kbd === null ? "" : num(r.throughput_kbd, "kb/d")) },
      { id: "slate", header: "Yields, % of crude, est.", width: 190, grow: 1.4, align: "left", about: "From the process model: gasoline, jet fuel, diesel and heating oil, and everything else", head: <span className={s.key}><i className={s.gasoline} />Gasoline<i className={s.jet} />Jet<i className={s.diesel} />Diesel<i className={s.rest} />Rest</span>, value: (r) => r.diesel_pct, cell: (r) => <Slate row={r} /> },
      ...([["gasoline", "Gasoline", "gasoline_pct"], ["jet", "Jet", "jet_pct"], ["diesel", "Diesel", "diesel_pct"]] as const).map(([id, header, field]): Column<Row> => ({ id, header, width: id === "gasoline" ? 58 : 50, unit: "%", hideUnit: true, about: note.get(field), value: (r) => r[field], text: (r) => (r[field] === null ? "" : `${num(r[field], "%")}%`) })),
      { id: "main", header: "Makes most of", width: 96, grow: 0.6, align: "left", about: note.get("main_product"), value: (r) => r.main_product_name ?? "" }, ...tail,
    ];
  }
  return [
    ...head, { id: "complexity", header: "Complexity", width: 66, unit: "index", hideUnit: true, digits: 1, about: note.get("complexity"), value: (r) => r.complexity, text: (r) => (r.complexity === null ? "" : num(r.complexity, "", 1)) },
    ...Object.entries(UNIT_HEADS).map(([id, [header, width]]): Column<Row> => ({ id, header, width, unit: "kb/d", hideUnit: true, group: `Main units, kb/d${isWide ? ". Line: size against the crude unit" : ""}`, about: `${data.options.unit.find((u) => u.id === id)?.name}. Capacity on a stream day, a day on which the unit runs without a stop. The line under a figure is its size against the crude unit`, value: (r) => r.unit_kbd[id] ?? null, text: (r) => (r.unit_kbd[id] ? num(r.unit_kbd[id], "kb/d") : ""),
      cell: (r) => <UnitCell row={r} id={id} /> })),
    { id: "kind", header: "Class", width: 96, align: "left", value: (r) => r.kind_name }, ...tail,
  ];
}

/** The size of a unit, with a bar for its share of the crude unit. An empty cell means that EIA lists none. */
function UnitCell({ row, id }: { row: Row; id: string }) {
  const v = row.unit_kbd[id];
  return v ? <span className={s.unit} style={{ "--share": `${Math.min(100, row.capacity_kbd ? (100 * v) / row.capacity_kbd : 100)}%` } as CSSProperties}>{num(v, "kb/d")}</span> : null;
}

function Slate({ row }: { row: Row }) {
  const x = slateOf(row);
  if (!x) return <span className={s.none}>{row.closed ? "Closed" : row.capacity_kbd ? "Idle in EIA's list" : "No crude unit"}</span>;
  const part = (name: keyof typeof x, words: string) => <i key={name} className={s[name]} style={{ width: `${x[name]}%` }} data-tip={`${words} ${num(x[name], "%")}% of crude`} />;
  return <span className={s.slate}>{part("gasoline", "Gasoline")}{part("jet", "Jet fuel")}{part("diesel", "Diesel and heating oil")}{part("rest", "Everything else")}</span>;
}

/** Weekly utilization of the region: the only reported figure on how hard these plants run. The estimates for single ones start from it. */
function Utilization({ region }: { region: string }) {
  const query = useApi("/api/seasonal", { key: `W.utilization.CRUDE.${region}` }, useThen()), d = query.data, name = useVocab().region(region)?.name ?? "";
  return (
    <Panel title={`Refinery utilization, ${name}`} unit="% of crude capacity" classes="REPORTED" stale={query.isPlaceholderData} source="EIA, weekly" date={d && `Week ending ${day(d.at)}`} footer="The estimated runs of single refineries use the latest week.">
      {query.error ? <ErrorNote error={query.error} onRetry={() => void query.refetch()} /> : !d ? <Skeleton rows={6} /> : <SeasonalChart label={`Refinery utilization, ${name}: this year, last year and the usual range`} data={d} />}
    </Panel>
  );
}

type News = List["events"][number];

/** What public sources reported about the refineries of the table: outages, fires, maintenance, sales. */
function Reported({ data, isBare, stale, about }: { data: List | undefined; isBare: boolean; stale: boolean; about: string }) {
  return (
    <Panel title={`Reported events ${about}`} classes="REPORTED" stale={stale} note={data?.events.length ? "latest first" : undefined} footer={data?.events_note}>
      {isBare ? <p className={s.words}>There is no refinery in the table, and so no report about one.</p> : !data ? <Skeleton rows={4} />
        : data.events.length ? <Newslist events={data.events} /> : <p className={s.words}>BARREL's library has no event at {data.refineries.length === 1 ? "this refinery" : "these refineries"}. That does not mean that nothing happened.</p>}
    </Panel>
  );
}

function Newslist({ events }: { events: News[] }) {
  const chosen = useApp((a) => a.refinery);
  usePanelData(useMemo(() => ({
    name: "Reported events", columns: [{ label: "When" }, { label: "What was reported" }, { label: "Kind" }, { label: "Refinery" }, { label: "Report" }, { label: "Source" }, { label: "Address" }],
    rows: () => events.map((e) => [e.when, e.title, e.category_name, e.names.join(", "), e.fact, e.source?.publisher ?? null, e.source?.url ?? null]),
  }), [events]), "table");
  return (
    <ul className={`${s.news} fades`}>
      {events.map((e) => {
        const id = e.refinery_ids[0], from = e.source;
        return (
          <li key={e.id} className={cx(e.timing !== "past" && s.live, chosen !== null && e.refinery_ids.includes(chosen) && s.mine)}>
            <span>{e.when}</span>
            <div>
              <button type="button" data-tip={e.fact ?? undefined} onClick={() => id && useApp.getState().selectRefinery(id)}>{e.title}</button>
              <small>{e.category_name}{e.timing === "open" && ", no end reported"}. {from?.url ? <a href={from.url} target="_blank" rel="noreferrer" data-tip={[from.title, from.published].filter(Boolean).join("\n")}>{from.publisher}</a> : from?.publisher}</small>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
