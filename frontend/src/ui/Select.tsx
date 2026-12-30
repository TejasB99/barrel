import { useEffect, useId, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type RefObject } from "react";
import type { Token } from "./colour";
import { cx } from "./cx";
import { Icon } from "./icons";
import { Popover } from "./Popover";
import s from "./choose.module.css";

export interface Option<V extends string = string> {
  value: V;
  label: string;
  /** Shorter text for the closed control. */
  brief?: string;
  /** Options with the same group sit together under its name. Keep them next to each other. */
  group?: string;
  /** A few quiet words on the right, such as "stocks only". */
  hint?: string;
  colour?: Token;
  disabled?: boolean;
  /** Extra words that find this option when the user types. */
  words?: string;
}

const swatch = (colour?: Token) => colour && <span className={s.swatch} style={{ "--swatch": `var(${colour})` } as CSSProperties} />;

/** Keeps track of the highlighted option. The keyboard focus stays on the control that owns the list. */
export function useList<V extends string>(options: Option<V>[], pick: (option: Option<V>) => void, start = 0) {
  const [active, setActive] = useState(start);
  const id = useId();
  const usable = (i: number) => options[i] && !options[i].disabled;
  const move = (from: number, step: number) => {
    for (let i = from; i >= 0 && i < options.length; i += step) if (usable(i)) return setActive(i);
  };
  /** True if the key was used. */
  const onKey = (e: KeyboardEvent): boolean => {
    const last = options.length - 1;
    switch (e.key) {
      case "ArrowDown": move(active >= last ? 0 : active + 1, 1); break;
      case "ArrowUp": move(active <= 0 ? last : active - 1, -1); break;
      case "PageDown": move(Math.min(last, active + 8), -1); break;
      case "PageUp": move(Math.max(0, active - 8), 1); break;
      case "Enter": if (usable(active)) pick(options[active]!); break;
      default: return false;
    }
    e.preventDefault();
    return true;
  };
  return { active: Math.min(active, Math.max(0, options.length - 1)), setActive, onKey, id };
}

/** The open list. Select, Combobox and the global search all use it. */
export function OptionList<V extends string>({ options, active, selected, id, label, onPick, onActive, empty = "Nothing matches." }: {
  options: Option<V>[]; active: number; selected?: V | null; id: string; label: string; onPick: (option: Option<V>) => void; onActive: (index: number) => void; empty?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { box.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" }); }, [active]);
  return (
    <div ref={box} role="listbox" id={id} aria-label={label} className={s.list} onPointerDown={(e) => e.preventDefault()}>
      {options.map((o, i) => (
        <div key={o.value} role="presentation">
          {o.group && o.group !== options[i - 1]?.group && <div className={s.group} role="presentation">{o.group}</div>}
          <div role="option" id={`${id}-${i}`} data-index={i} data-active={i === active} aria-selected={o.value === selected} aria-disabled={o.disabled} className={s.option}
            onPointerMove={() => { if (i !== active && !o.disabled) onActive(i); }} onClick={() => { if (!o.disabled) onPick(o); }}>
            {swatch(o.colour)}<span className={s.text}>{o.label}</span>{o.hint && <span className={s.hint}>{o.hint}</span>}
          </div>
        </div>
      ))}
      {!options.length && <p className={s.none}>{empty}</p>}
    </div>
  );
}

interface SelectProps<V extends string> {
  value: V;
  options: Option<V>[];
  onChange: (value: V) => void;
  /** Read aloud. Not shown unless `prefix` is given too. */
  label: string;
  /** Quiet text before the value, such as "Region". */
  prefix?: string;
  width?: number | string;
  small?: boolean;
  disabled?: boolean;
}

/** Choose one of many. Type a few letters to jump to an option. */
export function Select<V extends string>({ value, options, onChange, label, prefix, width, small, disabled }: SelectProps<V>) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const typed = useRef({ text: "", at: 0 });
  const current = options.find((o) => o.value === value);
  const pick = (o: Option<V>) => { setOpen(false); if (o.value !== value) onChange(o.value); };
  const list = useList(options, pick);
  const show = () => { list.setActive(Math.max(0, options.findIndex((o) => o.value === value))); setOpen(true); };

  const jump = (letter: string) => {
    const t = typed.current, now = Date.now();
    t.text = now - t.at < 700 ? t.text + letter : letter;
    t.at = now;
    const hit = options.findIndex((o) => !o.disabled && o.label.toLowerCase().startsWith(t.text));
    if (hit >= 0) list.setActive(hit);
  };
  const key = (e: KeyboardEvent) => {
    if (!open) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); show(); }
      return;
    }
    if (e.key === "Tab") return setOpen(false);
    if (e.key === "Home" || e.key === "End") { e.preventDefault(); const usable = (o: Option<V>) => !o.disabled; list.setActive(Math.max(0, e.key === "Home" ? options.findIndex(usable) : options.findLastIndex(usable))); return; }
    // A space on its own chooses. In the middle of a typed name it belongs to the name, as in "LA diesel".
    const typing = typed.current.text !== "" && Date.now() - typed.current.at < 700;
    if (e.key === " " && !typing) { e.preventDefault(); const o = options[list.active]; if (o && !o.disabled) pick(o); return; }
    if (list.onKey(e)) return;
    if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); jump(e.key.toLowerCase()); }
  };
  return (
    <>
      <button ref={button} type="button" role="combobox" aria-label={`${label}: ${current?.label ?? "none"}`} aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? list.id : undefined}
        aria-activedescendant={open ? `${list.id}-${list.active}` : undefined} disabled={disabled} className={cx(s.select, small && s.small)} style={{ width }}
        onClick={() => (open ? setOpen(false) : show())} onKeyDown={key}>
        {swatch(current?.colour)}{prefix && <span className={s.prefix}>{prefix}</span>}<span className={s.value}>{current ? (current.brief ?? current.label) : "Choose"}</span><span className={s.arrow}><Icon name="down" size={12} /></span>
      </button>
      {open && (
        <Popover anchor={button} onClose={() => setOpen(false)} style={{ minWidth: button.current?.offsetWidth }}>
          <OptionList options={options} active={list.active} selected={value} id={list.id} label={label} onPick={pick} onActive={list.setActive} />
        </Popover>
      )}
    </>
  );
}

