import { useMemo } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/api/client";
import { Button, cx, LinkButton, Loaded, Panel } from "@/ui";
import { destination, type Answer, type Examples } from "./ask";
import { Links } from "./Links";
import s from "./assistant.module.css";

const NONE: string[] = [];
const FIRST = "Questions to start with";

interface Group {
  title: string;
  questions: string[];
  /** Second and later examples of one tool, with their number. A list with little room leaves them out. */
  further: Map<string, number>;
}

/** The questions by subject, each one once, without those that stand elsewhere. The server gives the subjects and their order. */
export function groupsOf(e: Examples, without: string[] = NONE): Group[] {
  const used = new Set([...without, ...e.examples]), subjects = [...new Set(e.tools.map((t) => t.subject))];
  const groups = subjects.map((title): Group => {
    const mine = e.tools.filter((t) => t.subject === title && t.available).map((t) => t.examples.filter((q) => !used.has(q) && used.add(q)));
    return { title, questions: mine.flat(), further: new Map(mine.flatMap((all) => all.slice(1).map((q, i) => [q, i + 2] as const))) };
  });
  const rest = e.more.filter((q) => !used.has(q));
  return [{ title: FIRST, questions: e.examples.filter((q) => !without.includes(q)), further: new Map<string, number>() }, ...groups, { title: "More", questions: rest, further: new Map(rest.map((q) => [q, 3])) }].filter((g) => g.questions.length > 0);
}

interface Props { query: UseQueryResult<Examples, ApiError>; onAsk: (question: string) => void }

/** The example questions. They fill the screen until something has been asked, and the room under a question without an answer. The eight to start with lead, and the others stand in columns. */
export function ExampleList({ query, onAsk, title = "Example questions", without }: Props & { title?: string; without?: string[] }) {
  return <Panel title={title}><Loaded query={query} rows={12}>{(e) => <div className={cx(s.examples, s.wide, "fades")}><Groups of={e} without={without} onAsk={onAsk} /></div>}</Loaded></Panel>;
}

interface NextProps extends Props {
  answer?: Answer;
  /** The question on screen. */
  current: string;
  stale: boolean;
  /** Leave the eight out, once the reader has questions of their own. */
  brief: boolean;
  onFollow: (question: string) => void;
  onAll: () => void;
}
/** Where to go from an answer: its own screens, the questions that follow from it, and the eight to start with. */
export function NextSteps({ query, answer, current, stale, brief, onFollow, onAsk, onAll }: NextProps) {
  const links = answer?.links.flatMap((l) => destination(l.to) ?? []) ?? [], follow = answer?.status === "answered" ? answer.suggestions : [];
  return (
    <Panel hug title="Next steps" stale={stale} tools={<Button small quiet data-tip="Show every example question. This answer stays in the transcript." onClick={onAll}>All questions</Button>}>
      <div className={cx(s.examples, "fades")}>
        {links.length > 0 && (
          <section className={s.openIn}>
            <h3>Open in</h3>
            {links.map((l) => <LinkButton key={l.href} small href={l.href} onClick={(e) => { if (e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); l.open(); }}>{l.label}</LinkButton>)}
          </section>
        )}
        {follow.length > 0 && <section className={s.follow}><h3>Ask next</h3><Links questions={follow} onAsk={onFollow} /></section>}
        {(!brief || (!follow.length && !links.length)) && <Loaded query={query} rows={8}>{(e) => <section><h3>{FIRST}</h3><Links questions={e.examples.filter((q) => !follow.includes(q))} current={current} onAsk={onAsk} /></section>}</Loaded>}
      </div>
    </Panel>
  );
}

function Groups({ of: e, without = NONE, onAsk }: { of: Examples; without?: string[]; onAsk: (question: string) => void }) {
  const [first, ...rest] = useMemo(() => groupsOf(e, without), [e, without]), closed = e.tools.filter((t) => !t.available);
  const group = (g: Group) => <section key={g.title}><h3>{g.title}</h3><Links questions={g.questions} further={g.further} onAsk={onAsk} /></section>;
  return (
    <>
      {first && group(first)}
      <div className={s.kinds}>
        {rest.map(group)}
        {closed.length > 0 && <section><h3>Not available now</h3><ul>{closed.map((t) => <li key={t.id}>{t.title}. {t.reason}</li>)}</ul></section>}
      </div>
    </>
  );
}
