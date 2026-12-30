import { useEffect, useMemo, useRef, type KeyboardEvent } from "react";
import { useVocab } from "@/app/meta";
import { Button, cx, day, Panel, shortDay, usePanelData, type PanelData } from "@/ui";
import { clearLog, inShort, useLog, type Entry } from "./log";
import s from "./assistant.module.css";

const two = (n: number) => String(n).padStart(2, "0");
/** The day and the time in the reader's own time zone, as a spreadsheet reads them: "2026-12-28 14:32". */
const local = (d: Date) => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}`;
/** "14:32" today, and "28 Dec, 14:32" on an earlier day. */
export function clock(iso: string, now = new Date()): string {
  const d = new Date(iso), [date = "", time = ""] = local(d).split(" ");
  return d.toDateString() === now.toDateString() ? time : `${shortDay(date)}, ${time}`;
}

/** Every question asked on this computer, newest first, with its direct answer. Choosing one brings back the whole answer. */
export function Transcript({ open, onOpen }: { open: string | null; onOpen: (entry: Entry) => void }) {
  const entries = useLog((l) => l.entries), list = useRef<HTMLOListElement>(null);
  // A new answer goes on top, so the list goes back there with it. Only the list scrolls: on a phone, the whole screen would jump away from the answer.
  useEffect(() => {
    const box = list.current, row = box?.querySelector("[aria-current]");
    if (!box || !row) return;
    const r = row.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (r.top < b.top) box.scrollTop -= b.top - r.top;
    else if (r.bottom > b.bottom) box.scrollTop += r.bottom - b.bottom;
  }, [open, entries.length]);
  const key = (e: KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!step) return;
    const all = [...e.currentTarget.querySelectorAll("button")];
    e.preventDefault();
    all[Math.max(0, Math.min(all.length - 1, all.indexOf(e.target as HTMLButtonElement) + step))]?.focus();
  };
  return (
    <Panel title="Transcript" note={String(entries.length)} tools={<Button small quiet data-tip="Remove every question from this list. It is kept on this computer only." onClick={clearLog}>Clear</Button>}>
      <File entries={entries} />
      <ol ref={list} className={s.log} onKeyDown={key}>
        {entries.map((e) => (
          <li key={e.id}>
            <button type="button" aria-current={e.id === open || undefined} onClick={() => onOpen(e)}>
              <b>{e.ask.question}</b>
              <span className={cx(e.status !== "answered" && s.faint)}>{inShort(e.answer)}</span>
              <small>{[clock(e.time), e.view.at && `date ${day(e.view.at)}`, e.view.asOf && `as published by ${day(e.view.asOf)}`].filter(Boolean).join(" · ")}</small>
            </button>
          </li>
        ))}
      </ol>
    </Panel>
  );
}

function File({ entries }: { entries: Entry[] }) {
  const { product, region } = useVocab();
  const data = useMemo<PanelData>(() => ({
    name: "Questions and answers",
    columns: ["Asked", "Question", "Answer", "Tool", "Inputs", "Product in the top bar", "Region in the top bar", "Date in the top bar", "As published by", "Data"].map((label) => ({ label })),
    rows: () => entries.map((e) => [local(new Date(e.time)), e.ask.question, e.text, e.tool, e.inputs, product(e.view.product)?.name ?? e.view.product, region(e.view.region)?.name ?? e.view.region, e.view.at ?? "latest", e.view.asOf ?? "", e.data]),
  }), [entries, product, region]);
  usePanelData(entries.length ? data : null, "table");
  return null;
}
