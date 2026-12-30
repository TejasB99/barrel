import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useVocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { day, Empty, ErrorNote, inSentence, Panel, Skeleton, TextButton, useSize, Workspace } from "@/ui";
import { AnswerPanel } from "./Answer";
import { ASKED, LONGEST, readAsk, useAnswer, useExamples, writeAsk, type Answer, type Ask } from "./ask";
import { Basis, restsOn } from "./Basis";
import { ExampleList, NextSteps } from "./ExampleList";
import { Exhibits, useShown } from "./Exhibits";
import { entryOf, idOf, record, useLog, type Entry } from "./log";
import { QuestionLine } from "./Question";
import { arrange, chartItem, noteOf, shared, tableItem } from "./table";
import { Transcript } from "./Transcript";
import s from "./assistant.module.css";

/** Height of the heading, the last line and the margins around what an answer rests on. */
const AROUND = 72;
/** Up to this many words without a question mark, such as "150 kb/d", can fill in what the answer on screen asks for. */
const FEW = 5;
/** From this many questions on, the reader's own list needs the room that the example questions take beside an answer. "All questions" still shows them. */
const MANY = 3;

/**
 * A question line, the answer with its evidence, and a transcript. Reading order: the direct sentence, the sentences behind
 * it, the table and charts, then what all of it rests on. The address holds the question, so a link gives the same answer.
 */
