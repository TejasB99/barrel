import { useMemo, type CSSProperties, type ReactNode } from "react";
import { daysBetween } from "@/app/periods";
import { useApi } from "@/api/hooks";
import { useApp } from "@/app/store";
import { ClassTag, cx, day, month, Num, num, NumberBox, Select, shortDay, TextButton, usePanelData, withUnit, type DataClass } from "@/ui";
import { put, toUnit, type Ask, type Catalogue, type Way } from "./ask";
import type { CostLine, Option, Result } from "./data";
import { GROUPS, gapText, isExample, landedCalculation, lineCalculation, ruleCalculation, SPEC, spareText } from "./facts";
import { useOwnPrice } from "./Unpriced";
import s from "./trip.module.css";

export const range = (low: number | null, high: number | null) => (low !== null && high !== null && high - low > 0.005 ? `${num(low, "$/bbl")} to ${num(high, "$/bbl")}` : "");
const EVERY: Record<Way, string> = { pipeline: "every pipeline", marine: "every ship", rail: "every train", truck: "every truck" };
/** The basis of a cost in a narrow column. The tooltip and the panel at the right have all of it. */
const BASIS: Record<string, string> = { "Worked out from public figures": "Worked out", "Hypothetical example": "Example" };
/** The server lists only costs that apply. This line is there for whatever they leave out. */
const OTHER: CostLine = { id: "other", part: "other", label: "Other costs", value: null, low: null, high: null, unit: "$/bbl", data_class: "SCENARIO", basis: "None entered", how: "Anything that the lines above leave out, such as demurrage. A credit takes a minus sign.", as_of: null, source_ids: [] };

interface TripProps { answer: Result; option: Option; catalogue: Catalogue; ask: Ask; change: (patch: Partial<Ask>) => void }

