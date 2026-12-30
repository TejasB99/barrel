import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { useParam } from "@/app/params";
import { LineChart, SeasonalChart, type LineSeries } from "@/charts";
import { Button, cx, day, Delta, Empty, ErrorNote, Legend, month, Num, num, Panel, PanelGrid, See, Segmented, Skeleton, SplitPane, type Choice, type LegendItem } from "@/ui";
import { Averages, AVERAGES, type AverageTable } from "./Averages";
import { Prices } from "./Board";
import { partsOf, unitQuery, usePriceDay, type UnitChoice, type useBoards } from "./data";
import { Detail } from "./Detail";
import s from "./prices.module.css";

type Missing = NonNullable<Schema<"PriceBoardResponse">["missing"]>;
type Average = Schema<"PriceAverageResponse">;
const NO_TABLES: AverageTable[] = [];
/** The table that takes the place of the spot prices. */
const FIRST = "wholesale";

interface Props {
  boards: ReturnType<typeof useBoards>; missing: Missing; choice: UnitChoice;
  /** An average, or a series that the reader brought. */
  picked: string; home: string; onPick: (id: string) => void;
  onType: () => void; onImport: () => void;
}

/** The board of the public edition, which has no spot prices. EIA's averages for the country take their place, with the reader's own prices beside them. */
export function Averaged({ boards, missing, choice, picked, home, onPick, onType, onImport }: Props) {
  const { board } = boards, prices = board.data, inPrices = useLabel(board, choice), mine = prices?.imports ?? [], isMine = mine.some((r) => r.id === picked);
  const tables = prices?.context ?? NO_TABLES, first = tables.find((t) => t.id === FIRST), others = tables.filter((t) => t.id !== FIRST), [below, setBelow] = useParam("below", "lease"), shown = others.find((t) => t.id === below) ?? others[0];
  const known = !first || first.rows.some((r) => r.id === picked);
  return (
    <SplitPane id="prices" initial={0.62} min={[480, 360]}>
      <SplitPane id="prices-board" direction="column" initial="content" min={[160, 200]}>
        {first ? <Averages of={first} stale={board.isPlaceholderData} picked={picked} onPick={onPick} hug above={<Notice missing={missing} onType={onType} onImport={onImport} />} />
          : <Panel title="US wholesale averages" hug><Notice missing={missing} onType={onType} onImport={onImport} /><Empty title="There are no averages for this date">EIA's outlook has them from 1990 on.</Empty></Panel>}
        <div className={cx(s.stack, mine.length > 0 && s.both)}>
          {(mine.length > 0 || !!prices?.import_problems.length) && (
            <Panel title="Your prices" classes="YOURS" hug stale={board.isPlaceholderData} source="Your file" footer="Only you see these. They stay in this browser or on this computer.">
              {!!prices?.import_problems.length && <ul className={s.alerts} role="status">{prices.import_problems.map((p) => <li key={p}>{p}</li>)}</ul>}
              <Prices label="Your prices" kind="price" groups={[]} rows={mine} choice={inPrices} picked={picked} onPick={onPick} />
            </Panel>
          )}
          {shown && <Averages of={shown} stale={board.isPlaceholderData} tools={others.length > 1 && <Segmented small label="Averages" value={shown.id} onChange={setBelow} options={others.map((t) => ({ value: t.id, label: AVERAGES[t.id] ?? t.name, tip: t.name }))} />} />}
        </div>
      </SplitPane>
      {isMine ? <Detail id={picked} choice={choice} ask gone={false} other={undefined} /> : <One id={known ? picked : home} choice={choice} />}
    </SplitPane>
  );
}

/** Why there are no spot prices, the page that has them, and what the reader can do here instead. */
function Notice({ missing, onType, onImport }: { missing: Missing; onType: () => void; onImport: () => void }) {
  return (
    <div className={s.missing} role="note">
      <p>{missing.text}<See at={missing.see} /></p>
      <p>{missing.instead}</p>
      <div><Button small onClick={onType}>Type prices</Button><Button small onClick={onImport}>Import prices</Button></div>
    </div>
  );
}

type Span = "5" | "all";
const SPANS: Choice<Span>[] = [{ value: "5", label: "5 years" }, { value: "all", label: "All", tip: "Since January 2000" }];
/** EIA's forecast, the cost of crude, and the average itself. */
const lookOf = (id: string, own: string): Pick<LineSeries, "colour" | "dash" | "width"> => (id === "ahead" ? { colour: "--forecast", dash: true, width: 1.5 } : id === own ? { colour: "--current", width: 1.75 } : { colour: "--p-crude", width: 1 });

/** One average: where it stands, what EIA expects, and how it went since 2000. */
function One({ id, choice }: { id: string; choice: UnitChoice }) {
  const at = usePriceDay(), query = useApi("/api/prices/average", { id, unit: unitQuery(choice), at }), { data, error, isPlaceholderData: stale } = query, [span, setSpan] = useParam<Span>("range", "5");
  const lines = useMemo(() => data?.lines.flatMap((l) => partsOf({ ...l, ...lookOf(l.id, data.id) }, data.estimated_from[l.id])) ?? [], [data]);
  const season = useMemo(() => data?.season && { ...data.season, freq: "M", unit: data.unit }, [data]);
  if (error) return <Panel title="Average by month"><ErrorNote error={error} onRetry={() => void query.refetch()} /></Panel>;
  if (!data) return <Panel title="Average by month"><Skeleton rows={12} /></Panel>;
  const last = data.last.period!, from = span === "all" ? undefined : `${Number(last.slice(0, 4)) - 5}${last.slice(4)}`;
  const legend: LegendItem[] = [...data.lines.map((l): LegendItem => ({ id: l.id, label: l.name, colour: lookOf(l.id, data.id).colour!, mark: l.id === "ahead" ? "dash" : "line" })), { id: "estimated", label: "Estimated by EIA", colour: "--ink-2", mark: "dash" }];
  return (
    <PanelGrid rows="minmax(0, 1.25fr) minmax(0, 1fr)">
      <Panel title={data.name} unit={data.unit} classes={[data.last.data_class, "FORECAST"]} stale={stale} source={data.source} date={month(last)} file={`${data.name}, US average`}>
        <Facts of={data} />
        <div className={s.span}>
          <Legend items={legend} />
          <Segmented small label="Years to draw" value={span === "all" ? "all" : "5"} onChange={setSpan} options={SPANS} />
        </div>
        <LineChart label={`${data.name}, US average by month`} lines={lines} from={from} legend={false} />
      </Panel>
      <Panel title="Time of year" unit={data.unit} classes={data.last.data_class} stale={stale} source={data.source} date={month(last)} footer={`${data.source}, average of each month`} file={`${data.name}, time of year`}>
        {season ? <SeasonalChart label={`${data.name}, through the year`} data={season} /> : <Empty title="There is no usual level yet">This needs an earlier year.</Empty>}
      </Panel>
    </PanelGrid>
  );
}

function Facts({ of: d }: { of: Average }) {
  const { last, ahead, over_crude: over } = d, usual = typeof last.avg === "number";
  return (
    <div className={s.facts}>
      <div className={s.now}>
        <Num value={last.value} unit={d.unit} showUnit lead lineage={last.ref} />
        <dl><dt>Month</dt><dd><Delta value={last.change} unit={d.unit} /></dd><dt>Year</dt><dd><Delta value={last.yoy} unit={d.unit} missing="There is no average for this month a year ago." /></dd></dl>
      </div>
      <dl className={s.standing}>
        <dt>What it is</dt><dd>US average for {month(last.period!)}{last.data_class === "ESTIMATED" && ", estimated by EIA"}</dd>
        {ahead && <><dt>EIA expects</dt><dd><Num value={ahead.value} unit={d.unit} lineage={ahead.ref} className={s.ahead} /> for {month(ahead.period!)}, in its outlook of {day(d.issued)}</dd></>}
        {usual && <><dt>Five years</dt><dd>low {num(last.min, d.unit)}, average {num(last.avg, d.unit)}, high {num(last.max, d.unit)}, for the same month</dd></>}
        {over && <><dt>Over crude</dt><dd><Delta value={over.value} unit={d.unit} />{typeof over.avg === "number" && <>, against {num(over.avg, d.unit)} on average in five years</>}</dd></>}
      </dl>
      <p className={s.note}>{d.note} {d.limit}<See at={d.see} /></p>
    </div>
  );
}
