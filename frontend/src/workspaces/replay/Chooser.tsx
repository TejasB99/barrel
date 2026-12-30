import { useEffect, useMemo, useRef, useState } from "react";
import { useApi } from "@/api/hooks";
import { latestPeriod, useIsPublic, useVocab, type Vocab } from "@/app/meta";
import { daysBetween, stepPeriod } from "@/app/periods";
import { Button, Calendar, DataTable, day, delta, Dialog, ErrorNote, num, Segmented, Select, Skeleton, type Column } from "@/ui";
import { chooseEvent, chooseMove, chooseWeeks, type Subject } from "./data";
import { began, canReplay, FIRST_WEEK, OWN_WEEKS, type EventCard, type EventMove } from "./time";
import s from "./chooser.module.css";

type View = "events" | "moves" | "weeks";
interface Props { subject: Subject; /** The replay hides how things ended, so the lists do too. */ isBlind: boolean; isAutopsy: boolean; /** True after a choice. */ onClose: (chosen?: boolean) => void }

/** Choose what the screen is about: a documented event, a large move, or weeks of the reader's own. */
export function Chooser(props: Props) {
  const { subject, isAutopsy, onClose } = props, isOwn = !subject.event && !subject.move && !!subject.period;
  const [view, setView] = useState<View>(subject.move ? "moves" : isOwn && !isAutopsy ? "weeks" : "events");
  return (
    <Dialog title={isAutopsy ? "Choose what to take apart" : "Choose what to replay"} width={940} onClose={() => onClose()}>
      <div className={s.chooser}>
        <Segmented<View> label="Choose from" value={view} onChange={setView} options={[
          { value: "events", label: "Documented events" }, { value: "moves", label: "Large moves" }, ...(isAutopsy ? [] : [{ value: "weeks" as const, label: "Your own weeks" }]),
        ]} />
        {view === "events" ? <Events {...props} /> : view === "moves" ? <Moves {...props} /> : <Weeks {...props} />}
      </div>
    </Dialog>
  );
}

const placeOf = (e: EventCard, vocab: Vocab) => e.place ?? e.regions.flatMap((r) => vocab.region(r)?.short ?? []).slice(0, 3).join(", ");

function Events({ subject: { library, event }, isBlind, isAutopsy, onClose }: Props) {
  const vocab = useVocab(), [text, setText] = useState(""), [kind, setKind] = useState("all"), { data } = library;
  const usable = useMemo(() => (data?.events ?? []).filter(canReplay), [data]), left = (data?.events.length ?? 0) - usable.length;
  const rows = useMemo(() => {
    const words = text.toLowerCase().split(/\s+/).filter(Boolean);
    const found = usable.filter((e) => (kind === "all" || e.category === kind) && words.every((w) => [e.title, e.blind_title, e.category_name, placeOf(e, vocab), e.start].join(" ").toLowerCase().includes(w)));
    return [...found.filter((e) => e.case), ...found.filter((e) => !e.case)];
  }, [usable, text, kind, vocab]);
  const columns = useMemo((): Column<EventCard>[] => [
    { id: "title", header: "Event", width: 340, grow: 1, align: "left", value: (e) => (isBlind ? e.blind_title : e.title) },
    { id: "category", header: "Kind", width: 130, align: "left", value: (e) => e.category_name },
    { id: "place", header: "Where", width: 240, align: "left", value: (e) => placeOf(e, vocab) },
    { id: "start", header: "Began", width: 104, align: "left", value: (e) => e.start, text: began },
  ], [isBlind, vocab]);
  if (library.error) return <ErrorNote error={library.error} onRetry={() => void library.refetch()} />;
  return (
    <>
      <div className={s.filters}>
        <input type="search" autoFocus className={s.search} value={text} placeholder="Name, place or year" aria-label="Find an event" onChange={(e) => setText(e.target.value)} />
        <Select small label="Kind" value={kind} onChange={setKind} width={190} options={[{ value: "all", label: "All kinds" }, ...(data?.categories ?? []).map((c) => ({ value: c.id, label: c.name, hint: `${c.count}` }))]} />
        <span>{data && (rows.length === usable.length ? `${usable.length} events` : `${rows.length} of ${usable.length} events`)}</span>
      </div>
      <div className={s.list}>
        {!data ? <Skeleton rows={14} /> : (
          <DataTable label="Documented events" columns={columns} rows={rows} rowKey={(e) => e.id} sortable selected={event?.id ?? null} follow sectionOf={(e) => (e.case ? "Case studies" : "Others")} exportable={false}
            onSelect={(e) => { chooseEvent(e, vocab, isAutopsy); onClose(true); }} empty={`No event matches${text ? ` "${text}"` : ""}. Try a place, a year or another kind.`} />
        )}
      </div>
      <p className={s.note}>{left > 0 && `${left} refinery sales and planned shutdowns are left out, because they have moved no oil so far. `}{data?.note}</p>
    </>
  );
}