/** One option in full: every cost, when it lands, how much the route can carry, and how far to trust it. A box holds a figure that the reader can change. */
export function Trip({ answer: r, option: o, catalogue, ask, change }: TripProps) {
  const own = useOwnPrice({ ask, change }), typed = own.of(o.source_id), stored = useApi("/api/prices/imports", undefined, { timeless: true }).data?.series ?? [], mine = ask.edits.filter((e) => e.option === o.id);
  const edit = (line: string, value: number | null) => change({ edits: put(ask.edits, (e) => e.option === o.id && e.line === line, value === null ? null : { option: o.id, line, value }) });
  const setPrice = (value: number | null) => own.set(o.source_id, value === null ? null : { place: o.source_id, value, unit: "$/bbl" });
  const lines = o.lines.some((l) => l.id === "other") ? o.lines : [...o.lines, OTHER], isEdited = (line: string) => mine.some((e) => e.line === line);
  /** What the reader typed. A box shows it even while the server refuses it, or works on it. */
  const entry = (line: string) => mine.find((e) => e.line === line)?.value;

  usePanelData(useMemo(() => ({
    name: `Landed cost from ${o.source}, ${o.route}`, columns: [{ label: "Cost" }, { label: "Value", unit: "$/bbl" }, { label: "Low", unit: "$/bbl" }, { label: "High", unit: "$/bbl" }, { label: "Basis" }, { label: "How" }],
    rows: () => [...o.lines.map((l) => [l.label, l.value, l.low, l.high, l.basis, l.how]), ["Landed cost", o.landed.value, o.landed_low, o.landed_high, "Sum of the lines", ""]],
  }), [o]), "table");

  return (
    <div className={s.trip}>
      <table className={s.costs} aria-label={`Costs from ${o.source}`}>
        <colgroup><col /><col className={s.cBox} /><col className={s.cRange} /><col className={s.cBasis} /></colgroup>
        <thead><tr><th scope="col">Cost</th><th scope="col">$/bbl</th><th scope="col">Range</th><th scope="col">Basis</th></tr></thead>
        <tbody>
          {lines.map((l) => l.id === "origin"
            ? <Line key={l.id} line={l} option={o} answer={r} isMine={!!typed} entry={typed && "value" in typed ? toUnit(typed.value, typed.unit, "$/bbl") : undefined} onSet={setPrice} />
            : <Line key={l.id} line={l} option={o} answer={r} isMine={isEdited(l.id)} entry={entry(l.id)} onSet={(v) => edit(l.id, v)} />)}
        </tbody>
        <Totals option={o} answer={r} />
      </table>

      {stored.length > 0 && (
        <div className={cx(s.boxes, s.stored)}>
          <Select small label={`Your imported price for ${o.source}`} prefix="Your imported price" value={typed && "series" in typed ? typed.series : ""} onChange={(id) => own.set(o.source_id, id ? { place: o.source_id, series: id } : null)}
            options={[{ value: "", label: "not used" }, ...stored.map((x) => ({ value: x.id, label: x.name, hint: `to ${shortDay(x.end)}` }))]} />
        </div>
      )}
      <Part title="What it takes to win"><p>{o.what_changes}</p></Part>
      <Timing option={o} answer={r} catalogue={catalogue} ask={ask} change={change} isMine={isEdited("transit_days")} entry={entry("transit_days")} onTravel={(v) => edit("transit_days", v)} />
      <Room option={o} rate={r.rate_kbd} isMine={isEdited("available_kb")} entry={entry("available_kb")} onSet={(v) => edit("available_kb", v)} />
      <Part title="Grade" value={SPEC[o.specification.status]}>
        <p>{o.specification.text.replace(/^Not checked\. /, "")}</p>
        {o.specification.rule && <p className={s.small}>Rule: <TextButton data-tip="The rule and the documents behind it" onClick={() => useApp.getState().explainCalculation(ruleCalculation(o, r.grade.name, r.destination.name))}>{o.specification.rule}</TextButton></p>}
      </Part>
      {o.price_move && <Part title="Price risk on the way" value={`${gapText(o.price_move.low)} to ${gapText(o.price_move.high)} $/bbl`}><p>{o.price_move.text}</p></Part>}
      <Part title="Confidence" value={o.confidence.level}><ul>{o.confidence.reasons.map((x) => <li key={x}>{x}</li>)}</ul></Part>
      {(o.ends_note || o.conditions.length > 0) && <Part title="Good to know"><ul>{[o.ends_note, ...o.conditions].map((x) => x && <li key={x}>{x}</li>)}</ul></Part>}
      {mine.length > 0 && <div className={s.undo}><TextButton onClick={() => change({ edits: ask.edits.filter((e) => e.option !== o.id) })}>Undo {mine.length === 1 ? "your change" : `your ${mine.length} changes`} to this trip</TextButton></div>}
    </div>
  );
}

/** One cost: its amount, the range it can take, and where it comes from. */
function Line({ line: l, option: o, answer: r, isMine, entry, onSet }: { line: CostLine; option: Option; answer: Result; isMine: boolean; entry?: number; onSet: (value: number | null) => void }) {
  const shown = entry ?? l.value, isOrigin = l.id === "origin", colour = GROUPS.find((g) => g.parts.includes(l.part))?.colour, usual = l.usual, ref = isOrigin ? o.origin_price.ref : null;
  const open = () => { const { explain, explainCalculation } = useApp.getState(); if (ref) explain(ref); else explainCalculation(lineCalculation(l, r.sources, `${l.label}, ${o.source}`)); };
  return (
    <tr data-line={l.id}>
      <th scope="row"><i className={s.dot} style={colour && ({ "--part": `var(${colour})` } as CSSProperties)} /><span data-tip-cut={l.label}>{l.label}</span></th>
      <td><NumberBox small label={`${l.label}, $/bbl`} value={shown === null ? null : Number(shown.toFixed(4))} digits={2} changed={isMine} onChange={(v) => onSet(v !== null && typeof usual === "number" && Math.abs(v - usual) < 0.005 ? null : v)}
        placeholder={isOrigin ? "price" : l.id === "other" ? "0.00" : "n/a"} min={isOrigin ? 0.01 : l.id === "quality" || l.id === "other" ? -1000 : 0} max={1000} step={isOrigin ? 0.5 : 0.05} width={48} /></td>
      <td className={s.range}>{range(l.low, l.high)}</td>
      <td className={s.basis}><span>
        <ClassTag of={l.data_class as DataClass} />
        {isMine ? <TextButton className={s.back} data-tip={l.how} aria-label={`Take back your figure for ${l.label}`} onClick={() => onSet(null)}>{typeof usual === "number" ? `Back to ${num(usual, "$/bbl")}` : isOrigin && isExample(o) ? "Remove example" : "Remove"}</TextButton>
          : <TextButton className={s.from} data-tip={l.how} onClick={open}>{BASIS[l.basis] ?? l.basis}</TextButton>}
      </span></td>
    </tr>
  );
}

