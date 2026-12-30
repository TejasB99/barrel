import { memo, useMemo } from "react";
import { useApp } from "@/app/store";
import { Button, DataTable, delta, inSentence, num, NumberBox, Panel, Slider, TextButton, type Column } from "@/ui";
import type { Result } from "./data";
import { nameOf } from "./diagram/names";
import { PRODUCTS } from "./diagram/plan";
import { flowsAt, type Flow } from "./facts";
import s from "./process.module.css";

interface PlaceProps {
  result: Result;
  /** A unit, a product, the gas plant or the gasoil tanks. */
  place: string;
  /** Percent of the unit that runs, and the reader's own highest rate for it. */
  running: number; limit: number | undefined;
  onRunning: (unit: string, percent: number) => void; onLimit: (unit: string, kbd: number | null) => void;
  stale: boolean; onPick: (place: string) => void; onList: (unit: string) => void;
}

/** One place of the diagram: what runs in and out, down to the thin streams, and for a unit how much of it runs. */
export const Place = memo(function Place({ result, place, running, limit, onRunning, onLimit, stale, onPick, onList }: PlaceProps) {
  const isProduct = (PRODUCTS as readonly string[]).includes(place), unit = result.units.find((u) => u.id === place), name = nameOf(result, place), changed = result.data_class === "SCENARIO";
  const rows = useMemo(() => flowsAt(result, place), [result, place]);
  const columns = useMemo((): Column<Flow>[] => [
    { id: "name", header: "Stream", width: 128, grow: 1.2, value: (r) => r.name },
    { id: "place", header: isProduct ? "From" : "From or to", width: 112, grow: 1, align: "left", value: (r) => r.placeName },
    { id: "usual", header: "Usual", width: 54, unit: "kb/d", hideUnit: true, value: (r) => r.usual }, { id: "now", header: "Now", width: 54, unit: "kb/d", hideUnit: true, strong: true, value: (r) => r.now },
    ...(changed ? [{ id: "change", header: "Change", width: 58, unit: "kb/d", hideUnit: true, change: true, value: (r: Flow) => r.now - r.usual }] : []),
    { id: "share", header: "Share", width: 56, unit: "%", hideUnit: true, about: isProduct ? `Share of all ${inSentence(name)}` : "Share of all that runs in, or of all that runs out", value: (r) => r.share, text: (r) => `${num(r.share, "%")}%` },
  ], [isProduct, changed, name]);
  return (
    <Panel title={isProduct ? `What goes into ${inSentence(name)}` : name} unit="kb/d" classes={result.data_class} stale={stale} tools={unit?.exists && <Button small quiet onClick={() => onList(place)}>Its assumptions</Button>}>
      <div className={s.place}>
        {unit && (unit.exists ? <Unit unit={unit} running={running} limit={limit} onRunning={onRunning} onLimit={onLimit} /> : <p className={s.words}>EIA lists no {inSentence(unit.name)} at {result.plant.kind === "refinery" ? "this refinery" : "these refineries"}. The diagram keeps its place, so that plants can be compared.</p>)}
        {isProduct && <Product result={result} id={place} changed={changed} />}
        <DataTable label={`Streams, ${inSentence(name)}`} columns={columns} rows={rows} rowKey={(r) => r.id} sectionOf={isProduct ? undefined : (r) => r.way} onSelect={(r) => { if (r.place !== "MARKET" && r.place !== "CRUDE" && r.place !== "FUEL" && r.place !== "HYDROGEN") onPick(r.place); }} empty={unit && !unit.exists ? " " : "Nothing runs here."} />
      </div>
    </Panel>
  );
});

function Unit({ unit: u, running, limit, onRunning, onLimit }: { unit: Result["units"][number] } & Pick<PlaceProps, "running" | "limit" | "onRunning" | "onLimit">) {
  return (
    <div className={s.unit}>
      <span>Running</span><Slider compact label={`${u.name}, percent that runs`} value={running} original={100} source="" min={0} max={100} step={5} digits={0} unit="%" onChange={(v) => onRunning(u.id, v)} />
      <span data-tip="The most that the model sends to this unit. Leave it empty for the model's own limit.">Highest rate</span>
      <NumberBox small label={`Highest rate of the ${inSentence(u.name)}, thousand barrels a day`} value={limit ?? null} placeholder={num(u.limit_kbd, "kb/d")} changed={limit !== undefined} onChange={(v) => onLimit(u.id, v)} min={0} max={u.capacity_kbd} step={u.capacity_kbd >= 100 ? 5 : 1} unit="kb/d" width={42} />
      <p>{u.counts === "product" ? "Makes" : "Takes"} {num(u.charge_kbd, "kb/d")} kb/d, {num(u.load_pct, "%")}% of its {num(u.capacity_kbd, "kb/d")} kb/d on a stream day.{u.waiting_kbd >= 0.05 && ` ${num(u.waiting_kbd, "kb/d")} kb/d of feed finds no room.`}{running < 100 && ` ${num(100 - running, "%", 0)}% of it is out.`}</p>
    </div>
  );
}

