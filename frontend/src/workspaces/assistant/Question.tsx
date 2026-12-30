import { useEffect, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import { useEscape, useShortcut } from "@/app/keys";
import { Button, cx, Kbd } from "@/ui";
import { LONGEST } from "./ask";
import { useLog } from "./log";
import s from "./assistant.module.css";

/** After this many seconds the reader deserves to know why it takes so long. */
const SLOW = 5;

interface Props {
  /** Holds the input, so that the screen can put the keyboard there. */
  line: RefObject<HTMLInputElement | null>;
  /** The question that is running, or null. */
  running: string | null;
  /** What the line says while it is empty. */
  prompt: string;
  /** Where a question takes what it leaves out, under the line. */
  hint?: ReactNode;
  /** Words to put back in the line, such as a question that was stopped. A new object replaces what is there. */
  draft: { text: string } | null;
  onAsk: (question: string) => void;
  onStop: () => void;
}

/** The question line. Up and Down bring back earlier questions, as on a terminal. */
export function QuestionLine({ line: input, running, prompt, hint, draft, onAsk, onStop }: Props) {
  const [text, setText] = useState(""), [back, setBack] = useState(-1);
  const entries = useLog((l) => l.entries), seconds = useSeconds(running);
  useShortcut("q", "Go to the question line", () => input.current?.focus());
  useEscape(running !== null, onStop);
  useEffect(() => { if (draft) { setText(draft.text); setBack(-1); input.current?.focus(); } }, [draft]);

  const recall = (step: number) => {
    const earlier = [...new Set(entries.map((e) => e.ask.question))], next = Math.max(-1, Math.min(earlier.length - 1, back + step));
    setBack(next);
    setText(next < 0 ? "" : earlier[next]!);
  };
  const key = (e: KeyboardEvent) => {
    if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); recall(e.key === "ArrowUp" ? 1 : -1); }
    else if (e.key === "Escape" && text) { e.preventDefault(); setText(""); setBack(-1); }
  };
  const send = () => { if (!text.trim()) return input.current?.focus(); onAsk(text); setText(""); setBack(-1); };
  return (
    <div className={s.ask}>
      <form className={s.field} onSubmit={(e) => { e.preventDefault(); send(); }}>
        <input ref={input} aria-label="Question" value={text} maxLength={LONGEST} placeholder={running ? `Working on “${running}”` : prompt} autoComplete="off" spellCheck={false} onChange={(e) => { setText(e.target.value); setBack(-1); }} onKeyDown={key} />
        <span className={s.status} role="status">{running !== null && <><span className="sr">Working on {running}. </span>{seconds >= SLOW && "The first answer of a kind can take a minute. "}</>}</span>
        {running !== null
          ? <><span className={s.status} aria-hidden="true">{seconds} s</span><Button small quiet data-tip="Stop this question (Esc)" onClick={onStop}>Stop</Button></>
          : !text && <span className={cx(s.status, s.key)} data-tip="Q brings you here. The up arrow brings back earlier questions."><Kbd>Q</Kbd></span>}
        <Button type="submit" disabled={!text.trim()}>Ask</Button>
      </form>
      {hint && <p className={s.under}>{hint}</p>}
    </div>
  );
}

/** Whole seconds since the question was sent. */
function useSeconds(running: string | null): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    setSeconds(0);
    if (running === null) return;
    const start = Date.now(), timer = setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 250);
    return () => clearInterval(timer);
  }, [running]);
  return seconds;
}