function Totals({ option: o, answer: { local, destination, sources } }: { option: Option; answer: Result }) {
  const gap = o.versus_local.value;
  return (
    <tfoot>
      <tr>
        <th scope="row">Landed cost</th><td>{o.landed.value === null ? <span className={s.none} data-tip="Type a price at the origin to see what this barrel costs when it lands.">no price</span> : <Num of={o.landed} lineage={() => landedCalculation(o, sources)} />}</td>
        <td className={s.range}>{range(o.landed_low, o.landed_high)}</td><td className={s.words}>{o.landed_cents !== null && withUnit(o.landed_cents, "c/gal")}</td>
      </tr>
      {local && (
        <tr className={s.local}>
          <th scope="row"><span data-tip-cut={local.price.note ?? undefined}>{local.is_here ? `Price in ${destination.name}` : local.price.note}</span></th><td><Num of={local.price} /></td><td className={s.range}>{local.price.period && shortDay(local.price.period)}</td>
          <td className={s.words}>{o.versus_local.note ? <span data-tip={o.versus_local.note}>another grade</span> : gap !== null ? (Math.abs(gap) < 0.005 ? "lands at this" : `lands ${num(Math.abs(gap), "$/bbl")} ${gap < 0 ? "below" : "above"}`) : !local.is_here && "for another place"}</td>
        </tr>
      )}
    </tfoot>
  );
}

export const Part = ({ title, value, children }: { title: string; value?: string; children: ReactNode }) => <section className={s.part}><h3>{title}{value && <span>{value}</span>}</h3>{children}</section>;

