import { useMemo, type ReactNode } from "react";
import { useApp } from "@/app/store";
import { Button, day, Empty, ErrorNote, num, Panel, Skeleton, SplitPane } from "@/ui";
import { sides, usePriceDay, useRowNames, type Answer, type useBoards } from "./data";
import { OWN, UNITS, type UnitKey } from "./deal";
import { BreakEven, Grid, Margin, Moves, PastDays } from "./Results";
import { useWorked, type Question } from "./useWorked";
import { Worksheet } from "./Worksheet";
import s from "./results.module.css";

interface ArbitrageProps extends Question {
  /** The board as it was asked for: the prices to choose from. */
  list: ReturnType<typeof useBoards>["board"];
  setFrom: (id: string) => void; setTo: (id: string) => void;
}

const Aside = ({ children }: { children: ReactNode }) => <p className={s.aside}>{children}</p>;
/** "The costs you have entered need a sale price of at least 332.51 c/gal on 1 Jan 2027." */
const toCover = (a: Answer, unit: UnitKey) => <>The purchase price and the costs you have entered need a sale price of at least <b>{num(a.break_even.destination[unit], UNITS[unit])} {UNITS[unit]}</b> on {day(a.sale_date)}.</>;

/** Buy here, move it, sell there: what is left, and how much of it can go wrong. */
export function Arbitrage({ list, setFrom, setTo, ...question }: ArbitrageProps) {
  const { board, waiting, sheet, unit, from, to } = question, { need, query, answer, partly, trouble, retry, stale, pipes } = useWorked(question);
  const at = usePriceDay(), set = useApp((a) => a.set), rows = useRowNames(board, undefined), failed = !!list.error;
  // Until the board is here, a side that was chosen has no name.
  const options = useMemo(() => [...(board ? [] : [...new Set([from, to])].filter((id) => id !== OWN).map((value) => ({ value, label: failed ? "Not loaded" : "Loading", disabled: true }))), ...sides(board)], [board, from, to, failed]);
  // On a past date the question waits for the board, so an error there is the answer.
  const lost = waiting ? list.error : null, error = query.error ?? lost, refused = error?.status === 404 || error?.status === 422;
  const typed = [from, to].includes(OWN) || !!sheet.deal.origin || !!sheet.deal.destination;
  /** A pipeline joins two places, so it goes when either place changes. */
  const turn = (old: string, choose: (id: string) => void) => (id: string) => { const a = rows.get(old)?.place, b = rows.get(id)?.place; if (sheet.deal.pipe && a && b && a !== b) sheet.change({ pipe: undefined }); choose(id); };
  const name = (id: string) => (id === OWN ? "your price" : (rows.get(id)?.short ?? id)), route = `${name(from)} to ${name(to)}`;
  const pick = (d: string) => set({ at: at === null && answer && d >= answer.loading_date ? null : d }), empty = !Object.keys(sheet.deal).length;

  return (
    <SplitPane id="prices-arbitrage" initial={0.61} min={[540, 340]}>
      <div className={s.left}>
        <Panel title="Worksheet" classes="SCENARIO" hug tools={!empty && <Button small quiet icon="reset" onClick={sheet.clear}>Clear</Button>} source="EIA spot prices and your costs"
          date={answer && `Loaded ${day(answer.loading_date)}, sold ${day(answer.sale_date)}`} file={`Arbitrage ${route}`} footer="Type in the unit you were quoted. What you leave out counts as zero.">
          <Worksheet sheet={sheet} answer={answer} partly={partly} stale={stale} pipes={pipes} unit={unit} route={{ from, to, setFrom: turn(from, setFrom), setTo: turn(to, setTo), options, settled: !!list.data && !list.isPlaceholderData, row: (id) => rows.get(id) }} />
          {list.error && !error && <ErrorNote inline title="The list of prices could not be loaded" error={list.error} onRetry={() => void list.refetch()} />}
        </Panel>
        {answer?.history ? <PastDays history={answer.history} loaded={answer.loading_date} stale={stale} route={route} onPick={pick} />
          : <Panel title="This move on past days" stale={stale}>{answer || error || need ? <p className={s.nothing}>{typed ? "There is no price history for a price that you typed, so past days cannot be compared." : answer ? "These two prices have less than a year of days in common, too few to compare with the past." : "Past days appear here as soon as there is a margin."}</p> : <Skeleton rows={5} />}</Panel>}
      </div>
      {need ? <Panel title="Margin" unit={UNITS[unit]}><Empty title={`Enter the ${need} price`}>
          {need === "destination" && sheet.deal.forward ? "BARREL has no forward prices: EIA stopped publishing futures in April 2024. Use the price at which you can sell, or hedge, on the day the barrel arrives." : `BARREL has no public price for this ${need}. The margin appears when you type one.`}
          {trouble ? <ErrorNote inline title="The costs cannot be worked out" error={trouble} onRetry={retry} /> : partly && <Aside>{toCover(partly, unit)}</Aside>}
        </Empty></Panel>
        : error ? <Panel title="Margin" unit={UNITS[unit]}>{refused ? <Empty title="The margin cannot be worked out" action={error.status === 404 && at && <Button small onClick={() => set({ at: null })}>Show the latest prices</Button>}>{error.message}</Empty> : <ErrorNote error={error} onRetry={() => void (lost ? list : query).refetch()} />}</Panel>
        : !answer ? <Panel title="Margin" unit={UNITS[unit]}><Skeleton rows={14} /></Panel>
        : (
          <div className={s.right}>
            <Margin answer={answer} unit={unit} stale={stale} />
            <BreakEven answer={answer} unit={unit} stale={stale} route={route} />
            <Grid answer={answer} stale={stale} route={route} />
            <Moves answer={answer} unit={unit} stale={stale} route={route} />
          </div>
        )}
    </SplitPane>
  );
}
