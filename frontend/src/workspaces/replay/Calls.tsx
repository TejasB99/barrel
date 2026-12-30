import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { post, type ApiError, type Schema } from "@/api/client";
import { useApi, useRun } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { addDays } from "@/app/periods";
import { useApp } from "@/app/store";
import { Button, day, Empty, ErrorNote, inSentence, num, Segmented, Select, shortDay, Skeleton, TextButton, withUnit } from "@/ui";
import { parseNumber } from "@/ui/fields";
import { readingOf } from "./facts";
import type { Frames } from "./time";
import s from "./calls.module.css";

type Decision = Schema<"Decision">;
type Log = Schema<"DecisionLog">;
type Direction = Decision["direction"];

const WAYS: { value: Direction; label: string }[] = [{ value: "up", label: "Up" }, { value: "flat", label: "Little change" }, { value: "down", label: "Down" }];
const SURE = ["50", "60", "70", "80", "90"];
const ahead = (n: number) => (n === 1 ? "one week" : `${n} weeks`);

/** Say what you expect, move on, and then see what happened. The log is the reader's own and stays on this computer. */
export function Calls({ frames, i, isBlind, onGo }: { frames: Frames; i: number; isBlind: boolean; onGo: (frame: number) => void }) {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), client = useQueryClient();
  const query = useApi("/api/replay/decisions", { product, region }, { timeless: true }), { data } = query;
  if (query.error) return <ErrorNote error={query.error} onRetry={() => void query.refetch()} />;
  if (!data) return <Skeleton rows={7} />;
  const again = () => client.invalidateQueries({ queryKey: ["/api/replay/decisions"] });
  return (
    <div className={s.calls}>
      {!isBlind ? <p className={s.why}>You see the outcome already. Change to Blind above to record what you expect.</p>
        : query.isPlaceholderData ? <Skeleton rows={5} /> : <Form key={`${product} ${region}`} log={data} frames={frames} i={i} onDone={again} />}
      {data.decisions.length > 0 ? (
        <>
          <h3>Your calls</h3>
          <p className={s.why}>{data.score.text}{data.score.left_out > 0 && ` ${data.score.left_out} left out, because you had already seen a later figure.`}</p>
          <ul className={s.log}>{data.decisions.map((d) => <Call key={d.id} call={d} frames={frames} i={i} onGo={onGo} onDone={again} />)}</ul>
        </>
      ) : isBlind && <p className={s.why}>{data.note}</p>}
    </div>
  );
}