/** From the order to the day the barrels are needed. The light block is the range of dates on which they could land. */
function Timing({ option: o, answer: { order_date: start, needed_by: need }, catalogue, ask, change, isMine, entry, onTravel }: { option: Option; answer: Result; catalogue: Catalogue; ask: Ask; change: (patch: Partial<Ask>) => void; isMine: boolean; entry?: number; onTravel: (days: number | null) => void }) {
  const t = o.timing, way = o.mode as Way, wait = catalogue.waits.find((w) => w.mode === way), days = Math.max(daysBetween(start, need), daysBetween(start, t.arrive_late ?? need), 1) * 1.02;
  const at = (date: string) => `${((daysBetween(start, date) / days) * 100).toFixed(1)}%`, block = (from: string, to: string) => ({ left: at(from), width: `calc(${((daysBetween(from, to) / days) * 100).toFixed(1)}% + 1px)` });
  const setWait = (v: number | null) => { const { [way]: _, ...rest } = ask.waits; change({ waits: v === null ? rest : { ...rest, [way]: v } }); }, waits = ask.waits[way] !== undefined;
  return (
    <Part title="Timing" value={spareText(t)}>
      {t.load && t.arrive && t.arrive_early && t.arrive_late && (
        <div className={s.line} role="img" aria-label={t.text}>
          <i className={s.waiting} style={block(start, t.load)} data-tip={`Wait to load, until ${shortDay(t.load)}`} /><i className={s.moving} style={block(t.load, t.arrive)} data-tip={`Travel and unloading, until ${shortDay(t.arrive)}`} />
          <i className={s.window} style={block(t.arrive_early, t.arrive_late)} data-tip={`Could land from ${shortDay(t.arrive_early)} to ${shortDay(t.arrive_late)}`} /><i className={s.need} style={{ left: at(need) }} />
          <b style={{ left: 0 }}>Order {shortDay(start)}</b><b className={s.top} style={{ left: at(t.arrive) }}>Lands {shortDay(t.arrive)}</b><b className={s.last} style={{ left: at(need) }}>Needed {shortDay(need)}</b>
        </div>
      )}
      <p>{t.text}{t.order_by && t.status !== "late" && ` Order by ${day(t.order_by)} at the latest.`}</p>
      <div className={s.boxes}>
        <label>Wait to load <NumberBox small label={`Wait to load, days, for ${EVERY[way]}`} value={ask.waits[way] ?? t.lead_days} changed={waits} onChange={setWait} unit="days" min={0} max={180} step={1} width={28} tip={wait?.how} /></label>
        <label>Travel <NumberBox small label="Travel time, days" value={entry ?? t.travel_days} changed={isMine} onChange={onTravel} unit="days" placeholder="n/a" min={0} max={365} step={1} width={28} /></label>
        {!!t.unload_days && <span data-tip={catalogue.unload_note}>Unload {num(t.unload_days, "", 0)} days</span>}
      </div>
      {(waits || isMine) && <p className={s.small}>{waits && <>The wait counts for {EVERY[way]}. <TextButton onClick={() => setWait(null)}>Back to {num(t.usual_lead_days ?? wait?.mid, "", 1)} days</TextButton> </>}{isMine && <TextButton onClick={() => onTravel(null)}>{typeof t.usual_travel_days === "number" ? `Travel back to ${num(t.usual_travel_days, "", 1)} days` : "Remove your travel time"}</TextButton>}</p>}
    </Part>
  );
}

/** What the corridor carries now, against its busiest month in five years. The light end is what this volume would add. */
function Room({ option: { volume: v }, rate, isMine, entry, onSet }: { option: Option; rate: number; isMine: boolean; entry?: number; onSet: (kb: number | null) => void }) {
  const high = v.highest.value, now = v.now.value ?? 0, top = Math.max(high ?? 0, now + rate) * 1.02, at = (x: number) => `${((x / top) * 100).toFixed(1)}%`;
  return (
    <Part title="Room on the route" value={v.spare.value === null ? "not known" : `${num(v.spare.value, "kb")} kb`}>
      {high !== null && (
        <div className={s.carried}>
          <span><i className={s.now} style={{ width: at(now) }} /><i className={s.more} style={{ left: at(now), width: `max(2px, ${at(rate)})` }} /><i className={s.need} style={{ left: at(high) }} /></span>
          <small><Num of={v.now} missing="EIA reported nothing for this month." /> kb/d {v.now.period && `in ${month(v.now.period)}`}, plus {num(rate, "kb/d")} for you. Busiest month: <Num of={v.highest} /> kb/d{v.highest.period && ` in ${month(v.highest.period)}`}.</small>
        </div>
      )}
      <p>{v.text}</p>
      <div className={s.boxes}>
        <label>Volume you can get <NumberBox small label="Volume you can get on this route, thousand barrels" value={entry ?? (v.spare.value === null ? null : Math.round(v.spare.value))} changed={isMine} onChange={onSet} unit="kb" placeholder="n/r" min={0} max={1e6} step={50} digits={0} width={44} /></label>
        {isMine && <TextButton onClick={() => onSet(null)}>{typeof v.usual === "number" ? `Back to ${num(v.usual, "kb")} kb` : "Remove"}</TextButton>}
      </div>
    </Part>
  );
}