const KINDS = [{ value: "all", label: "All" }, { value: "stocks", label: "Stocks" }, { value: "price", label: "Prices" }] as const;
type Kind = (typeof KINDS)[number]["value"];

function Moves({ subject: { move }, isBlind, isAutopsy, onClose }: Props) {
  const vocab = useVocab(), isPublic = useIsPublic(), [kind, setKind] = useState<Kind>("all"), [product, setProduct] = useState("all"), [region, setRegion] = useState("all");
  const query = useApi("/api/events/moves", { limit: 200, ...(kind === "all" ? {} : { kind }), ...(product === "all" ? {} : { product }), ...(region === "all" ? {} : { region }) }, { timeless: true }), { data } = query;
  const columns = useMemo((): Column<EventMove>[] => [
    { id: "name", header: "Figure", width: 230, grow: 1, align: "left", value: (m) => m.name },
    { id: "week", header: "Four weeks to", width: 104, align: "left", value: (m) => m.week, text: (m) => day(m.week) },
    ...(isBlind ? [] : [
      { id: "change", header: "Change", width: 128, change: true, value: (m: EventMove) => m.change, cell: (m: EventMove) => <span className={s.change}><b>{delta(m.change, m.unit)}</b><i>{m.unit}</i></span> },
      { id: "usual", header: "Usual", width: 70, about: `Stocks: the usual change at that time of year.${isPublic ? "" : " Prices: the usual size of a change over four weeks."}`, value: (m: EventMove) => m.usual, text: (m: EventMove) => (m.kind === "stocks" ? delta(m.usual, m.unit) : num(m.usual, m.unit)) },
      { id: "size", header: "Size", width: 170, align: "left" as const, about: "How far the move stands out. The list starts with the largest.", value: (m: EventMove) => m.size, text: (m: EventMove) => (m.kind === "stocks" ? `${num(m.size, "", 0)}% of normal stocks` : `${num(m.size, "", 0)} times the usual`) },
      { id: "events", header: "In the same weeks", width: 180, align: "left" as const, value: (m: EventMove) => m.events.map((e) => e.title).join(", ") },
    ]),
  ], [isBlind, isPublic]);
  return (
    <>
      <div className={s.filters}>
        {/* The public edition has no price differences, so every move there is one of stocks. */}
        {!isPublic && <Segmented<Kind> small label="Kind of figure" value={kind} onChange={setKind} options={[...KINDS]} />}
        <Select small label="Product" value={product} onChange={setProduct} width={180} options={[{ value: "all", label: "All products" }, ...vocab.products.filter((p) => p.weekly_regions.length > 0).map((p) => ({ value: p.id, label: p.name }))]} />
        <Select small label="Region" value={region} onChange={setRegion} width={190} options={[{ value: "all", label: "All regions" }, ...vocab.regions.map((r) => ({ value: r.id, label: r.name }))]} />
        <span>{data && (data.moves.length < data.total ? `The ${data.moves.length} largest of ${data.total}` : `${data.total} moves`)}</span>
      </div>
      <div className={s.list} data-stale={query.isPlaceholderData}>
        {query.error ? <ErrorNote error={query.error} onRetry={() => void query.refetch()} /> : !data ? <Skeleton rows={14} /> : (
          <DataTable label="Large moves" columns={columns} rows={data.moves} rowKey={(m) => m.id} sortable selected={move} follow exportable={false} rowTip={(m) => (isBlind ? undefined : m.text)}
            onSelect={(m) => { chooseMove(m, isAutopsy); onClose(true); }} empty="No move of this kind was large enough. Choose another product or region." />
        )}
      </div>
      <p className={s.note}>{isBlind && "Blind mode does not say which way a figure moved. "}{data && `${data.method} ${data.note}`}</p>
    </>
  );
}

