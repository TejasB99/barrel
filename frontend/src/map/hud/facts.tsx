import type { ReactNode } from "react";
import { IconButton, inSentence } from "@/ui";
import { cx } from "@/ui/cx";
import type { Card, Evidence } from "../engine/types";
import s from "./hud.module.css";

export const EVIDENCE: Record<Evidence, { name: string; about: string; dash?: string }> = {
  observed: { name: "Observed", about: "A figure that a public source reported." },
  estimated: { name: "Estimated", about: "Worked out by a model from reported figures.", dash: "6 3" },
  illustrative: { name: "Illustrative", about: "Drawn to help you read the map. No source reports it at that place or time.", dash: "0.1 3.6" },
};

/** The line style of a class of evidence: solid, long dashes or dots. The same three everywhere on the map. */
export function EvidenceLine({ of, width = 22 }: { of: Evidence; width?: number }) {
  return (
    <svg width={width} height={8} viewBox={`0 0 ${width} 8`} aria-hidden="true" className={s.evidenceLine}>
      <path d={`M1.5 4H${width - 1.5}`} fill="none" stroke="currentColor" strokeWidth={2} strokeDasharray={EVIDENCE[of].dash} strokeLinecap={of === "illustrative" ? "round" : "butt"} />
    </svg>
  );
}

/** Longer than this, a value gets a line of its own under its name. */
const LONG = 26;

/** Facts about one thing on the map. The tooltip and the pinned card share it, so both say the same. */
export function Facts({ card, hint, onClose, children }: { card: Card; /** What a click does. */ hint?: string; onClose?: () => void; children?: ReactNode }) {
  const { title, subtitle, evidence, note, rows, period, source } = card;
  return (
    <>
      <header className={s.factsHead}>
        <div><strong>{title}</strong>{subtitle && <span>{subtitle}</span>}</div>
        {onClose && <IconButton small icon="close" label="Close (Esc)" onClick={onClose} />}
      </header>
      {rows.length > 0 && (
        <dl className={s.rows}>
          {/* A pipeline can have two capacities, one for each part, so a name alone is no key. */}
          {rows.map((r, i) => (
            <div key={`${r.name} ${i}`} className={cx(r.value.length > LONG && s.long)}><dt>{r.name}</dt><dd>{r.value}</dd>{r.detail && <dd className={s.detail}>{r.detail}</dd>}</div>
          ))}
        </dl>
      )}
      <footer className={s.factsFoot}>
        {evidence ? <p><EvidenceLine of={evidence} width={18} />{EVIDENCE[evidence].name}{period && `, ${inSentence(period)}`}</p> : period && <p>{period}</p>}
        {note && <p>{note}</p>}
        {source && <p>Source: {source}</p>}
        {hint && <p className={s.hint}>{hint}</p>}
        {children}
      </footer>
    </>
  );
}
