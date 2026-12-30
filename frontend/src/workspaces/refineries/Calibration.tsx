import { useMemo } from "react";
import { useApi } from "@/api/hooks";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Heatmap, LineChart } from "@/charts";
import { cx, DataTable, Delta, delta, Empty, inSentence, Loaded, month, num, Panel, Segmented, Select, SplitPane, Tabs, type Column } from "@/ui";
import { useThen, type Calibration as Answer } from "./data";
import s from "./calibration.module.css";

type Check = Answer["regions"][number];
type Score = Answer["scores"][number];
type Site = Answer["owners"][number];
type Basis = "regions" | "sum" | "single";
type Beside = "guesses" | "words";
/** From this miss on, in points of crude, a cell has the strongest colour. */
const STRONG = 4;
/** The model was set on the averages of this year, so only the later months test it. */
const SET_ON = 2025;
const USUAL_PRODUCT = "DISTILLATE";
/** Names over the narrow columns. The panel at the right has the full one. */
const HEADS: Record<string, string> = { GASOLINE: "Gasoline", DISTILLATE: "Diesel", JET: "Jet fuel", MIDDLE: "Diesel and jet", COKE: "Coke", ASPHALT: "Asphalt", RESID: "Fuel oil", LPG: "LPG", FUEL_GAS: "Fuel gas", GAIN: "Volume gain" };

/** The region of the model for the one on screen. The parts of the East Coast have no yields of their own. */
const regionOf = (region: string) => (/^P\d[A-Z]$/.test(region) ? region.slice(0, 2) : region);

/** How far the model's yields lie from EIA's, by region, year and product. Nothing is left out, also where the model is poor. */
export function Calibration() {
  const here = regionOf(useApp((a) => a.region)), [picked, setPicked] = useParam("cell", ""), [year, setYear] = useParam("year", ""), [basis, setBasis] = useParam<Basis>("against", "regions"), [beside, setBeside] = useParam<Beside>("beside", "guesses");
  const [region, product] = picked.includes(".") ? (picked.split(".") as [string, string]) : [here, USUAL_PRODUCT], query = useApi("/api/refining/calibration", { region, ...(year && { year: Number(year) }) }, useThen()), stale = query.isPlaceholderData;
  return (
    <Loaded query={query} rows={14} empty={(d) => !d.available && <Empty title="The model cannot be checked for this date">{d.reason}</Empty>}>
      {(d) => (
        <div className={s.page}>
          <p className={s.verdict}>{d.verdict ? <b>{d.verdict.headline}</b> : <><b>No verdict for this date.</b> {d.reason}</>}</p>
          <SplitPane id="refinery-calibration" initial={0.56} min={[500, 340]}>
            {basis === "single" ? <Single of={d} tools={<BasisSwitch basis={basis} setBasis={setBasis} />} stale={stale} /> : (
              <Panel title={basis === "sum" ? `Every refinery on its own, added up, ${SET_ON}` : `Model minus EIA, ${d.year}`} unit="points of crude" classes="ESTIMATED" stale={stale} source="EIA, monthly refinery yields" date={d.last_month ? `to ${month(d.last_month)}` : undefined}
                tools={<><BasisSwitch basis={basis} setBasis={setBasis} />
                  {basis === "regions" && <Select small label="Year" prefix="Year" value={String(d.year)} onChange={(y) => setYear(y === String(d.years.at(-1)) ? null : y)} options={[...d.years].reverse().map((y) => ({ value: String(y), label: String(y), hint: y === SET_ON ? "set on it" : y > SET_ON ? "a real test" : "" }))} />}</>}
                footer={basis === "sum" ? d.sites_note : <span>{d.roles.find((r) => r.id === d.regions[0]?.role)?.name} Red: the model makes too little. Teal: too much.</span>}>
                <Misses rows={basis === "sum" ? d.sites : d.regions} fits={d.fits} selected={{ region, product }} onPick={(r, p) => setPicked(r === here && p === USUAL_PRODUCT ? null : `${r}.${p}`)} />
              </Panel>
            )}
            <SplitPane id="refinery-calibration-right" direction="column" initial={0.5} min={[170, 150]}>
              <History of={d} product={product} stale={stale} />
              <div className={s.beside}>
                <Tabs label="More about the errors" value={beside} onChange={setBeside} options={[{ value: "guesses", label: "Against simple guesses" }, { value: "words", label: "Strong and weak spots" }]} />
                {beside === "words" ? <Words of={d} stale={stale} /> : <Scores of={d} product={product} stale={stale} />}
              </div>
            </SplitPane>
          </SplitPane>
        </div>
      )}
    </Loaded>
  );
}

