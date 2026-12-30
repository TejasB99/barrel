import { create } from "zustand";
import type { Shared } from "@/app/store";
import { dataNote, inputsOf, plain, type Answer, type Ask } from "./ask";

export type View = Pick<Shared, "product" | "region" | "at" | "asOf">;

/** One question in the transcript, with its latest answer and the view it was asked in. */
export interface Entry {
  id: string;
  /** When BARREL last answered it. */
  time: string;
  ask: Ask;
  view: View;
  status: Answer["status"];
  /** The direct sentence. */
  answer: string;
  /** The whole answer in words, for the CSV file. */
  text: string;
  tool: string;
  inputs: string;
  data: string;
}

const KEY = "barrel.assistant.questions", MOST = 50;

/** The first sentence of an answer. The full stop in "St. Louis" or "U.S. Gulf" does not end one. */
export const firstSentence = (text: string) => /^.+?(?<!\b(?:St|No|vs|Inc|Co|[A-Z]))[.?!](?=\s+[A-Z\d])/.exec(text)?.[0] ?? text;

const REFUSED = /^I cannot answer that from the data here\.\s+/;
/**
 * What the transcript shows of an answer: its first sentence, or two if the first one is as short as "Yes." Every refusal starts
 * with the same words, so there it shows the reason.
 */
export function inShort(answer: string): string {
  const text = answer.replace(REFUSED, ""), first = firstSentence(text), rest = text.slice(first.length).trim();
  return first.length < 25 && rest ? `${first} ${firstSentence(rest)}` : first;
}

/** The same words after the same answer are the same question, whatever the product and region in the top bar. */
export const idOf = (ask: Ask) => `${ask.question.toLowerCase().replace(/\s+/g, " ").trim()}|${ask.after ? JSON.stringify(ask.after) : ""}`;

export const entryOf = (ask: Ask, view: View, a: Answer, time: string): Entry => ({
  id: idOf(ask), time, ask, view, status: a.status, answer: plain(a.headline), text: a.text, tool: a.tool?.title ?? "", inputs: inputsOf(a).map((i) => `${i.label}: ${i.text}`).join("; "), data: dataNote(a),
});

/** A new question goes on top. One that is opened again, or asked for another market, keeps its place. */
export function keep(entries: Entry[], entry: Entry, isNew: boolean): Entry[] {
  const at = isNew ? -1 : entries.findIndex((e) => e.id === entry.id);
  return at >= 0 ? entries.with(at, entry) : [entry, ...entries.filter((e) => e.id !== entry.id)].slice(0, MOST);
}

const isEntry = (x: Partial<Entry> | null): x is Entry => !!x && [x.id, x.time, x.answer, x.text, x.tool, x.inputs, x.data, x.ask?.question].every((v) => typeof v === "string") && !!x.view && !!x.ask?.picks;
function load(): Entry[] {
  try {
    const x: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(x) ? (x as Partial<Entry>[]).filter(isEntry).slice(0, MOST) : [];
  } catch {
    return [];            // storage is blocked or damaged: start with an empty list
  }
}

interface Log {
  entries: Entry[];
  /** The question that was open when the reader left this screen. It opens again on the way back. */
  last: Record<string, string> | null;
}
/** Questions asked on this computer. They are kept in the browser and sent nowhere. */
export const useLog = create<Log>()(() => ({ entries: load(), last: null }));

useLog.subscribe((now, old) => {
  if (now.entries === old.entries) return;
  try { localStorage.setItem(KEY, JSON.stringify(now.entries)); } catch { /* storage is blocked: the list lasts until the page closes */ }
});

export const record = (entry: Entry, isNew: boolean) => useLog.setState((l) => ({ entries: keep(l.entries, entry, isNew) }));
export const clearLog = () => useLog.setState({ entries: [] });
