import { formatUrl } from "@/app/url";
import { useApp } from "@/app/store";
import { writeAsk } from "./ask";
import s from "./assistant.module.css";

/** Questions as plain links. Each one can also be opened in a new tab. `current` is the one on screen, and `further` numbers those that a list with little room leaves out. */
export function Links({ questions, current, further, onAsk }: { questions: string[]; current?: string; further?: ReadonlyMap<string, number>; onAsk: (question: string) => void }) {
  // A link carries the product, region and dates on screen, so follow those too.
  useApp((a) => formatUrl({ ...a, workspace: "", params: {} }));
  return (
    <ul className={s.links}>
      {questions.map((q) => (
        <li key={q} data-further={further?.get(q)}>
          <a href={formatUrl({ ...useApp.getState(), workspace: "assistant", params: writeAsk({ question: q, picks: {}, after: null }) })} aria-current={q === current || undefined}
            onClick={(e) => { if (e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); onAsk(q); }}>{q}</a>
        </li>
      ))}
    </ul>
  );
}
