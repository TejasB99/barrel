import { useMemo } from "react";
import { useApi, useLabel } from "@/api/hooks";
import { useParam } from "@/app/params";
import { monthEnd, stepPeriod } from "@/app/periods";
import { leastHeight, seasonSlot, slotPeriod, Waterfall, type WaterfallStep } from "@/charts";
import { atStart, Button, Delta, Empty, ErrorNote, inSentence, Num, num, Panel, period, Select, Skeleton, useSize, type Option } from "@/ui";
import { cx } from "@/ui/cx";
import type { Line, Question } from "./data";
import { oneSided, outliers } from "./facts";
import { changeAhead, figureAhead, outliersAhead, type Change, type NextMonth, type Versus } from "./forward";
import s from "./balance.module.css";

/** Steps that print as zero are left out of the picture. */
const SMALLEST = 0.05;
/** Below this height the arithmetic comes first. If the panel is also narrow, the words get shorter: the context names one line on each side of the range, and the table above tints all of them. */
const LOW = 300, WIDE = 760;

interface Props {
  /** The balance on screen. */
  asked: Question;
  /** The one that is on its way. */
  next: Question;
  name: string;
  /** Which side of a comparison this is about, in few words. */
  place?: string;
  /** The month after the last report that the top bar names, in forecast mode. */
  ahead: NextMonth | null;
  stale: boolean;
  lines: Line[];
  periods: string[];
  /** This is the first period that EIA reports, so nothing comes before it. */
  alone: boolean;
  selected: string | null;
  onPick: (line: string) => void;
}

/**
 * "Why did the balance change?" in two parts that never mix. The arithmetic shows which lines moved the stock
 * change and by how much. The context below it lists what was unusual, and says that this proves no cause.
 */