export default function Assistant() {
  const params = useApp((a) => a.params), set = useApp((a) => a.set), client = useQueryClient(), vocab = useVocab();
  const ask = useMemo(() => readAsk(params), [params]), query = useAnswer(ask), answer = ask ? query.data : undefined, isOld = query.isPlaceholderData;
  const examples = useExamples(), entries = useLog((l) => l.entries), [draft, setDraft] = useState<{ text: string } | null>(null);
  const running = ask && query.isFetching && (isOld || !answer) ? ask.question : null, stopped = ask !== null && !query.isFetching && !query.error && (isOld || !answer);
  const isNew = useRef(false), settled = useRef(params);      // the address of the last answer, for a question that is stopped
  const line = useRef<HTMLInputElement>(null), byKeys = useRef(false), wantsLine = useRef(false);

  useLastQuestion(ask, params);
  usePicksFollowTheTopBar();
  useEffect(() => {
    if (!ask || !answer || isOld) return;
    const { product, region, at, asOf } = useApp.getState();
    settled.current = params;
    record(entryOf(ask, { product, region, at, asOf }, answer, new Date().toISOString()), isNew.current);
    isNew.current = false;
  }, [answer, isOld]);
  // A link or a button that was pressed with the keyboard goes away with the old answer. The keyboard then goes back to the question line.
  useEffect(() => {
    if (!wantsLine.current || (ask && (!answer || isOld))) return;
    wantsLine.current = false;
    if (document.activeElement === document.body) line.current?.focus();
  }, [ask, answer, isOld]);

  // Another question starts at its top, and the panel that explains a figure of the answer before goes away. Both keep their place while only the product, the region or the date changes.
  const main = useRef<HTMLDivElement>(null), shownId = ask && answer && !isOld ? idOf(ask) : null, before = useRef<string | null>(null);
  useEffect(() => {
    if (!shownId || shownId === before.current) return;
    toTheTop(main.current);
    const { context, closeContext } = useApp.getState();
    if (before.current && (context?.kind === "lineage" || context?.kind === "calculation")) closeContext();
    before.current = shownId;
  }, [shownId]);

  /** A step that the reader takes on this screen. */
  const move = (patch: Parameters<typeof set>[0]) => { wantsLine.current = byKeys.current; set(patch); };
  const go = (next: Ask) => { isNew.current = true; move({ params: writeAsk(next) }); };
  const start = (question: string) => go({ question, picks: {}, after: null });
  const pick = (input: string, value: string) => {
    if (!ask) return;
    // What came from the top bar is changed there, so that the bar and the answer agree.
    const from = answer?.tool?.inputs.find((i) => i.name === input || i.name === `${input}s`)?.origin;
    if (from === "screen" && input === "product" && vocab.product(value)) move({ product: value });
    else if (from === "screen" && input === "region" && vocab.region(value)) move({ region: value });
    else move({ params: writeAsk({ ...ask, picks: { ...ask.picks, [input]: value } }) });
  };
  const undo = (input: string) => { if (ask) { const { [input]: _, ...picks } = ask.picks; move({ params: writeAsk({ ...ask, picks }) }); } };
  /** A typed question follows on from the answer on screen. While that asks for something, the words on a button do the same as the button, and a few other words complete the question. */
  const type = (text: string) => {
    const open = isOld ? undefined : answer?.choices.find((c) => c.required), said = open?.options.find((o) => o.label.toLowerCase() === text.trim().toLowerCase());
    if (open && said) pick(open.input, said.value);
    else if (ask && open && !text.includes("?") && text.trim().split(/\s+/).length <= FEW) go({ ...ask, question: `${ask.question} ${text.trim()}`.slice(0, LONGEST) });
    else go({ question: text.trim().slice(0, LONGEST), picks: {}, after: (isOld ? null : answer?.previous) ?? ask?.after ?? null });
  };
  const follow = (question: string) => (answer?.status === "answered" ? type(question) : start(question));
  const reopen = (e: Entry) => { isNew.current = false; set({ ...e.view, params: writeAsk(e.ask) }); };
  const stop = () => { if (settled.current !== params && ask) { setDraft({ text: ask.question }); set({ params: readAsk(settled.current) ? settled.current : {} }); } else void client.cancelQueries({ queryKey: ASKED }); };
  const close = () => { settled.current = {}; move({ params: {} }); };

  const waitsForChoice = !isOld && answer?.status === "needs_choice", refused = answer?.status === "cannot_answer", hasNext = ask !== null && !refused, hasSide = hasNext || entries.length > 0;
  return (
    <Workspace title="Research assistant" subtitle={examples.data?.model.text}>
      <div className={s.screen} onKeyDownCapture={() => { byKeys.current = true; }} onPointerDownCapture={() => { byKeys.current = false; }}>
        <div className={s.grid} data-side={hasSide}>
          <QuestionLine line={line} running={running} draft={draft} onAsk={type} onStop={stop} hint={ask ? undefined : <Hint />}
            prompt={waitsForChoice ? "Press a button below, or type your own answer" : answer?.status === "answered" ? "Ask the next question, or follow on, such as: and gasoline?" : (examples.data?.title ?? "Ask about US petroleum markets")} />
          <div ref={main} className={s.main} data-refused={refused || undefined}>
            {!ask ? <ExampleList query={examples} onAsk={start} />
              : query.error ? <Panel title={ask.question}><ErrorNote error={query.error} onRetry={() => void query.refetch()} /></Panel>
              : !answer ? <Panel title={ask.question}>{stopped ? <Empty title="This question was stopped"><TextButton onClick={() => void query.refetch()}>Ask it again</TextButton> or choose another one.</Empty> : <Skeleton rows={8} />}</Panel>
              : <Result answer={answer} ask={ask} stale={isOld} onAsk={follow} onPick={pick} onUndo={undo} />}
            {refused && <ExampleList query={examples} title="Questions that BARREL can answer" without={answer.suggestions} onAsk={start} />}
          </div>
          {hasSide && (
            <div className={s.side}>
              {hasNext && <NextSteps query={examples} answer={answer} current={ask.question} stale={isOld} onFollow={follow} onAsk={start} onAll={close} brief={entries.length >= MANY} />}
              {entries.length > 0 && <Transcript open={ask && idOf(ask)} onOpen={reopen} />}
            </div>
          )}
        </div>
      </div>
    </Workspace>
  );
}

/** Scroll back whatever holds an answer: its own parts, and on a phone the screen around it. */
function toTheTop(main: HTMLElement | null) {
  if (!main) return;
  for (const el of main.querySelectorAll<HTMLElement>("div, ol")) if (el.scrollTop) el.scrollTop = 0;
  for (let el = main.parentElement; el; el = el.parentElement) if (el.scrollTop) el.scrollTop = 0;
}

