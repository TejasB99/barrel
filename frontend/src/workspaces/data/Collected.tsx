import { useMemo, useState } from "react";
import { day, num, TextButton, usePanelData } from "@/ui";
import { Icon } from "@/ui/icons";
import { RESALE, ROLES, tidy, type Collected as Facts } from "./facts";
import { Dot, Fact, Out } from "./parts";
import s from "./sources.module.css";

type Page = Facts["pages"][number];
const FIRST = 14;

/** Facts that come from single pages and not from a file, such as filed tariffs and events: what they are for, and every page behind them. */
export function Collected({ facts: x }: { facts: Facts }) {
  const [answer, , meaning] = RESALE[x.public ?? ""] ?? RESALE.unknown!;
  usePanelData(useMemo(() => ({
    name: `Pages behind: ${x.name}`, columns: ["Publisher", "Page", "Address", "Published", "Read on"].map((label) => ({ label })), rows: () => x.pages.map((p) => [p.publisher, p.title, p.url, p.published, p.accessed]),
  }), [x]), "table");
  return (
    <>
      <section>
        <p className={s.standing}><Dot mark="none" />{num(x.pages.length, "", 0)} public pages of {num(x.publishers, "", 0)} publisher{x.publishers === 1 ? "" : "s"}</p>
        {x.read_on && <p>Read on {day(x.read_on)}.</p>}
        <p className={s.faint}>{ROLES.collected.about}</p>
      </section>
      <section><h3>Used for</h3><ul>{x.used_for.map((t) => <li key={t}>{t}</li>)}</ul></section>
      {x.holds && <section><h3>What it holds</h3><p>{x.holds}.</p></section>}
      <section>
        <h3>Terms</h3>
        <dl>
          <Fact name="Resale">{answer}.{x.public !== "yes" && ` ${meaning}`}</Fact>
          <Fact name="Reason">{x.terms}</Fact>
        </dl>
      </section>
      <Pages key={x.id} all={x.pages} />
    </>
  );
}

/** The pages under the names of their publishers. A long list starts short and can be searched. */
function Pages({ all }: { all: Page[] }) {
  const [isOpen, setOpen] = useState(false), [question, setQuestion] = useState(""), wanted = question.toLowerCase().split(/\s+/).filter(Boolean), isLong = all.length > FIRST;
  const found = wanted.length ? all.filter((p) => { const text = `${p.publisher} ${p.title} ${p.url}`.toLowerCase(); return wanted.every((w) => text.includes(w)); }) : all, shown = isOpen || wanted.length ? found : found.slice(0, FIRST);
  const groups = new Map<string, Page[]>();
  for (const p of shown) groups.set(p.publisher, [...(groups.get(p.publisher) ?? []), p]);
  return (
    <section className={s.pages}>
      <h3>Pages</h3>
      {isLong && <label className={s.find}><Icon name="search" size={14} /><input type="search" aria-label="Find a page" placeholder="Find a page or a publisher" value={question} spellCheck={false} onChange={(e) => setQuestion(e.target.value)} /></label>}
      {!found.length && <p>{`No page holds "${question.trim()}".`}</p>}
      {[...groups].map(([publisher, pages]) => (
        <div key={publisher}>
          <h4>{publisher}</h4>
          <ul>{pages.map((p) => <li key={p.url}><Out href={p.url}>{p.title}</Out>{p.published && <small> {tidy(p.published)}</small>}</li>)}</ul>
        </div>
      ))}
      {isLong && !wanted.length && <TextButton onClick={() => setOpen(!isOpen)}>{isOpen ? "Show fewer pages" : `Show all ${num(all.length, "", 0)} pages`}</TextButton>}
    </section>
  );
}