const BasisSwitch = ({ basis, setBasis }: { basis: Basis; setBasis: (b: Basis) => void }) => (
  <Segmented small label="What is checked" value={basis} onChange={setBasis} options={[
    { value: "regions", label: "Regions", tip: "Each region as one plant, with the unit feeds that EIA reports" }, { value: "sum", label: "Sum of sites", tip: "Every refinery on its own with its usual settings, then added up by PADD" },
    { value: "single", label: "Single refineries", tip: "The few refineries whose owners publish yields" },
  ]} />
);

/** One row for each region, one column for each product. The cell is the miss with its sign. */
function Misses({ rows, fits, selected, onPick }: { rows: Check[]; fits: Answer["fits"]; selected: { region: string; product: string }; onPick: (region: string, product: string) => void }) {
  const { columns, lines } = useMemo(() => {
    const products = [...new Map(rows.map((r) => [r.id, HEADS[r.id] ?? r.name])).entries()], regions = [...new Map(rows.map((r) => [r.region, r.region_name])).entries()], at = new Map(rows.map((r) => [`${r.region}.${r.id}`, r]));
    return { columns: products, lines: regions.map(([id, label]) => ({ id, label, cells: products.map(([p]) => at.get(`${id}.${p}`)) })) };
  }, [rows]);
  const heat = useMemo(() => lines.map((l) => ({ id: l.id, label: l.id === "RD_EC" ? l.label : l.label.replace(" district", ""), values: l.cells.map((c) => c?.gap ?? null) })), [lines]), names = useMemo(() => columns.map(([, name]) => name), [columns]);
  return (
    <Heatmap label="Model minus EIA, in points of crude" unit="pp" scale="deviation" limit={STRONG} meaning="against EIA's yield" columns={names} rows={heat} none="n/a" selected={{ row: selected.region, column: columns.find(([id]) => id === selected.product)?.[1] ?? "" }}
      onPick={(row, column) => { const id = columns.find(([, name]) => name === column)?.[0]; if (id) onPick(row, id); }}
      details={(row, column) => {
        const c = lines.find((l) => l.id === row)?.cells[columns.findIndex(([, name]) => name === column)], fit = fits.find((f) => f.region === row);
        return c ? [{ name: "EIA", value: c.eia, unit: "%" }, { name: "Model", value: c.model, unit: "%" }, ...(c.year_before !== null ? [{ name: "EIA, a year earlier", value: c.year_before, unit: "%" }] : []), ...(fit ? [{ name: "Fit of the region", text: fit.fit }] : [])] : [];
      }} />
  );
}

/** The few refineries whose owners publish yields. It is the only direct test of an estimate for one site. */
function Single({ of: d, tools, stale }: { of: Answer; tools: React.ReactNode; stale: boolean }) {
  const columns = useMemo((): Column<Site>[] => [
    { id: "site", header: "Refinery", width: 170, grow: 1, value: (r) => r.refinery_name }, { id: "product", header: "Products", width: 150, grow: 0.6, align: "left", value: (r) => r.name }, { id: "year", header: "Year", width: 48, digits: 0, value: (r) => r.year, text: (r) => String(r.year) },
    { id: "reported", header: "Owner", width: 62, unit: "%", hideUnit: true, about: "Yield that the owner publishes, percent of throughput", value: (r) => r.reported }, { id: "model", header: "Model", width: 62, unit: "%", hideUnit: true, value: (r) => r.model },
    { id: "gap", header: "Miss", width: 62, unit: "pp", hideUnit: true, change: true, strong: true, value: (r) => r.gap },
    { id: "source", header: "Source", width: 150, grow: 1, align: "left", apart: true, value: (r) => r.source?.publisher ?? r.owner, cell: (r) => (r.source?.url ? <a href={r.source.url} target="_blank" rel="noreferrer" data-tip={r.source.title ?? undefined}>{r.source.publisher}</a> : r.owner) },
  ], []);
  return (
    <Panel title="Model against the yields that owners publish" unit="% of throughput" classes={["REPORTED", "ESTIMATED"]} stale={stale} tools={tools} footer={d.owners_note}>
      <DataTable label="Model against owners' yields" columns={columns} rows={d.owners} rowKey={(r) => `${r.refinery}.${r.id}.${r.year}`} sortable onSelect={(r) => useApp.getState().selectRefinery(r.refinery)} empty="No owner had published yields by this date." />
    </Panel>
  );
}

