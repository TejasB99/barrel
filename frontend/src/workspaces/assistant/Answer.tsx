import { useMemo } from "react";
import { atStart, Button, day, IconButton, Num, Panel, Select, toast, usePanelData, type DataClass, type PanelData } from "@/ui";
import { asText, inputsOf, plain, referencesOf, type Answer, type Ask, type Input, type Passage } from "./ask";
import { Links } from "./Links";
import { trace } from "./trace";
import s from "./assistant.module.css";

type Figure = Answer["figures"][number];

/** Where each input came from. What the question itself says needs no remark. */
const ORIGIN: Record<Input["origin"], string> = { question: "", choice: "your choice", screen: "from the top bar", previous: "from the question before", default: "by default" };
const ORDER: DataClass[] = ["REPORTED", "DERIVED", "ESTIMATED", "FORECAST", "SCENARIO", "UNAVAILABLE"];
/** Data classes in a fixed order, each one once. */
export const classesOf = (found: (DataClass | null | undefined)[]) => ORDER.filter((c) => found.includes(c));

export const sourceId = (n: number) => `assistant-source-${n}`;
/** Bring one of the numbered references into view, and mark it. */
const showSource = (n: number) => { const el = document.getElementById(sourceId(n)); el?.scrollIntoView({ block: "nearest" }); el?.focus({ preventScroll: true }); };