/** What a product is made of, and why it changed. */
function Product({ result, id, changed }: { result: Result; id: string; changed: boolean }) {
  const p = result.products.find((x) => x.id === id), b = result.blend, causes = p ? ([["your settings", p.from_settings_kbd], ["units that are out", p.from_units_kbd], ["crude that the plant does not run because of them", p.from_crude_kbd]] as const).filter(([, v]) => Math.abs(v) >= 0.05) : [];
  const isMixed = id === "GASOLINE" && b.octane !== null && b.vapor_pressure_psi !== null, high = id === "DISTILLATE" && b.high_sulfur_diesel_kbd >= 0.05;
  if (!p || (!isMixed && !high && !(changed && causes.length))) return null;
  return (
    <p className={s.words}>
      {isMixed && <>Before ethanol: octane <b>{num(b.octane, "", 1)}</b>, at least {num(b.octane_min, "", 1)}. Vapor pressure <b>{num(b.vapor_pressure_psi, "", 1)} psi</b>, at most {num(b.vapor_pressure_max_psi, "", 1)}. Butane <b>{num(b.butane_pct, "%")}%</b>. </>}
      {high && <>{num(b.high_sulfur_diesel_kbd, "kb/d")} kb/d found no room in a treater and leaves with high sulfur. </>}
      {changed && causes.length > 0 && <>The change of {delta(p.change_kbd, "kb/d")} kb/d comes from {causes.map(([name, v], i) => <span key={name}>{i > 0 && (i === causes.length - 1 ? " and " : ", ")}{name} (<b>{delta(v, "kb/d")}</b>)</span>)}.</>}
    </p>
  );
}

/** What stops the plant from making more, and what to know about this run. */
export const Limits = memo(function Limits({ result, stale }: { result: Result; stale: boolean }) {
  const { limits, outside, notes, doubts } = result, isNew = result.data_class === "SCENARIO";
  return (
    <Panel title="What holds the plant back" classes={result.data_class} stale={stale}>
      <div className={`${s.list} fades`}>
        {limits.length ? <ul>{limits.map((l) => <li key={l.id} className={isNew && l.new ? s.new : undefined}>{l.text}{isNew && l.new && <span className={s.quiet}> New in this run.</span>}</li>)}</ul> : <p>No unit is full in this run.</p>}
        {outside.length > 0 && <><h3>Your values outside the range of their source</h3><ul>{outside.map((o) => <li key={o.id} className={s.new}>{o.name}: {num(o.value, o.unit)}, usually {num(o.low, o.unit)} to {num(o.high, o.unit)} {o.unit}</li>)}</ul></>}
        {[...notes, ...doubts].length > 0 && <><h3>About this run</h3><ul>{[...notes, ...doubts].map((x) => <li key={x}>{x}</li>)}</ul></>}
      </div>
    </Panel>
  );
});

/** Yields of this run against ten years of EIA's yields for the region. It is the quickest test of whether a run is plausible. */
export const Yields = memo(function Yields({ result, stale }: { result: Result; stale: boolean }) {
  // Each row is centred on the usual yield of the region, so that a distance means the same in all of them.
  const h = result.history, reach = h ? Math.max(8, ...h.rows.flatMap((r) => [r.pct, r.base_pct, r.high_pct, r.low_pct].map((v) => Math.abs(v - r.middle_pct)))) * 1.08 : 1, moved = result.data_class === "SCENARIO", showMethod = () => useApp.getState().set({ params: { ...useApp.getState().params, tab: "calibration" } });
  return (
    <Panel title="Yields against EIA's" unit="% of inputs" classes={[result.data_class, "REPORTED"]} stale={stale} source="EIA, monthly refinery yields" date={h ? h.region_name : undefined}>
      {!h ? <p className={s.words}>EIA has no yields for this view, so there is nothing to compare with.</p> : (
        <div className="fades" style={{ overflow: "auto" }}>
          <div className={s.yields}>
            {h.rows.map((r) => { const at = (v: number) => `${50 + (50 * (v - r.middle_pct)) / reach}%`, wide = `${(50 * (r.high_pct - r.low_pct)) / reach}%`; return [
              <span key={r.id}>{r.name}</span>,
              <span key={`${r.id} range`} className={s.range} role="img" aria-label={`${r.name}: ${num(r.pct, "%")}% in this run. EIA: ${num(r.low_pct, "%")} to ${num(r.high_pct, "%")}% in nine months of ten.`}>
                <i className={s.band} style={{ left: at(r.low_pct), width: wide }} /><i className={s.middle} style={{ left: at(r.middle_pct) }} />{moved && <i className={s.was} style={{ left: at(r.base_pct) }} />}<i className={s.is} style={{ left: at(r.pct) }} />
              </span>,
              <b key={`${r.id} now`}>{num(r.pct, "%")}</b>, <small key={`${r.id} usual`}>{num(r.low_pct, "%")} to {num(r.high_pct, "%")}</small>,
            ]; })}
          </div>
          <p className={s.key}><span><i className={s.is} />This run</span>{moved && <span><i className={s.was} />Usual run</span>}<span><i className={s.band} />The region in nine months of ten</span></p>
          <p className={s.words}>{h.text} {result.fit?.text} <TextButton onClick={showMethod}>See every miss</TextButton></p>
        </div>
      )}
    </Panel>
  );
});