/** One product in one region: both yields, year by year. */
function History({ of: d, product, stale }: { of: Answer; product: string; stale: boolean }) {
  const { lines, name } = useMemo(() => {
    const rows = d.history.filter((r) => r.id === product), dates = rows.map((r) => `${r.year}-12-31`);
    return { name: rows[0]?.name ?? "", lines: [{ id: "eia", name: "EIA", unit: "%", dates, values: rows.map((r) => r.eia), colour: "--current" as const, data_class: "REPORTED" as const }, { id: "model", name: "Model", unit: "%", dates, values: rows.map((r) => r.model), colour: "--ink-2" as const, data_class: "ESTIMATED" as const }] };
  }, [d, product]);
  return (
    <Panel title={`${name}, ${d.region_name}`} unit="% of crude and other inputs" classes={["REPORTED", "ESTIMATED"]} stale={stale} footer={d.fits.find((f) => f.region === d.region)?.text}>
      {lines[0]!.dates.length ? <LineChart label={`${name} yield, ${d.region_name}: EIA and the model`} lines={lines} /> : <Empty title="No yearly comparison">EIA has no yields for this product and region.</Empty>}
    </Panel>
  );
}

const ROLE: Record<Score["role"], (r: Score) => string> = { earlier: () => "", set: () => "set on it", later: (r) => `real test, ${r.months} months` };
/** Is the model better than two simple guesses? */
function Scores({ of: d, product, stale }: { of: Answer; product: string; stale: boolean }) {
  const rows = useMemo(() => d.scores.filter((x) => x.id === product).sort((a, b) => b.year - a.year), [d, product]), name = rows[0]?.name ?? "";
  const columns = useMemo((): Column<Score>[] => {
    const best = (r: Score) => Math.min(r.model, r.year_before ?? Infinity, r.us_average ?? Infinity), mark = (r: Score, v: number | null) => <span className={cx(v !== null && v <= best(r) + 1e-9 && s.best)}>{v === null ? "n/a" : num(v, "pp")}</span>;
    return [
      { id: "year", header: "Year", width: 150, grow: 1, digits: 0, value: (r) => r.year, cell: (r) => <span>{r.year}<i className={s.role}>{ROLE[r.role](r)}</i></span> },
      { id: "model", header: "Model", width: 62, unit: "pp", hideUnit: true, value: (r) => r.model, cell: (r) => mark(r, r.model) },
      { id: "before", header: "Last year's yield", width: 84, unit: "pp", hideUnit: true, about: "Miss of somebody who repeats EIA's yields of the year before", value: (r) => r.year_before, cell: (r) => mark(r, r.year_before) }, { id: "us", header: "US yield for all", width: 78, unit: "pp", hideUnit: true, about: "Miss of somebody who uses the US average for every PADD", value: (r) => r.us_average, cell: (r) => mark(r, r.us_average) },
      { id: "bias", header: "Model, with sign", width: 78, unit: "pp", hideUnit: true, about: "Average miss with its sign. Plus means that the model makes too much", value: (r) => r.bias, text: (r) => delta(r.bias, "pp") },
    ];
  }, []);
  return (
    <Panel title={`Average miss for ${inSentence(name)}, five PADDs`} unit="points of crude" classes="DERIVED" stale={stale} note="smallest in bold" footer={d.limitations[1]}>
      <DataTable label={`Average miss for ${inSentence(name)}`} columns={columns} rows={rows} rowKey={(r) => String(r.year)} wrapHead empty="No PADD has this product in both sources." />
    </Panel>
  );
}

/** What the errors say, in the server's words. */
function Words({ of: d, stale }: { of: Answer; stale: boolean }) {
  return (
    <Panel title="What the errors say" classes="DERIVED" stale={stale}>
      {!d.verdict ? <Empty title="No verdict for this date">{d.reason}</Empty> : (
        <div className={`${s.words} fades`}>
          <ul>{d.verdict.points.map((x) => <li key={x}>{x}</li>)}</ul>
          <h3>Weak spots</h3><ul className={s.weak}>{d.verdict.weak.map((x) => <li key={x}>{x}</li>)}</ul>
          {d.misfits.length > 0 && <><h3>Misses since {SET_ON - 1} that point one way</h3><ul className={s.weak}>{d.misfits.map((m) => <li key={m.id}><b>{m.name} <Delta value={m.gap} unit="pp" />.</b> {m.text}</li>)}</ul><p>{d.misfits_note}</p></>}
        </div>
      )}
    </Panel>
  );
}