interface Piece { before: string; figure?: Figure; text: string; after: string }
/** A sentence in pieces that never break apart: a figure keeps the bracket before it and the comma after it. */
export function piecesOf({ parts }: Passage, figures: ReadonlyMap<string, Figure>): Piece[] {
  const out: Piece[] = [], figureOf = (i: number) => figures.get(parts[i]?.figure ?? "");
  let taken = 0;                     // characters that already stand with the figure before them
  parts.forEach((p, i) => {
    const figure = figureOf(i), text = p.text.slice(taken);
    taken = 0;
    if (!figure) { if (text) out.push({ before: "", text, after: "" }); return; }
    const last = out.at(-1), before = last && !last.figure ? /[([“"]*$/.exec(last.text)![0] : "", after = figureOf(i + 1) ? "" : /^[)\]”",.;:]*/.exec(parts[i + 1]?.text ?? "")![0];
    if (before) last!.text = last!.text.slice(0, -before.length);
    taken = after.length;
    out.push({ before, figure, text, after });
  });
  return out;
}

/** A sentence from the server. Its figures open their lineage, and a sentence that was quoted whole points to its source. */
export function Words({ answer, of }: { answer: Answer; of: Passage }) {
  const pieces = useMemo(() => piecesOf(of, new Map(answer.figures.map((f) => [f.id, f]))), [answer, of]), references = referencesOf(answer), at = of.source ? references.findIndex((r) => r.source?.path === of.source!.path) + 1 : 0;
  const mark = at > 0 && <button type="button" className={s.mark} aria-label={`Source ${at}`} data-tip={references[at - 1]!.label} onClick={() => showSource(at)}>{at}</button>;
  return pieces.map(({ before, figure: f, text, after }, i) => {
    const end = mark && i === pieces.length - 1;
    if (f) return <span key={i} className={s.whole}>{before}<Num value={f.value} unit={f.unit} text={text} tip={atStart(f.label)} lineage={trace(answer, f.id)} className={s.figure} />{after}{end && mark}</span>;
    if (!end) return text;
    const words = text.trimEnd(), cut = words.lastIndexOf(" ") + 1;      // the mark never stands alone on a line
    return <span key={i}>{words.slice(0, cut)}<span className={s.whole}>{words.slice(cut)}{mark}</span></span>;
  });
}

interface Props {
  answer: Answer;
  ask: Ask;
  stale: boolean;
  onAsk: (question: string) => void;
  onPick: (input: string, value: string) => void;
  onUndo: (input: string) => void;
}

/** The question, how BARREL read it, the direct sentence, and the sentences behind it. */
export function AnswerPanel({ answer: a, ask, stale, onAsk, onPick, onUndo }: Props) {
  const figures = new Map(a.figures.map((f) => [f.id, f.data_class])), classes = classesOf([a.headline, ...a.evidence].flatMap((e) => e.parts.map((p) => (p.figure ? figures.get(p.figure) : null))));
  const choice = a.choices.find((c) => c.required), refused = a.status === "cannot_answer";
  return (
    <Panel hug title={a.question} classes={classes} note={a.dataset.as_of ? `As published by ${day(a.dataset.as_of)}` : undefined} stale={stale}>
      <Figures answer={a} />
      <Read answer={a} ask={ask} onPick={onPick} onUndo={onUndo} />
      <div className={s.said} aria-live="polite">
        <p className={s.headline}><Words answer={a} of={a.headline} /></p>
        <Caveats answer={a} onPick={onPick} />
        {choice && <div className={s.choices} role="group" aria-label={choice.question}>{choice.options.map((o) => <Button key={o.value} onClick={() => onPick(choice.input, o.value)}>{o.label}</Button>)}</div>}
        {a.evidence.map((e, i) => <p key={i}><Words answer={a} of={e} /></p>)}
        {refused && a.suggestions.length > 0 && <div className={s.instead}><h3>BARREL can answer {a.suggestions.length > 1 ? "these" : "this"}</h3><Links questions={a.suggestions} onAsk={onAsk} /></div>}
      </div>
    </Panel>
  );
}

/** What of the question the answer does not cover. It stands right under the direct sentence, because it changes what that sentence means. */
function Caveats({ answer: a, onPick }: Pick<Props, "answer" | "onPick">) {
  const part = a.choices.find((c) => c.part);
  if (!a.caveats.length) return null;
  return (
    <div className={s.caveat}>
      <p>{a.caveats.join(" ")}</p>
      {part && <div role="group" aria-label={part.question}>{part.options.map((o) => <Button key={o.value} small onClick={() => onPick(part.input, o.value)}>{o.label} instead</Button>)}</div>}
    </div>
  );
}

/** From this many inputs on, those that a question keeps from the one before stand together. The same remark beside each of them would only be noise. */
const TOGETHER = 3;

/** How the question was read: the tool that ran, and each input with its origin. An input with other values is a list to choose from. What nobody asked for, and nobody can choose here, fits on one line. */
function Read({ answer: a, ask, onPick, onUndo }: Pick<Props, "answer" | "ask" | "onPick" | "onUndo">) {
  const inputs = inputsOf(a), others = a.choices.filter((c) => !c.required && !c.part), of = (i: Input) => others.find((c) => c.input === i.name || `${c.input}s` === i.name), loose = others.filter((c) => !inputs.some((i) => of(i) === c));
  if (!a.tool && !a.spelling.length) return null;
  const inOneLine = (some: Input[]) => some.map((i) => `${i.label}: ${i.text}`).join("; "), isQuiet = (i: Input) => i.origin === "default" && !of(i), quiet = inOneLine(inputs.filter(isQuiet));
  const before = inputs.filter((i) => i.origin === "previous" && !of(i)), kept = before.length >= TOGETHER ? before : [];
  const copy = () => { void navigator.clipboard.writeText(asText(a, location.origin)).then(() => toast("Copied the answer with its sources"), () => toast("The browser did not allow copying")); };
  const line = (i: Input) => {
    const c = of(i), text = atStart(i.text), picked = i.name in ask.picks || (c && c.input in ask.picks);
    return (
      <div key={i.name}>
        <dt>{i.label}</dt>
        <dd>{c ? <Select small label={i.label} value="" options={[{ value: "", label: text }, ...c.options]} onChange={(v) => onPick(c.input, v)} /> : text}</dd>
        {picked ? <IconButton small icon="close" label={`Undo your choice: ${text}`} onClick={() => onUndo(c?.input ?? i.name)} /> : ORIGIN[i.origin] && <small>{ORIGIN[i.origin]}</small>}
      </div>
    );
  };
  return (
    <div className={s.read}>
      <dl>
        {a.tool && <div><dt>Tool</dt><dd data-tip={a.tool.about}>{a.tool.title}</dd>{a.chosen_by === "model" && <small>chosen by {a.model.name ?? "the language model"}</small>}</div>}
        {inputs.filter((i) => !isQuiet(i) && !kept.includes(i)).map(line)}
        {loose.map((c) => <div key={c.input}><dt className="sr">{c.question}</dt><dd><Select small label={c.question} value="" options={[{ value: "", label: c.question }, ...c.options]} onChange={(v) => onPick(c.input, v)} /></dd></div>)}
        {a.spelling.map((x) => <div key={x.typed}><dt>Read</dt><dd>“{x.typed}” as “{x.read}”</dd></div>)}
        {kept.length > 0 && <div className={s.kept}><dt>From the question before</dt><dd>{inOneLine(kept)}</dd></div>}
        {quiet && <div className={s.byDefault}><dt>By default</dt><dd data-tip-cut={quiet}>{quiet}</dd></div>}
      </dl>
      {a.status === "answered" && <IconButton small icon="copy" label="Copy the answer with its sources" onClick={copy} />}
    </div>
  );
}

/** Where a figure came from, on one line of a file: a published figure, the figures behind it with the arithmetic, or an address. */
export function originOf(f: Figure): string {
  if (f.ref) return f.ref;
  if (f.working) {
    const refs = f.working.of.filter((x) => x.includes(":"));       // the others are figures of this same file
    return [f.working.text, refs.slice(0, 8).join(", ") + (refs.length > 8 ? ` and ${refs.length - 8} more` : "")].filter(Boolean).join(": ");
  }
  return f.source ? `${f.source.method} ${f.source.path} ${f.source.field ?? ""}`.trim() : "";
}

/** Gives the panel its CSV file: every figure in the answer, with its class and where it came from. */
function Figures({ answer: a }: { answer: Answer }) {
  const data = useMemo<PanelData | null>(() => (a.figures.length ? {
    name: "Figures in this answer",
    columns: [{ label: "Figure" }, { label: "Value" }, { label: "Unit" }, { label: "Data class" }, { label: "Period" }, { label: "Where it came from" }],
    rows: () => [
      ["Answer", plain(a.headline)],
      ...a.figures.map((f) => [f.label, f.value, f.unit, f.data_class.toLowerCase(), f.period ?? "", originOf(f)]),
    ],
  } : null), [a]);
  usePanelData(data, "table");
  return null;
}
