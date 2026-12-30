import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useApi } from "@/api/hooks";
import { inPlace, useVocab } from "@/app/meta";
import { useShortcut } from "@/app/keys";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { Button, day, Empty, ErrorNote, inSentence, MethodNotes, PanelGrid, Skeleton, SplitPane } from "@/ui";
import { cx } from "@/ui/cx";
import { Causes, Meanings, Shown } from "./Columns";
import { eveOf, type Subject } from "./data";
import { figureOf, figuresOf, type Report } from "./dissect";
import { Evidence, type View } from "./Evidence";
import s from "./autopsy.module.css";

interface Props { subject: Subject; onChoose: () => void; onReplay: () => void }

/** One event in ten steps. Each step keeps three things apart: what the data show, what they may mean, and what supports a cause. */
export function Autopsy({ subject: { library, id, period, isLost }, onChoose, onReplay }: Props) {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), vocab = useVocab();
  const query = useApi("/api/autopsy/{event_id}", { product, region }, { params: { event_id: id ?? "" }, enabled: id !== null }), { data, error } = query;
  // Without a market, the server takes the one that shows the event best. That is what to offer when this one has no autopsy.
  const isRefused = !!error && !query.isFetching && error.status === 422, best = useApi("/api/autopsy/{event_id}", {}, { params: { event_id: id ?? "" }, enabled: isRefused }), offer = best.data?.id === id ? best.data : undefined, there = offer && vocab.region(offer.region);
  // A link may bring no date. Once the reader changes it in the top bar, it stays as it is.
  useEffect(() => { const { at, asOf, set } = useApp.getState(); if (period && at === null && asOf === null) set(eveOf(period)); }, [id, period]);
  if (library.error && !id) return <ErrorNote error={library.error} onRetry={() => void library.refetch()} />;
  if (isLost || (library.data && !id)) {
    return (
      <Empty title={isLost ? "This event is not in the library" : "Weeks alone cannot be taken apart"} action={<Button onClick={onChoose}>Choose an event or a large move</Button>}>
        {isLost ? "The link may be older than the library." : "An autopsy asks what broke from the usual pattern, so it needs an event or a large move to start from."}
      </Empty>
    );
  }
  if (error && !query.isFetching) {
    const way = <>{offer && there && <Button onClick={() => useApp.getState().set({ product: offer.product, region: offer.region })}>Show {inSentence(offer.product_name)} {inPlace(there)}</Button>}<Button quiet onClick={onChoose}>Choose another event</Button></>;
    return <ErrorNote error={error} onRetry={() => void query.refetch()} title={error.status >= 400 && error.status < 500 ? "There is no autopsy for this choice" : undefined} action={way} />;
  }
  // Another event never waits behind the figures of this one. Another market of the same event may.
  const report = data && data.id === id ? data : null;
  if (!report) return <div className={s.waiting}><p role="status">Taking the event apart. The first time takes up to a minute.</p><Skeleton rows={16} /></div>;
  return <Dissection key={report.id} report={report} stale={query.isPlaceholderData} onReplay={period ? onReplay : undefined} />;
}

function Dissection({ report, stale, onReplay }: { report: Report; stale: boolean; onReplay?: () => void }) {
  const [wanted] = useParam("step", ""), [picked, setPicked] = useParam("chart", ""), [view, setView] = useParam<View | "">("show", ""), [entry, setEntry] = useState<number | null>(null);
  const at = Math.max(0, report.steps.findIndex((x) => x.id === wanted)), step = report.steps[at]!, figures = useMemo(() => figuresOf(report), [report]);
  // One change of the address for each choice, so that the back button goes back by one.
  const show = (next: { step: string; chart?: string | null; view?: View }) => {
    const { params: { step: _step, chart: _chart, show: shown, ...rest }, set } = useApp.getState(), kind = next.view ?? shown;
    set({ params: { ...rest, step: next.step, ...(next.chart ? { chart: next.chart } : {}), ...(kind ? { show: kind } : {}) } });
  };
  const choose = (n: number) => { const next = report.steps[Math.max(0, Math.min(report.steps.length - 1, n))]!; setEntry(null); show({ step: next.id }); };
  const openEntry = (n: number | null) => {
    setEntry(n);
    const e = n === null ? undefined : report.timeline[n];
    if (e) show({ step: e.step, chart: figureOf(e, figures), view: "chart" });
  };
  useShortcut("[", "Previous step of the autopsy", () => choose(at - 1));
  useShortcut("]", "Next step of the autopsy", () => choose(at + 1));
  const list = useRef<HTMLDivElement>(null);
  const keys = (e: KeyboardEvent) => {
    const to = { ArrowDown: at + 1, ArrowRight: at + 1, ArrowUp: at - 1, ArrowLeft: at - 1, Home: 0, End: report.steps.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const next = Math.max(0, Math.min(report.steps.length - 1, to));
    choose(next);
    list.current?.querySelectorAll<HTMLElement>("[role=tab]")[next]?.focus();
  };
  return (
    <div className={cx(s.autopsy, stale && s.stale)} aria-busy={stale}>
      <Case report={report} onReplay={onReplay} />
      <div ref={list} role="tablist" aria-orientation="vertical" aria-label="Ten steps" className={s.steps} onKeyDown={keys}>
        {report.steps.map((x) => (
          <button key={x.id} type="button" role="tab" id={`step-${x.id}`} aria-selected={x === step} aria-controls="autopsy-step" tabIndex={x === step ? 0 : -1} onClick={() => choose(x.number - 1)}>
            <i>{x.number}</i><b>{x.title}</b><span>{x.finding}</span>
          </button>
        ))}
      </div>
      <section role="tabpanel" id="autopsy-step" aria-labelledby={`step-${step.id}`} className={s.step}>
        <header className={s.finding}><p>{step.question}</p><h2>{step.finding}</h2></header>
        <div className={s.rest}>
          <SplitPane id="autopsy" direction="column" initial={0.58} min={[230, 140]}>
            <Evidence report={report} step={step} figures={figures} picked={picked} onPick={(id) => { setEntry(null); setPicked(id); }} view={view} onView={setView} entry={entry} onEntry={openEntry} />
            <PanelGrid columns="minmax(0, 1.7fr) minmax(0, 1fr) minmax(0, 1fr)"><Shown step={step} name={report.title} /><Meanings step={step} /><Causes step={step} name={report.title} /></PanelGrid>
          </SplitPane>
        </div>
      </section>
      <p className={s.hindsight}>{report.hindsight}</p>
    </div>
  );
}

/** What the case is, and its result in a few sentences. */
function Case({ report, onReplay }: { report: Report; onReplay?: () => void }) {
  const vocab = useVocab(), place = vocab.region(report.region), span = `The path starts in the week to ${day(report.base_week)}. The last report before the start covered the week to ${day(report.seen_week)}. The figures run to the week to ${day(report.last_week)}.`;
  return (
    <header className={s.case}>
      <div>
        <p><b>{report.title}</b> <span>{report.when}</span> <span>{report.product_name} {place ? inPlace(place) : report.region_name}</span></p>
        <p>{report.headline}</p>
      </div>
      {onReplay && <Button onClick={onReplay}>Replay these weeks</Button>}
      <MethodNotes parts={[{ title: "How it works", lines: [...report.method, span] }, { title: "What it cannot say", lines: report.limitations }, { title: "Revised figures", lines: [report.revised_note] }]} />
    </header>
  );
}
