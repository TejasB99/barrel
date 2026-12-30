import { useMemo } from "react";
import { useOpener } from "@/app/useOpener";
import { day, month, Popover } from "@/ui";
import { Icon } from "@/ui/icons";
import type { RuleMap, Source } from "./data";
import s from "./specs.module.css";

/** "current to 2026-12-23" with its date in the style of every other date here. Some documents only name a month. */
export const dated = (text: string) => text.replace(/\b\d{4}-\d\d-\d\d\b/g, day).replace(/\b\d{4}-\d\d\b/g, (m) => month(`${m}-01`));

/** The sources with these ids, in the order of the ids. The first one is the text of the rule itself. */
export const named = (ids: readonly string[], sources: readonly Source[]) => ids.flatMap((id) => sources.find((x) => x.id === id) ?? []);

/** The title of a document, as a link to it. On its own it shows the words that count when the pointer is on it. */
export const DocumentLink = ({ of, quotes }: { of: Source; quotes?: boolean }) => <a className={s.document} href={of.url} target="_blank" rel="noreferrer" data-tip={(quotes && of.quote) || undefined}>{of.title}<Icon name="external" size={11} /></a>;

/** The documents behind a rule: who published each one, where it is, and the words in it that count. */
export function Documents({ ids, sources }: { ids?: readonly string[]; sources: readonly Source[] }) {
  const list = useMemo(() => (ids ? named(ids, sources) : sources), [ids, sources]);
  return (
    <ul className={s.documents}>
      {list.map((x) => (
        <li key={x.id}>
          <span><DocumentLink of={x} /> {x.publisher}{x.date && `, ${dated(x.date)}`}</span>
          {x.quote && <q>{x.quote}</q>}
        </li>
      ))}
    </ul>
  );
}

type Notice = RuleMap["notices"][number];

/** A waiver in force or a new law: one line that opens the whole text. */
export function Notices({ list, sources }: { list: readonly Notice[]; sources: readonly Source[] }) {
  return list.length > 0 && <div className={s.notices}>{list.map((n) => <NoticeLine key={n.id} notice={n} sources={sources} />)}</div>;
}
const KIND: Record<Notice["kind"], string> = { waiver: "Waiver in force", law: "New law", age: "Note" };
function NoticeLine({ notice: n, sources }: { notice: Notice; sources: readonly Source[] }) {
  const box = useOpener(), known = n.source_ids.some((id) => sources.some((x) => x.id === id));
  return (
    <>
      <button type="button" className={s.notice} data-kind={n.kind} {...box.button}><b>{KIND[n.kind]}</b><span data-tip-cut={n.title}>{n.title}</span></button>
      {box.open && (
        <Popover anchor={box.anchor} onClose={box.close} label={n.title} className={s.noticeBox}>
          <h3>{n.title}</h3>
          {n.text.split("\n").filter(Boolean).map((p) => <p key={p}>{p}</p>)}
          {known && <Documents ids={n.source_ids} sources={sources} />}
        </Popover>
      )}
    </>
  );
}
