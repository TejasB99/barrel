import { useMemo, useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/api/client";
import { addDays, daysBetween } from "@/app/periods";
import { Button, cx, day as dayName, ErrorNote, num, NumberBox, Panel, Select, shortDay, Skeleton, TextButton, usePanelData, type Option, type PanelData } from "@/ui";
import { afterName, beyond, elsewhereInChain, together } from "./answer";
import { Fact, Layer, Line } from "./AreaPanel";
import { BOUNDS, changeType, usualBlend, type Blend, type Kind } from "./blend";
import type { Area, Delivery as Answer } from "./data";
import { DocumentLink, Documents, named } from "./Documents";
import { LEVELS, levelName, psi, VERDICT, type Level, type Verdict } from "./limits";
import { AreaPicker, DayButton } from "./pickers";
import s from "./specs.module.css";

interface DeliveryProps {
  blend: Blend;
  kinds: readonly (Kind & { name: string; about: string })[];
  octanes: readonly { id: string; name: string }[];
  onChange: (blend: Blend) => void;
  query: UseQueryResult<Answer, ApiError>;
  /** The types and grades to choose from. Without them there is no blend, and so no question. */
  choices: { error: ApiError | null; refetch: () => unknown };
  /** Where and when. The rest of the screen follows the same choice. */
  areas: readonly Area[];
  area: Area | undefined;
  regionName: (id: string) => string;
  onArea: (area: Area) => void;
  day: string;
  range: { first: string; last: string };
  onDay: (day: string) => void;
  level: Level;
  /** The map shows where this blend may go. */
  isOnMap: boolean;
  onMap: (on: boolean) => void;
}

/** May this blend go to this area on this day? Yes, no or not known, with the rule that decides it and its document. */
export function Delivery({ blend, kinds, octanes, onChange, query, choices, areas, area, regionName, onArea, day, range, onDay, level, isOnMap, onMap }: DeliveryProps) {
  const failed = choices.error ? choices : query.error ? query : null;
  const a = query.data, set = (patch: Partial<Blend>) => onChange({ ...blend, ...patch }), usual = usualBlend(kinds, blend.type), kind = kinds.find((k) => k.id === blend.type), isChanged = blend.type !== "CBOB" || JSON.stringify(blend) !== JSON.stringify(usual);
  const types = useMemo(() => kinds.map((k): Option => ({ value: k.id, label: k.name })), [kinds]), grades = useMemo(() => octanes.map((o): Option => ({ value: o.id, label: o.name })), [octanes]);
  // The address can name one county, because a county can lie in two areas. Then the answer is about that county.
  const county = a && a.area.id === area?.id && a.area.label !== area.label ? `${a.area.label}, ` : "";
  return (
    <Panel title="Can this blend be delivered?" classes={a ? (a.pressure ? ["DERIVED", "ESTIMATED"] : "DERIVED") : []} note={`${county}for ${levelName(a?.level ?? level)}`} stale={query.isPlaceholderData} tools={isChanged ? <Button quiet small icon="reset" onClick={() => onChange(usualBlend(kinds))}>Start again</Button> : undefined}>
      <div className={s.form} role="group" aria-label="The blend, the area and the day">
        <span className={s.group}>
          <span data-tip={kind?.about}><Select label="Type" value={blend.type} options={types} onChange={(t) => onChange(changeType(blend, t, kinds))} width={148} /></span>
          <Select label="Grade" value={blend.octane} options={grades} onChange={(o) => set({ octane: o as Blend["octane"] })} width={92} />
          <label>Ethanol <NumberBox label="Ethanol, percent of the finished gasoline" value={blend.ethanol} onChange={(v) => set({ ethanol: v ?? usual.ethanol })} changed={blend.ethanol !== usual.ethanol} unit="%" min={BOUNDS.ethanol[0]} max={BOUNDS.ethanol[1]} step={1} width={28} tip="Share of the finished gasoline" /></label>
        </span>
        <span className={s.group}>
          <span className={s.pair}>
            <label>RVP <NumberBox label="Vapor pressure, psi" value={blend.rvp} onChange={(rvp) => set({ rvp })} changed={blend.rvp !== usual.rvp} unit="psi" placeholder="unknown" min={BOUNDS.rvp[0]} max={BOUNDS.rvp[1]} step={0.1} digits={blend.rvp !== null && psi(blend.rvp).split(".")[1]!.length > 1 ? 2 : 1} width={50} tip="Reid vapor pressure. Leave it empty if you do not know it." /></label>
            <Select label="How the pressure is measured" value={blend.after ? "after" : "before"} options={[{ value: "before", label: "before ethanol" }, { value: "after", label: "after ethanol" }]} onChange={(v) => set({ after: v === "after" })} width={112} />
          </span>
          <label>Sulfur <NumberBox label="Sulfur, ppm" value={blend.sulfur} onChange={(sulfur) => set({ sulfur })} changed={blend.sulfur !== null} unit="ppm" placeholder="unknown" min={BOUNDS.sulfur[0]} max={BOUNDS.sulfur[1]} step={1} width={50} tip="Leave it empty if you do not know it." /></label>
        </span>
        <span className={s.group}>
          <span className={s.pair}><em>To</em><AreaPicker label="Area of delivery" areas={areas} regionName={regionName} value={area?.id} width={206} onPick={onArea} /></span>
          <span className={s.pair}><em>on</em><DayButton label="Choose the day of delivery" day={day} range={range} onPick={onDay} /></span>
        </span>
      </div>
      <div className={cx(s.scrolls, "fades")}>
        {failed?.error ? <ErrorNote error={failed.error} onRetry={() => void failed.refetch()} /> : !a ? <Skeleton rows={7} /> : <Result answer={a} blend={blend} isOnMap={isOnMap} onMap={onMap} />}
      </div>
    </Panel>
  );
}

/** Yes, no and not known have a shape each, as the status of a refinery does. */
export const Mark = ({ of }: { of: Verdict }) => <i className={s.mark} data-answer={of} role="img" aria-label={VERDICT[of].name} />;

/** In the order of the next question: may it go, by which rule, what would help, what each layer says, and until when. */
function Result({ answer: a, blend, isOnMap, onMap }: { answer: Answer; blend: Blend; isOnMap: boolean; onMap: (on: boolean) => void }) {
  usePanelData(useMemo((): PanelData => ({
    name: a.headline, columns: [{ label: "Check" }, { label: "Layer" }, { label: "Answer", data_class: "DERIVED" }, { label: "Text" }, { label: "Rule" }, { label: "Document" }],
    rows: () => [...a.checks.map((c) => [c.id, c.layer, VERDICT[c.answer].name, c.text, c.rule, named(c.source_ids, a.sources)[0]?.title ?? ""]), ...a.chain.map((c) => [c.name, "chain", VERDICT[c.answer].name, c.text, "", ""]), ...a.pipelines.map((p) => [p.name, "commercial", VERDICT[p.answer].name, p.text, "", named(p.source_ids, a.sources)[0]?.title ?? ""])],
  }), [a]), "table");
  const cautions = a.cautions.filter((c) => !a.reason.includes(c));
  return (
    <>
      <div className={s.answer}>
        <span className={cx(s.figure, a.answer === "unknown" && s.words)}><Mark of={a.answer} />{VERDICT[a.answer].name}</span>
        <p>{a.reason}</p>
      </div>
      {a.pressure && a.limit && <Pressures answer={a} blend={blend} />}
      <dl className={s.facts}>
        <Fact name="Rule"><Basis answer={a} /></Fact>
        {a.fixes.map((f, i) => <Fact key={f} name={i ? "" : "To fit"}>{f}</Fact>)}
      </dl>
      <table className={s.layers} aria-label="The answer, layer by layer">
        <tbody>
          {a.layers.map((l) => (
            <tr key={l.id}>
              <th scope="row"><Mark of={l.answer} />{l.name}</th>
              <td>{l.id === "chain" ? <Chain steps={a.chain} answer={a.answer} /> : beyond(l.text, a.reason) || "This decides the answer."}{l.id === "commercial" && a.pipelines.length > 0 && <Operators list={a.pipelines} />}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Ahead answer={a} />
      <Layer title="Elsewhere"><p>{a.elsewhere.text} <TextButton aria-pressed={isOnMap} onClick={() => onMap(!isOnMap)}>{isOnMap ? "Show the limits on the map" : "Show where on the map"}</TextButton></p></Layer>
      {cautions.length > 0 && <Layer title="Check before you ship"><ul className={s.points}>{cautions.map((c) => <li key={c}>{c}</li>)}</ul></Layer>}
      <Line name="All documents behind this answer" status={num(a.sources.length, "", 0)}><Documents sources={a.sources} /></Line>
    </>
  );
}

/** The rule that decides, and the document in which it stands. All documents of the rule open in its place, with the words that count. */
function Basis({ answer: { rule, sources } }: { answer: Answer }) {
  const [isOpen, setOpen] = useState(false), list = named(rule.source_ids, sources), others = list.length - 1;
  return (
    <>
      {rule.rule}{isOpen && <TextButton className={s.fewer} aria-expanded onClick={() => setOpen(false)}>Show one document</TextButton>}
      {isOpen ? <Documents sources={list} /> : list[0] && <span className={s.basis}><DocumentLink of={list[0]} quotes />{others > 0 && <TextButton aria-expanded={false} onClick={() => setOpen(true)}>{others} more</TextButton>}</span>}
    </>
  );
}

/** Refineries, terminals and stations have dates of their own, so the answer can differ along the chain. Then the text says why. */
const Chain = ({ steps, answer }: { steps: Answer["chain"]; answer: Verdict }) => (
  <>
    <span className={s.along}>{LEVELS.map((l) => steps.filter((x) => x.level === l.value).map((x) => <span key={l.value} data-tip={x.text}><Mark of={x.answer} />{l.label}</span>))}</span>
    {together(elsewhereInChain(steps, answer).map((x) => ({ ...x, name: LEVELS.find((l) => l.value === x.level)!.label }))).map((x) => <span key={x.text} className={s.differs}><b>{x.names.join(" and ")}</b> {x.text}</span>)}
  </>
);

const Operators = ({ list }: { list: Answer["pipelines"] }) => <ul className={s.operators}>{together(list).map((p) => <li key={p.names[0]}><Mark of={p.answer} /><b>{p.names.join(", ")}</b>{afterName(p.text, p.names.join(", "))}</li>)}</ul>;

/** A pressure, or the range in which it lies. Without a lower end it is a ceiling. */
const rangeText = (low: number | null, high: number) => (low === null ? `at most ${psi(high)}` : high - low > 0.05 ? `${psi(low)} to ${psi(high)}` : psi(high));

/** The pressure of the blend against its limit, on one scale. What the reader did not give is an estimate, so it is a range. */
function Pressures({ answer: { pressure, limit }, blend }: { answer: Answer; blend: Blend }) {
  const top = limit?.psi ?? limit?.safe ?? null, { before, after } = pressure!, isBlended = blend.ethanol > 0 && before.high !== null;
  if (top === null || after.high === null) return null;
  const ends = [top, after.low ?? after.high, after.high, ...(isBlended ? [before.high!] : [])], from = Math.floor(Math.min(...ends) - 0.8), to = Math.ceil(Math.max(...ends) + 0.8);
  const at = (x: number) => ((x - from) / (to - from)) * 100, words = rangeText(after.low, after.high), left = at(after.low ?? from);
  return (
    <div className={s.pressures} role="img" aria-label={`${words} psi in the finished gasoline, against a limit of ${psi(top)} psi`}>
      <span className={s.scale}>
        <i className={s.room} style={{ width: `${at(top)}%` }} />
        <i className={s.top} style={{ left: `${at(top)}%` }} />
        {isBlended && <i className={s.base} style={{ left: `${at(before.high!)}%` }} />}
        <i className={s.value} style={{ left: `${left}%`, width: `max(3px, ${at(after.high) - left}%)` }} />
      </span>
      <span className={s.said}>
        {isBlended && <span><i className={s.base} />Before ethanol <b>{rangeText(before.low, before.high!)}</b></span>}
        <span><i className={s.value} />{blend.ethanol > 0 ? `With ${num(blend.ethanol, "%", Number.isInteger(blend.ethanol) ? 0 : 1)}% ethanol` : "This blend"} <b>{words}</b></span>
        <span><i className={s.top} />{limit!.psi === null ? "Legal in any case up to" : "Limit"} <b>{psi(top)}</b> psi</span>
      </span>
    </div>
  );
}

/** The same question on every day of the year ahead. */
function Ahead({ answer: a }: { answer: Answer }) {
  const first = a.windows[0]?.start, last = a.windows.at(-1)?.end;
  if (!first || !last) return null;
  const days = daysBetween(first, last) + 1, at = (d: string) => (daysBetween(first, d) / days) * 100;
  return (
    <Layer title="The year ahead">
      <div className={s.ahead}>
        {a.windows.map((w) => (
          <span key={w.start} data-answer={w.answer} style={{ left: `${at(w.start)}%`, width: `calc(${at(addDays(w.end, 1)) - at(w.start)}% - 1px)` }} data-tip={`${dayName(w.start)} to ${dayName(w.end)}: ${VERDICT[w.answer].name.toLowerCase()}.\n${w.text}`}>
            {at(addDays(w.end, 1)) - at(w.start) > 14 && <><Mark of={w.answer} />{VERDICT[w.answer].name}</>}
          </span>
        ))}
        {a.windows.slice(1).map((w) => <time key={w.start} style={{ left: `${at(w.start)}%` }}>{shortDay(w.start)}</time>)}
        <time style={{ left: 0 }}>{shortDay(first)}</time>
      </div>
      <p>{a.holds?.text ?? "The answer is the same on every day of the year ahead."}</p>
    </Layer>
  );
}
