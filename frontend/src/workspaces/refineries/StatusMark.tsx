import type { Status } from "./data";
import s from "./status.module.css";

const WORDS: Record<string, string> = { normal: "Running normally, by a public report", partial: "Partly shut, by a public report", shutdown: "Shut, by a public report", unknown: "No public status report" };

/** The present condition of a refinery. Every state has a shape as well as a colour. Unknown is the usual one. */
export function StatusMark({ of, closed, size = 10 }: { of: Status; /** It stopped for good after EIA's list. */ closed?: boolean; size?: number }) {
  const state = closed ? "shutdown" : of in WORDS ? of : "unknown", words = closed ? "Closed since EIA's list" : WORDS[state]!;
  return (
    <svg className={`${s.mark} ${s[state]}`} width={size} height={size} viewBox="0 0 10 10" role="img" aria-label={words} data-tip={words}>
      {state === "normal" ? <circle cx={5} cy={5} r={4} fill="currentColor" /> : state === "shutdown" ? <path d="M1.5 1.5l7 7M8.5 1.5l-7 7" fill="none" stroke="currentColor" strokeWidth={2} />
        : <><circle cx={5} cy={5} r={3.6} fill="none" stroke="currentColor" strokeWidth={1.3} />{state === "partial" && <path d="M1.4 5a3.6 3.6 0 0 0 7.2 0z" fill="currentColor" />}</>}
    </svg>
  );
}