/** Usual lengths of a replay in weeks. */
const LENGTHS = [{ value: "13", label: "A quarter" }, { value: "26", label: "Half a year" }, { value: "52", label: "A year" }, { value: "104", label: "Two years" }];
const YEAR = 52;

/** All weeks up to today. To choose some is not a part of the replay, so the calendars do not end at the date on screen. */
function Weeks(props: Props) {
  const query = useApi("/api/meta", undefined, { timeless: true }), newest = latestPeriod(query.data, "W");
  if (query.error) return <ErrorNote error={query.error} onRetry={() => void query.refetch()} />;
  return newest ? <OwnWeeks {...props} newest={newest} /> : <Skeleton rows={8} />;
}

function OwnWeeks({ subject: { period }, onClose, newest }: Props & { newest: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [from, setFrom] = useState(period?.open ?? stepPeriod(newest, "W", -52)), [to, setTo] = useState(period && period.end <= newest ? period.end : newest);
  // Two calendars open at once. The first question gets the focus.
  useEffect(() => box.current?.querySelector<HTMLElement>("[aria-current=date]")?.focus({ preventScroll: true }), []);
  const weeks = Math.round(daysBetween(from, to) / 7), problem = weeks < 1 ? "The last week must come after the first one." : weeks > OWN_WEEKS ? `Choose ${OWN_WEEKS} weeks at most.` : null;
  // A calendar turns to a date that was not picked in it. Otherwise it stays as it is, with the focus.
  const [turned, setTurned] = useState(0), turn = (a: string, b: string) => { setFrom(a); setTo(b < newest ? b : newest); setTurned(turned + 1); };
  const moved = (by: number) => [stepPeriod(from, "W", by), stepPeriod(to, "W", by)] as const;
  return (
    <div ref={box} className={s.weeks}>
      <section><h3>First week <b>{day(from)}</b></h3><Calendar key={turned} unit="week" value={from} min={FIRST_WEEK} max={newest} onPick={setFrom} /></section>
      <section><h3>Last week <b>{day(to)}</b></h3><Calendar key={turned} unit="week" value={to} min={FIRST_WEEK} max={newest} onPick={setTo} /></section>
      <section className={s.length}>
        <h3>Length <b>{weeks > 0 ? `${weeks} ${weeks === 1 ? "week" : "weeks"}` : "\u2013"}</b></h3>
        <Segmented small label="Length" value={`${weeks}`} options={LENGTHS} onChange={(v) => turn(from, stepPeriod(from, "W", Number(v)))} />
        <div>
          <Button small disabled={moved(-YEAR)[0] < FIRST_WEEK} onClick={() => turn(...moved(-YEAR))}>One year earlier</Button>
          <Button small disabled={moved(YEAR)[1] > newest} onClick={() => turn(...moved(YEAR))}>One year later</Button>
        </div>
        <p>The replay starts a quarter before the first week, so that you see where the market came from.</p>
        <Button disabled={!!problem} onClick={() => { chooseWeeks(from, to); onClose(true); }}>Replay these weeks</Button>
        {problem && <p role="alert">{problem}</p>}
      </section>
    </div>
  );
}
