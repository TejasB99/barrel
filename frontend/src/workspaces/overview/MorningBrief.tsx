import { useEffect, useState, type ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { buildUrl, type ApiError, type Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { SNAPSHOT } from "@/api/snapshot";
import { Go } from "@/app/links";
import { useApp } from "@/app/store";
import { useNow } from "@/app/useNow";
import { atStart, Button, ClassTag, countdown, day, delta, Delta, ErrorNote, inSentence, LinkButton, NOT_AVAILABLE, Num, scoreDigits, shortDay, Skeleton, TextButton, toast, withUnit, Workspace, type DataClass } from "@/ui";
import { BriefItem } from "./BriefItem";
import { Dated, Ruler } from "./bits";
import { useBrief } from "./data";
import { gapOf, rarity, type Brief, type Odds } from "./facts";
import s from "./brief.module.css";

type Row = Schema<"BriefRow">;
type Ahead = Schema<"BriefForecasts">;

/** The brief as a document: what it covers, what changed and why, then the figures and lists behind it. Paper gets a light version from the server. */
export default function MorningBrief({ switcher }: { switcher: ReactNode }) {
  const at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), query = useBrief(), ahead = useApi("/api/brief/forecasts", { at }), weekly = query.data?.releases.find((r) => r.freq === "W");
  const file = (download: boolean) => buildUrl("/api/brief/export.html", { at, as_of: asOf, download: download || undefined }), [isPreparing, setPreparing] = useState(false), isThere = !SNAPSHOT && !!query.data;
  // The page holds forecasts, so for an earlier week the server may need some seconds to make it.
  const print = () => { if (isPreparing) return; setPreparing(true); printPage(file(false), () => setPreparing(false)); };
  useEffect(() => {
    if (!isThere) return;
    const key = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "p") { e.preventDefault(); print(); } };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  });
  return (
    <Workspace title="Morning brief" subtitle={weekly && `${atStart(weekly.period_text)}, all products`} scroll
      tools={<>{isThere && <><Button data-tip="Prints a light page on two sheets (Ctrl+P). Choose “Save as PDF” as the printer to keep it as a file" disabled={isPreparing} onClick={print}>{isPreparing ? "Preparing the page…" : "Print or save PDF"}</Button><LinkButton icon="download" href={file(true)} download data-tip="One file that opens in any browser, without a connection">Download HTML</LinkButton></>}{switcher}</>}>
      <Dated query={query} rows={22} className={s.frame} title="There is no brief for this week">{(d) => <Page brief={d} ahead={ahead} />}</Dated>
    </Workspace>
  );
}

/** Print another page without leaving this one. `ready` is called as soon as the page is there, or cannot be opened. */
function printPage(url: string, ready: () => void) {
  const frame = document.createElement("iframe"), away = () => setTimeout(() => frame.remove(), 500);
  frame.className = s.printed!;
  frame.title = "Morning brief for printing";
  frame.onload = () => {
    const page = frame.contentWindow;
    ready();
    if (!page?.document.querySelector("main")) { away(); return toast("The brief could not be opened for printing. Try again, or download it.", { bad: true }); }
    page.addEventListener("afterprint", away);
    page.focus();
    page.print();
  };
  frame.src = url;
  document.body.append(frame);
}

const PUBLISHED: DataClass[] = ["REPORTED", "DERIVED"];
/** A heading, with the classes of the figures under it. */
const Title = ({ of, children }: { of?: DataClass[]; children: ReactNode }) => <h2>{children}{of?.map((c) => <ClassTag key={c} of={c} />)}</h2>;