/** Where a question takes what it leaves out. */
function Hint() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), vocab = useVocab(), p = vocab.product(product), r = vocab.region(region);
  return p && r ? <>What a question leaves out comes from the top bar: {r.short} {inSentence(p.name)}, {at ? day(at) : "latest figures"}.{asOf && ` Only figures published by ${day(asOf)} are used.`}</> : null;
}

interface ResultProps { answer: Answer; ask: Ask; stale: boolean; onAsk: (question: string) => void; onPick: (input: string, value: string) => void; onUndo: (input: string) => void }

/**
 * From 1180 px the words stand on the left, with what they rest on below them, and the table and charts on the right. Down to
 * 780 px both kinds of words share the top. On a narrow screen everything is in one column that scrolls.
 */
function Result({ answer, ask, stale, onAsk, ...rest }: ResultProps) {
  const [room, all] = useSize<HTMLDivElement>(), [words, said] = useSize<HTMLDivElement>(), [parts, inner] = useSize<HTMLDivElement>(), shown = useShown(answer), hasBasis = restsOn(answer), t = answer.table;
  const shape = !t && !shown.charts.length ? "plain" : all.width >= 1180 ? "wide" : all.width >= 780 ? "medium" : "narrow", left = Math.round(Math.min(620, all.width * 0.37));
  const items = [...(t ? [tableItem(shown.columns, t, noteOf(t, shown.bars), shape === "wide" ? all.width - left - 1 : all.width)] : []), ...shown.charts.map(chartItem)], basis = hasBasis ? inner.height + AROUND : 0;
  const top = shape === "medium" ? shared(all, said.height, basis, items) : 0, above = { wide: 0, medium: top + 1, narrow: said.height + basis + 2, plain: 0 }[shape];
  const plan = arrange({ width: shape === "wide" ? all.width - left - 1 : all.width, height: all.height - above }, items);
  const tracks = { wide: { gridTemplateColumns: `${left}px minmax(0, 1fr)` }, medium: { gridTemplateRows: `max-content minmax(${plan.height}, 1fr)` }, narrow: { gridTemplateRows: `max-content minmax(${plan.height}, 1fr) max-content` }, plain: undefined }[shape];
  return (
    <div ref={room} className={s.room}>
      {all.width > 0 && (
        <div className={s.result} data-shape={shape} data-basis={hasBasis} style={tracks}>
          <div className={s.words}><div ref={words}><AnswerPanel answer={answer} ask={ask} stale={stale} onAsk={onAsk} {...rest} /></div></div>
          {hasBasis && <div className={s.rests} style={{ minHeight: top || undefined }}><div><Basis answer={answer} stale={stale} fill={shape === "wide" || shape === "medium"} measure={parts} /></div></div>}
          {shape !== "plain" && <div className={s.behind}><Exhibits answer={answer} shown={shown} plan={plan} stale={stale} onAsk={onAsk} /></div>}
        </div>
      )}
    </div>
  );
}

/** Coming back to this screen without a question in the address opens the last one again. */
function useLastQuestion(ask: Ask | null, params: Record<string, string>) {
  useEffect(() => { const { last } = useLog.getState(); if (!readAsk(useApp.getState().params) && last) useApp.getState().set({ params: last }); }, []);
  useEffect(() => useLog.setState({ last: ask ? params : null }), [ask, params]);
}

/** A new product or region in the top bar replaces the one that was picked for a question. Otherwise the bar would do nothing. */
function usePicksFollowTheTopBar() {
  useEffect(() => useApp.subscribe((now, old) => {
    if (now.workspace !== old.workspace || now.params !== old.params) return;
    const gone = (["product", "region"] as const).filter((k) => now[k] !== old[k]).map((k) => `pick-${k}`).filter((k) => k in now.params);
    if (gone.length) now.set({ params: Object.fromEntries(Object.entries(now.params).filter(([k]) => !gone.includes(k))) });
  }), []);
}