/** Rank options against typed text: every word must appear, and an early match comes first. */
export function filterOptions<V extends string>(options: Option<V>[], query: string): Option<V>[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return options;
  const score = (o: Option<V>) => {
    const label = o.label.toLowerCase(), all = `${label} ${(o.words ?? "").toLowerCase()} ${o.value.toLowerCase()}`;
    if (!words.every((w) => all.includes(w))) return -1;
    return words.reduce((n, w) => n + (label.startsWith(w) ? 3 : label.includes(` ${w}`) || label.includes(`(${w}`) ? 2 : label.includes(w) ? 1 : 0), 0);
  };
  const best = new Map<string, number>(), place = new Map<string, number>();
  const scored = options.map((o, i) => ({ o, i, n: score(o), group: o.group ?? "" })).filter((x) => x.n >= 0);
  for (const { group, i, n } of scored) { best.set(group, Math.max(best.get(group) ?? 0, n)); if (!place.has(group)) place.set(group, i); }
  // Keep groups whole: rank the groups by their best match, then by the order they came in, then the options inside each.
  return scored.sort((a, b) => best.get(b.group)! - best.get(a.group)! || place.get(a.group)! - place.get(b.group)! || b.n - a.n || a.i - b.i).map((x) => x.o);
}

interface ComboboxProps<V extends string> {
  value: V | null;
  options: Option<V>[];
  onChange: (value: V | null) => void;
  label: string;
  placeholder?: string;
  width?: number;
  /** Let the user remove the choice. */
  clearable?: boolean;
  inputRef?: RefObject<HTMLInputElement | null>;
}

/** Choose from a long list by typing part of a name. */
export function Combobox<V extends string>({ value, options, onChange, label, placeholder, width = 200, clearable, inputRef }: ComboboxProps<V>) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const own = useRef<HTMLInputElement>(null), input = inputRef ?? own;
  const current = options.find((o) => o.value === value);
  const found = useMemo(() => filterOptions(options, query), [options, query]);
  const close = () => { setOpen(false); setQuery(""); };
  const pick = (o: Option<V>) => { close(); onChange(o.value); };
  const list = useList(found, pick);
  const show = () => { if (!open) { list.setActive(Math.max(0, options.findIndex((o) => o.value === value))); setOpen(true); } };
  return (
    <div ref={box} className={s.box} style={{ width }} onPointerDown={(e) => { if (e.target !== input.current && !(e.target as Element).closest("button")) { e.preventDefault(); input.current?.focus(); show(); } }}>
      {!open && swatch(current?.colour)}
      <input ref={input} role="combobox" aria-label={label} aria-expanded={open} aria-autocomplete="list" aria-controls={open ? list.id : undefined} aria-activedescendant={open && found.length ? `${list.id}-${list.active}` : undefined}
        autoComplete="off" spellCheck={false} value={open ? query : (current?.label ?? "")} placeholder={open ? (current?.label ?? placeholder) : placeholder}
        onChange={(e) => { setQuery(e.target.value); list.setActive(0); setOpen(true); }} onPointerDown={show} onBlur={close}
        onKeyDown={(e) => { if (!open && ["ArrowDown", "Enter"].includes(e.key)) { e.preventDefault(); show(); } else if (open) list.onKey(e); }} />
      {clearable && value !== null && !open
        ? <button type="button" aria-label={`Clear ${label.toLowerCase()}`} data-tip="Clear" onClick={() => onChange(null)}><Icon name="close" size={12} /></button>
        : <Icon name="down" size={12} />}
      {open && (
        <Popover anchor={box} onClose={close} style={{ minWidth: width }}>
          <OptionList options={found} active={list.active} selected={value} id={list.id} label={label} onPick={pick} onActive={list.setActive} />
        </Popover>
      )}
    </div>
  );
}