function Page({ brief, ahead }: { brief: Brief; ahead: UseQueryResult<Ahead, ApiError> }) {
  const [all, setAll] = useState(false), week = `EIA, week ending ${day(brief.week)}.`, priced = brief.prices.find((r) => r.date)?.date, first = brief.items.filter((i) => i.first_view), rest = brief.items.filter((i) => !i.first_view), left = [...brief.left_out, ...(ahead.data?.left_out ?? [])];
  return (
    <article className={s.page}>
      <header className={s.head}>
        <p className={s.lead}>{brief.headline}</p>
        <Covers brief={brief} />
      </header>
      <section className={s.changes}>
        <div className={s.top}><Title of={PUBLISHED}>What changed, most unusual first</Title><span>Contributing lines</span><div className={s.rare}><Ruler /><span>How rare</span></div></div>
        {first.length ? <ol>{first.map((i) => <BriefItem key={i.id} item={i} />)}</ol> : <p>{brief.headline}</p>}
        {rest.length > 0 && <p className={s.more}><TextButton aria-expanded={all} onClick={() => setAll(!all)}>{all ? "Hide the more ordinary changes" : `Show ${rest.length} more ordinary changes`}</TextButton></p>}
        {all && <ol>{rest.map((i) => <BriefItem key={i.id} item={i} brief />)}</ol>}
        <p className={s.note}>The marks of the scale stand for one week in 4, 10, 25, 100 and 500, in the same season of the last ten years or as far back as the figures go. The triangle points up for more than usual and down for less.</p>
      </section>
      <div className={s.rest}>
        <div className={s.figures}>
          <Figures title="At a glance" rows={brief.glance} average note={`${week} Change on the week, and distance from the five-year average.`} />
          <Sentences title="Inventories furthest from normal" of={PUBLISHED} rows={brief.levels} note={`${week} One line for each product and direction, the rarest for the time of year first.`} />
          <Expected ahead={ahead} />
          {brief.prices.length > 0 && <Figures title="Prices and spreads" rows={brief.prices} note={`EIA, spot prices${priced ? ` of ${day(priced)}` : ""}. Change on the week.`} />}
          <Figures title="Your watchlist" rows={brief.watchlist.rows} average note={brief.watchlist.note ?? undefined} />
        </div>
        <div className={s.lists}>
          <Alerts rows={brief.alerts} note={`${week} An alert is on while a figure is far outside its usual range.`} />
          <Events brief={brief} />
          {ahead.data && <Sentences title="Forecasts that moved or missed" of={["FORECAST", "REPORTED"]} rows={surprises(ahead.data)} />}
        </div>
        <div className={s.moves}>
          {brief.movements && <Sentences title={`Movements and trade by country, ${brief.movements.period_text}`} of={PUBLISHED} rows={brief.movements.rows.map((r) => ({ ...r, also: r.lines.length ? `${r.lines.map((l, i) => `${i ? inSentence(l.label) : l.label} ${delta(l.effect, "kb/d")}`).join(", ")} kb/d.` : null }))} noun="month" note={`${brief.movements.new ? "New since the weekly report. " : ""}${brief.movements.note} Source: ${brief.movements.source.name}.`} />}
        </div>
      </div>
      <footer className={s.foot}>
        {left.length > 0 && <section><h2>Left out</h2>{left.map((g) => <p key={g.section}>{g.section}: {g.reason}</p>)}</section>}
        <section><h2>How the brief is made</h2><ul>{brief.method.map((x) => <li key={x}>{x}</li>)}</ul></section>
        <section><h2>Limits</h2><ul>{[...brief.limitations, ...(ahead.data?.next ? [ahead.data.next.note] : [])].map((x) => <li key={x}>{x}</li>)}</ul></section>
      </footer>
    </article>
  );
}

/** One measure can be in both lists: its forecast moved, and the last one missed. So each line gets a key of its own. */
const surprises = ({ changed, missed }: Ahead): Said[] =>
  [...changed.map((r) => ({ ...r, id: `moved ${r.id}` })), ...missed.map((r) => ({ ...r, id: `missed ${r.id}` }))].sort((a, b) => a.unusual.percent - b.unusual.percent);

