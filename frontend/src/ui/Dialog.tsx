import { useEffect, useId, useRef, type CSSProperties, type ReactNode } from "react";
import { create } from "zustand";
import { useEscape } from "@/app/keys";
import { IconButton, TextButton } from "./controls";
import { cx } from "./cx";
import s from "./float.module.css";

/** A task that needs an answer before anything else. Render it only while it is open. */
export function Dialog({ title, onClose, width, footer, children }: { title: string; onClose: () => void; width?: number; footer?: ReactNode; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null), id = useId();
  useEffect(() => {
    const el = box.current, before = document.activeElement as HTMLElement | null;
    el?.showModal();
    (el?.querySelector<HTMLElement>("[data-body] :is(input, select, textarea):not(:disabled)") ?? el)?.focus();
    return () => { el?.close(); before?.focus?.(); };
  }, []);
  useEscape(true, onClose);
  return (
    <dialog ref={box} tabIndex={-1} className={s.dialog} aria-labelledby={id} style={width ? { "--width": `${width}px` } as CSSProperties : undefined}
      onCancel={(e) => { e.preventDefault(); onClose(); }} onPointerDown={(e) => { if (e.target === box.current) onClose(); }}>
      <header className={s.dialogHead}><h2 id={id}>{title}</h2><IconButton icon="close" label="Close" small onClick={onClose} /></header>
      <div data-body className={s.dialogBody}>{children}</div>
      {footer && <footer className={s.dialogFoot}>{footer}</footer>}
    </dialog>
  );
}

interface Message { id: number; text: string; bad: boolean; action?: Action }
/** What the reader can do about it, such as "Undo". */
interface Action { label: string; run: () => void }
const useMessages = create<{ list: Message[] }>()(() => ({ list: [] }));
let next = 1;

/** Confirm something that has no other visible effect, such as a saved file. Errors stay until they are closed. */
export function toast(text: string, options: { bad?: boolean; action?: Action } = {}): void {
  const id = next++;
  useMessages.setState((m) => ({ list: [...m.list.slice(-3), { id, text, bad: !!options.bad, action: options.action }] }));
  if (!options.bad) setTimeout(() => dismiss(id), options.action ? 9000 : 5000);
}
const dismiss = (id: number) => useMessages.setState((m) => ({ list: m.list.filter((x) => x.id !== id) }));

export function ToastHost() {
  const list = useMessages((m) => m.list);
  return (
    <div className={s.toasts} role="status" aria-live="polite">
      {list.map((m) => <div key={m.id} className={cx(s.toast, m.bad && s.bad)}><p>{m.text}{m.action && <> <TextButton onClick={() => { dismiss(m.id); m.action!.run(); }}>{m.action.label}</TextButton></>}</p><IconButton icon="close" label="Dismiss" small onClick={() => dismiss(m.id)} /></div>)}
    </div>
  );
}