export function ChangePanel({ asked, next, name, place, ahead, stale, lines: known, periods, alone, selected, onPick }: Props) {
  const [versus, setVersus] = useParam<Versus>("versus", "previous"), word = asked.freq === "M" ? "month" : "week", here = { name, place, freq: asked.freq, versus, lines: known };
  // The lines belong to the balance on screen, and they stay with the answer about it.
  const query = useApi("/api/balance/attribution", { ...asked, versus }, { enabled: !alone && !ahead }), held = useLabel(query, here), shown = ahead ? here : held, { lines } = shown, error = ahead ? null : query.error;
  useApi("/api/balance/attribution", { ...next, versus }, { enabled: !alone && !ahead });         // ready when the balance arrives
  // A month ahead is worked out here from the balance that the table shows, so it never waits for an answer.
  const data = useMemo((): Change | undefined => (ahead ? changeAhead(ahead, known, periods, versus) : query.data), [ahead, known, periods, versus, query.data]);
  const against = !data ? "" : shown.versus === "average" ? "five-year average" : period(data.reference, shown.freq), now = data ? period(data.at, shown.freq) : "";
  const steps = useMemo((): WaterfallStep[] => (!data ? [] : [
    { id: "reference", label: `Stock change, ${against}`, value: data.stock_change_reference, type: "total" },
    ...data.contributions.map((c): WaterfallStep => ({ id: c.id, label: c.label, value: c.contribution_kbd, type: "step", details: [{ name: now, value: c.now, unit: "kb/d" }, { name: atStart(against), value: c.reference, unit: "kb/d" }, { name: "Effect on stocks", text: num(c.contribution_kbd, "kb/d"), unit: "kb/d" }] })),
    { id: "unexplained", label: "Rounding and residual", value: data.unexplained_kbd, type: "residual" },
    { id: "now", label: `Stock change, ${now}`, value: data.stock_change_now, type: "total" },
  ]), [data, against, now]);
  const change = lines.find((l) => l.id === "stock_change"), unusual = useMemo(() => (ahead ? outliersAhead(ahead, lines, periods) : outliers(lines)), [ahead, lines, periods]);
  const own = ahead && figureAhead(ahead, "stock_change"), usualChange = ahead ? own?.normal : change?.summary.avg;
  const [measure, room] = useSize<HTMLDivElement>(), isLow = room.height < LOW, isShort = isLow && room.width < WIDE, most = isShort ? 1 : 2;
  // The largest step comes first. It is only "a difference" if both periods were reported.
  const first = data?.contributions[0], top = first && !first.incomplete && Math.abs(first.contribution_kbd ?? 0) >= SMALLEST ? first : undefined, base = shown.versus === "average" ? "the five-year average" : against;

  const ago = data && (shown.freq === "M" ? monthEnd(Number(data.at.slice(0, 4)) - 1, Number(data.at.slice(5, 7)) - 1) : slotPeriod(Number(data.at.slice(0, 4)) - 1, seasonSlot(data.at, "W"), "W"));
  const choices: Option<Versus>[] = data ? [{ value: "previous", label: period(stepPeriod(data.at, shown.freq, -1), shown.freq), hint: ahead ? "month before" : `last ${word}` }, { value: "year_ago", label: period(ago!, shown.freq), hint: ahead ? "year before" : "last year" }, { value: "average", label: "the five-year average" }] : [];

  const context = [
    typeof usualChange === "number" ? `Stocks usually ${usualChange < 0 ? "fall" : "rise"} by ${num(Math.abs(usualChange), "kb/d")} kb/d at this time of year${isShort ? "" : ", on the five-year average"}.` : "",
    ...(["below", "above"] as const).map((way, i) => {
      const all = unusual.filter((o) => o.side === way), list = all.slice(0, most), range = i && all.length < unusual.length ? "it" : "the five-year range";        // named once
      return list.length ? `${atStart(list.length < all.length ? `furthest ${way}` : way)} ${range}: ${list.map((o) => `${inSentence(o.line.label)}, ${num(o.value, o.line.unit)} against ${num(o.min, o.line.unit)} to ${num(o.max, o.line.unit)}`).join("; ")}.` : "";
    }),
    unusual.length ? "" : "Every line is inside its five-year range for the time of year.",
  ].filter(Boolean);
  const moved = data && <b><Num value={data.stock_change_now === null ? null : Math.abs(data.stock_change_now)} unit="kb/d" showUnit lineage={ahead ? own?.ref : (change?.ref(data.at) as string | undefined)} /></b>, swing = data && <b><Delta value={data.difference_kbd} unit="kb/d" showUnit /></b>;
  // A full stop behind a control at the end of a line would hang in the air.
  const partial = data ? oneSided(data.contributions, now, base) : [], stop = isShort && !partial.length ? "" : ".";
  const choice = <Select small label="Period to measure the change from" value={versus} onChange={setVersus} options={choices} />;

  return (
    <Panel title="Why did the balance change?" unit="kb/d" classes={!ahead ? "DERIVED" : ahead.isForecast ? "FORECAST" : "ESTIMATED"} note={shown.place ?? now} stale={stale || (!ahead && query.isPlaceholderData)} source={ahead ? "BARREL's forward balance" : "EIA"} footer={data?.caution} date={now}>
      {alone ? <Empty title="There is nothing to compare with">This is the first {word} in the data.</Empty>
        : error?.status === 422 && versus !== "previous" ? <Empty title="There is nothing to compare with" action={<Button small onClick={() => setVersus(null)}>Compare with the {word} before</Button>}>{error.message}</Empty>
        : error ? <ErrorNote error={error} onRetry={() => void query.refetch()} /> : !data ? <Skeleton rows={6} /> : (
        <div ref={measure} className={cx(s.why, "fades")}>
          <div className={s.lead}>
            {opening(data.stock_change_now, ahead, isShort)} {moved}{isShort ? <>, a swing of {swing} against {choice}</> : <> in {shown.freq === "W" && "the week ending "}{now}. Against {choice} that is a swing of {swing}{top && <>, and {inSentence(top.label.replace(/ \(.*\)$/, ""))} {ahead ? "makes" : "made"} the largest difference</>}</>}{stop}
            {partial.map((words) => ` ${words}`)}
          </div>
          <div className={s.chart} style={{ minHeight: leastHeight(steps, SMALLEST) }}><Waterfall label={`What ${ahead ? "moves" : "moved"} the ${shown.name} stock change against ${against}`} unit="kb/d" smallest={SMALLEST} steps={steps} selected={selected} onPick={(id) => lines.some((l) => l.id === id) && onPick(id)} /></div>
          <section className={s.context} data-low={isLow} aria-label="Context, not cause">
            {!isLow && <h3>Context, not cause</h3>}
            <ul>{context.map((words, i) => <li key={words}><span>{isLow && !i && <b>Context, not cause. </b>}{words}</span></li>)}</ul>
          </section>
        </div>
      )}
    </Panel>
  );
}

/** The start of the sentence, up to the figure: "Stocks rose by", "BARREL expects stocks to rise by" or, where there is little room, "Forecast: stocks rise by". */
function opening(change: number | null, ahead: NextMonth | null, isShort: boolean): string {
  const way = change === null ? 0 : Math.abs(change) < 0.05 ? 1 : change < 0 ? 2 : 3, past = ["changed by", "were flat at", "fell by", "rose by"][way]!, next = ["change by", "stay flat at", "fall by", "rise by"][way]!;
  if (!ahead) return `Stocks ${past}`;
  if (isShort) return ahead.isForecast ? `Forecast: stocks ${next}` : `Estimate: stocks ${past}`;
  return ahead.isForecast ? `BARREL expects stocks to ${next}` : `BARREL estimates that stocks ${past}`;
}
