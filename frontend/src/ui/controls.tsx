import type { AnchorHTMLAttributes, ButtonHTMLAttributes, KeyboardEvent, ReactNode, Ref } from "react";
import { cx } from "./cx";
import { Icon, type IconName } from "./icons";
import type { Token } from "./colour";
import s from "./controls.module.css";

interface Look {
  /** `quiet` has no border until the pointer is over it. */
  quiet?: boolean;
  small?: boolean;
  icon?: IconName;
}
type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & Look & { ref?: Ref<HTMLButtonElement> };

/** Say what happens: "Run scenario", "Export CSV". */
export function Button({ quiet, small, icon, className, children, ...rest }: ButtonProps) {
  return (
    <button type="button" className={cx(s.button, quiet && s.quiet, small && s.small, className)} {...rest}>
      {icon && <Icon name={icon} size={14} />}{children}
    </button>
  );
}

/** A button without text. The label is read aloud and shown as a tooltip. */
export function IconButton({ label, icon, small, className, ...rest }: Omit<ButtonProps, "children"> & { label: string; icon: IconName }) {
  return (
    <button type="button" aria-label={label} data-tip={label} className={cx(s.button, s.quiet, s.icon, small && s.small, className)} {...rest}>
      <Icon name={icon} size={small ? 14 : 16} />
    </button>
  );
}

/** A link that looks like a button, for downloads and pages. */
export function LinkButton({ quiet, small, icon, className, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & Look) {
  return <a className={cx(s.button, quiet && s.quiet, small && s.small, className)} {...rest}>{icon && <Icon name={icon} size={14} />}{children}</a>;
}

/** A choice inside a sentence. */
export function TextButton({ className, ...rest }: ButtonProps) {
  return <button type="button" className={cx(s.link, className)} {...rest} />;
}

export interface Choice<V extends string> { value: V; label: string; tip?: string; disabled?: boolean }

/** Move between the options of a group with the arrow keys. */
function arrows(e: KeyboardEvent<HTMLElement>, role: string) {
  const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (!step) return;
  const all = [...e.currentTarget.querySelectorAll<HTMLButtonElement>(`[role=${role}]:not(:disabled)`)];
  const next = all[(all.indexOf(e.target as HTMLButtonElement) + step + all.length) % all.length];
  e.preventDefault();
  next?.focus();
  next?.click();
}

/** Two to five short choices, one of them on. */
export function Segmented<V extends string>({ value, options, onChange, label, small }: { value: V; options: Choice<V>[]; onChange: (value: V) => void; label: string; small?: boolean }) {
  return (
    <div role="radiogroup" aria-label={label} className={cx(s.segmented, small && s.small)} onKeyDown={(e) => arrows(e, "radio")}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={o.value === value} tabIndex={o.value === value ? 0 : -1} disabled={o.disabled} data-tip={o.tip}
          className={s.segment} onClick={() => { if (o.value !== value) onChange(o.value); }}>{o.label}</button>
      ))}
    </div>
  );
}

/** Views of the same subject. The caller shows the chosen one. */
export function Tabs<V extends string>({ value, options, onChange, label }: { value: V; options: Choice<V>[]; onChange: (value: V) => void; label: string }) {
  return (
    <div role="tablist" aria-label={label} className={s.tabs} onKeyDown={(e) => arrows(e, "tab")}>
      {options.map((o) => (
        <button key={o.value} type="button" role="tab" aria-selected={o.value === value} tabIndex={o.value === value ? 0 : -1} disabled={o.disabled} data-tip={o.tip}
          className={s.tab} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

export function Checkbox({ checked, onChange, children, disabled }: { checked: boolean; onChange: (checked: boolean) => void; children: ReactNode; disabled?: boolean }) {
  return <label className={s.check}><input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />{children}</label>;
}

export const Kbd = ({ children }: { children: ReactNode }) => <kbd className={s.kbd}>{children}</kbd>;

export type Mark = "line" | "dash" | "band" | "faint" | "square" | "dot" | "ring";
export interface LegendItem { id: string; label: string; colour: Token; mark?: Mark; off?: boolean }

function MarkShape({ mark = "line" }: { mark?: Mark }) {
  if (mark === "band" || mark === "faint" || mark === "square") return <rect x={mark === "square" ? 3 : 0} width={mark === "square" ? 8 : 14} height={8} fill="currentColor" opacity={mark === "band" ? 0.3 : mark === "faint" ? 0.14 : 1} />;
  if (mark === "dot") return <circle cx={7} cy={4} r={3.5} fill="currentColor" />;
  if (mark === "ring") return <circle cx={7} cy={4} r={3} fill="none" stroke="currentColor" strokeWidth={1.5} />;
  return <path d="M0 4h14" fill="none" stroke="currentColor" strokeWidth={2} strokeDasharray={mark === "dash" ? "4 2" : undefined} />;
}

/** What each mark means. With `onToggle`, each item shows or hides its series. */
export function Legend({ items, onToggle }: { items: LegendItem[]; onToggle?: (id: string) => void }) {
  return (
    <div className={s.legend}>
      {items.map((i) => {
        const body = <><svg className={s.mark} viewBox="0 0 14 8" style={{ "--mark": `var(${i.colour})` } as React.CSSProperties} aria-hidden="true"><MarkShape mark={i.mark} /></svg>{i.label}</>;
        return onToggle
          ? <button key={i.id} type="button" className={s.key} aria-pressed={!i.off} onClick={() => onToggle(i.id)}>{body}</button>
          : <span key={i.id} className={s.key}>{body}</span>;
      })}
    </div>
  );
}