/** Which reports the brief covers, and when the next ones are due. */
function Covers({ brief }: { brief: Brief }) {
  const now = useNow(), asOf = useApp((a) => a.asOf);
  return (
    <>
      {asOf && <p className={s.alert}>This brief uses only what had been published by {day(asOf)}. The figures carry EIA's later revisions.</p>}
      <table className={s.table}>
        <thead><tr><th>Report</th><th>This brief covers</th><th>Released</th><th>Next</th><th>Due</th></tr></thead>
        <tbody>{brief.releases.map((r) => {
          const left = Date.parse(r.next_release_at) - now;
          return <tr key={r.freq}><th>{r.name}</th><td>{atStart(r.period_text)}</td><td>{r.released_text}</td><td>{atStart(r.next_period_text)}</td><td>{r.next_text}{r.overdue ? <span className={s.late}>, and this brief does not include it</span> : !asOf && brief.latest && left > 0 && left < 3 * 86_400_000 && <span className={s.quiet}>, in {countdown(left)}</span>}</td></tr>;
        })}</tbody>
      </table>
    </>
  );
}

function Figures({ title, rows, average, note }: { title: string; rows: Row[]; average?: boolean; note?: string }) {
  if (!rows.length) return note ? <section><h2>{title}</h2><p className={s.note}>{note}</p></section> : null;
  return (
    <section>
      <Title of={PUBLISHED}>{title}</Title>
      <table className={s.table}>
        <thead><tr><th /><th>Latest</th><th /><th>Change</th>{average && <th data-tip="Distance from the average of the same week in the last five years">vs 5-yr</th>}<th>How rare</th></tr></thead>
        <tbody>{rows.map((r) => {
          const gap = average ? gapOf(r.seasonal) : null, digits = scoreDigits(r.unit);
          return (
            <tr key={r.id}>
              <th><Go link={r.link}>{r.name}</Go></th>
              <td><Num of={r.value} digits={digits} missing={r.reason ?? undefined} /></td><td>{r.unit}</td><td><Delta value={r.change?.value} unit={r.unit} digits={digits} tip={r.usual ? `Usual for the time of year: ${withUnit(r.usual.value, r.unit, digits)}` : undefined} /></td>
              {average && <td>{gap ? <Delta value={gap.value} unit="%" text={`${delta(gap.value, "%")}${gap.unit === "%" ? "%" : ` ${gap.unit}`}`} /> : <span className={s.quiet}>{NOT_AVAILABLE}</span>}</td>}
              <td data-tip={r.unusual?.odds ?? r.reason ?? undefined}>{r.unusual ? rarity(r.unusual) : <span className={s.quiet}>{NOT_AVAILABLE}</span>}</td>
            </tr>
          );
        })}</tbody>
      </table>
      {note && <p className={s.note}>{note}</p>}
    </section>
  );
}

/** What BARREL expects from the next report. It loads on its own, because it runs a model. */
function Expected({ ahead }: { ahead: UseQueryResult<Ahead, ApiError> }) {
  const next = ahead.data?.next;
  if (ahead.error) return <section><h2>What BARREL expects from the next report</h2><ErrorNote inline error={ahead.error} onRetry={() => void ahead.refetch()} /></section>;
  if (!ahead.data) return <section><h2>What BARREL expects from the next report</h2><Skeleton rows={5} /></section>;
  if (!next) return null;
  return (
    <section>
      <Title of={[...new Set(next.rows.map((r) => r.data_class))]}>What BARREL expects for the week to {day(next.week)}</Title>
      <table className={s.table}>
        <thead><tr><th /><th>Estimate</th><th /><th>Change</th><th data-tip="The middle change in the same weeks of the last five years">Usual</th><th data-tip="How far BARREL's estimate was from the published figure, on average, in a test on past reports">Average miss</th></tr></thead>
        <tbody>{next.rows.map((r) => <tr key={r.id}><th><Go link={r.link}>{r.name}</Go></th><td><Num of={r.expected} /></td><td>{r.unit}</td><td><Delta value={r.change} unit={r.unit} /></td><td><Num value={r.usual_change} unit={r.unit} change className={s.usual} /></td><td><Num value={r.average_miss} unit={r.unit} /></td></tr>)}</tbody>
      </table>
      <p className={s.note}>{next.based_on}</p>
    </section>
  );
}

type Said = { id: string; sentence: string; unusual: Odds; link: Row["link"]; /** What says the same elsewhere, in one sentence. */ also?: string | null };
function Sentences({ title, of, rows, noun = "week", note }: { title: string; of: DataClass[]; rows: Said[]; noun?: string; note?: string }) {
  if (!rows.length) return null;
  return <section><Title of={of}>{title}</Title><ul className={s.list}>{rows.map((r) => <li key={r.id}><div><Go link={r.link}>{r.sentence}</Go>{r.also && <p>{r.also}</p>}</div><span data-tip={r.unusual.odds}>{rarity(r.unusual)}{noun !== "week" && ` ${noun}s`}</span></li>)}</ul>{note && <p className={s.note}>{note}</p>}</section>;
}

function Alerts({ rows, note }: { rows: Brief["alerts"]; note: string }) {
  if (!rows.length) return null;
  return <section><Title of={PUBLISHED}>Open alerts</Title><ul className={s.list}>{rows.map((a) => <li key={a.id}><Go link={a.link}>{a.sentence}</Go><span data-tip={`On since the week to ${day(a.start)}`}>{a.new ? "new" : a.weeks === 1 ? "1 week" : `${a.weeks} weeks`}</span></li>)}</ul><p className={s.note}>{note}</p></section>;
}

function Events({ brief }: { brief: Brief }) {
  return (
    <section>
      <h2>Documented events</h2>
      {brief.events.length ? (
        <ul className={s.list}>{brief.events.map((e) => (
          <li key={e.id}><div><Go link={e.link}>{e.title}</Go><p>{e.sentence} {e.sources.map((x) => <span key={x.name} className={s.quiet}>{x.url ? <a href={x.url} target="_blank" rel="noreferrer">{x.name}</a> : x.name}</span>)}</p></div><span>{shortDay(e.date)}</span></li>
        ))}</ul>
      ) : <p className={s.none}>The library has none for this week.</p>}
      <p className={s.note}>{brief.events_note}</p>
    </section>
  );
}