function Form({ log, frames, i, onDone }: { log: Log; frames: Frames; i: number; onDone: () => Promise<void> }) {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), run = useRun("/api/replay/decisions");
  const [measure, setMeasure] = useState(log.choices[0]?.id ?? ""), [weeks, setWeeks] = useState("4"), [way, setWay] = useState<Direction | null>(null), [size, setSize] = useState(""), [sure, setSure] = useState<string | null>(null), [note, setNote] = useState("");
  const choice = log.choices.find((c) => c.id === measure) ?? log.choices[0];
  if (!choice) return <Empty title="Nothing to forecast here">EIA publishes no weekly figure for this market.</Empty>;
  const typed = size.trim() ? parseNumber(size) : null, isBad = size.trim() !== "" && (typed === null || typed < 0), change = typed === null || way === "flat" ? undefined : way === "down" ? -typed : typed;
  const week = frames.dates[i]!, target = addDays(week, 7 * Number(weeks)), now = readingOf(frames, region, choice.id, i);
  const record = () => {
    if (!way || isBad) return;
    run.mutate({ product, region, measure: choice.id, week, weeks_ahead: Number(weeks), direction: way, change, confidence: sure ? Number(sure) : undefined, note: note.trim() || undefined }, { onSuccess: () => { setWay(null); setSize(""); setNote(""); setSure(null); void onDone(); } });
  };
  return (
    <form className={s.form} onSubmit={(e) => { e.preventDefault(); record(); }}>
      <div><label>Figure</label><Select small label="Figure" value={choice.id} options={log.choices.map((c) => ({ value: c.id, label: c.label, hint: c.unit }))} onChange={setMeasure} width={250} />{now !== null && <span>now <b>{num(now, choice.unit)}</b> {choice.unit}</span>}</div>
      <div><label>In</label><Segmented small label="Weeks ahead" value={weeks} onChange={setWeeks} options={log.horizons.map((h) => ({ value: `${h}`, label: `${h}` }))} /><span>{weeks === "1" ? "week" : "weeks"}, by {day(target)}</span></div>
      <div><label>Direction</label><Segmented<Direction | ""> small label="Direction" value={way ?? ""} onChange={(v) => setWay(v || null)} options={WAYS} />
        {way !== "flat" && <><span>by</span><input className={s.size} data-bad={isBad} inputMode="decimal" aria-label={`Size of the change in ${choice.unit}, if you want to give one`} aria-invalid={isBad} placeholder="size" value={size} onChange={(e) => setSize(e.target.value)} /><span>{choice.unit}</span></>}
      </div>
      <div><label>How sure</label><Segmented small label="How sure you are, in percent" value={sure ?? ""} onChange={setSure} options={SURE.map((v) => ({ value: v, label: `${v}%` }))} /></div>
      <div><label htmlFor="replay-note">Reason</label><input id="replay-note" className={s.note} maxLength={2000} value={note} placeholder="What makes you think so" onChange={(e) => setNote(e.target.value)} />
        <Button type="submit" small disabled={!way || isBad || run.isPending}>{run.isPending ? "Recording" : "Record"}</Button></div>
      {isBad ? <p role="alert">Write the size as a number above zero.</p> : run.error ? <p role="alert">{run.error.message}</p> : null}
    </form>
  );
}

const signed = (d: Pick<Decision, "direction" | "change" | "unit">) => (d.direction === "flat" ? "little change" : `${d.direction}${d.change !== null ? ` ${withUnit(Math.abs(d.change), d.unit)}` : ""}`);

/** One call. Its outcome is a later figure, so it stays closed until the reader asks for it. */
function Call({ call: d, frames, i, onGo, onDone }: { call: Decision; frames: Frames; i: number; onGo: (frame: number) => void; onDone: () => Promise<void> }) {
  const vocab = useVocab(), asOf = useApp((a) => a.asOf), [asked, setAsked] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState<ApiError | null>(null);
  const isPublic = !!d.outcome && (asOf === null || d.outcome.public_on <= asOf), shown = d.outcome && (isPublic || asked) ? d.outcome : null, frame = frames.dates.indexOf(d.week);
  const reveal = async () => {
    setAsked(true);
    if (d.outcome) return;
    setBusy(true);
    setError(null);
    try { await post("/api/replay/decisions/{decision_id}/reveal", undefined as never, undefined, undefined, { decision_id: d.id }); await onDone(); } catch (e) { setError(e as ApiError); } finally { setBusy(false); }
  };
  return (
    <li>
      <p><b>{d.label}{d.measure.startsWith("price:") ? "" : `, ${vocab.region(d.region)?.short ?? d.region} ${inSentence(vocab.product(d.product)?.short ?? d.product)}`}</b> {signed(d)} in {ahead(d.weeks_ahead)}{d.confidence !== null && `, ${d.confidence}% sure`}</p>
      <p className={s.from}>
        From {num(d.value, d.unit)} {d.unit} in the week to {frame >= 0 && frame !== i ? <TextButton onClick={() => onGo(frame)}>{day(d.week)}</TextButton> : day(d.week)}{d.note && `. ${d.note}`}
      </p>
      {shown ? (
        <p className={s.outcome} data-right={shown.right}><b>{shown.right ? "Right" : "Wrong"}.</b> {shown.text} <span>Public on {day(shown.public_on)}.{shown.events.length > 0 && ` In the same weeks: ${shown.events.map((e) => e.title).join(", ")}.`}</span></p>
      ) : <p><Button small disabled={busy} onClick={() => void reveal()}>{busy ? "Looking" : `Show what happened by ${shortDay(d.target_week)}`}</Button></p>}
      {error && <p role="alert">{error.message}</p>}
    </li>
  );
}
