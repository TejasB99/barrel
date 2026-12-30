import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import type { ApiError, Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useParam } from "@/app/params";
import { cx, ErrorNote, Panel, Skeleton, SplitPane } from "@/ui";
import { Icon } from "@/ui/icons";
import { Article } from "./Article";
import { DataMarks } from "./DataMarks";
import { CONTENTS, find, loadSections, MARKS, type Found } from "./documents";
import { headings, parse, type Block, type Heading } from "./markdown";
import s from "./methods.module.css";

/** How far under the upper edge a heading may be and still count as the one being read. */
const READING = 60;

/** The panel already names the document. */
const withoutTitle = (all: Block[]) => (all[0]?.kind === "heading" && all[0].level === 1 ? all.slice(1) : all);

/** The project's own documents: definitions, formulas, limits. The list on the left follows the text on the right. */
export function Methods() {
  const list = useApi("/api/data/documents", undefined, { timeless: true }), [doc, setDoc] = useParam("doc", MARKS), [section, setSection] = useParam("s", "");
  const isMarks = doc === MARKS, query = useApi("/api/data/documents/{id}", undefined, { params: { id: doc }, timeless: true, enabled: !isMarks });
  const text = query.data && !query.isPlaceholderData && !isMarks ? query.data : undefined, blocks = useMemo(() => withoutTitle(text ? parse(text.markdown) : []), [text]);
  const contents = useMemo(() => headings(blocks).filter((h) => h.level > 1 && h.level < 4 && h.text !== CONTENTS), [blocks]);
  const page = useRef<HTMLDivElement>(null), [reading, setReading] = useState("");

  const show = useCallback((id: string) => {
    const at = id && page.current?.querySelector<HTMLElement>(`[data-heading="${CSS.escape(id)}"]`);
    if (at) { page.current!.scrollTop = at.offsetTop + 1; at.focus({ preventScroll: true }); } else if (page.current) page.current.scrollTop = 0;
    setReading(id);
  }, []);
  // The address names a section. Go there once its document is on screen.
  useLayoutEffect(() => { if (text || isMarks) show(section); }, [text, isMarks]);
  const open = useCallback((to: { doc: string; id: string }) => {
    setSection(to.id || null);
    if (to.doc === doc) show(to.id); else setDoc(to.doc);
  }, [doc, show, setDoc, setSection]);

  const follow = () => {
    const el = page.current;
    if (!el) return;
    let now = "";
    for (const h of el.querySelectorAll<HTMLElement>("[data-heading]")) { if (h.offsetTop > el.scrollTop + READING) break; now = h.dataset.heading!; }
    if (el.scrollTop + el.clientHeight < el.scrollHeight - 2 || !now) setReading(now);
  };
  const titleOf = useCallback((id: string) => list.data?.find((d) => d.id === id)?.title, [list.data]), title = isMarks ? "How figures are marked" : (titleOf(doc) ?? "Document");
  return (
    <SplitPane id="data-methods" initial={0.19} min={[230, 480]}>
      <Panel title="Documents">
        <Guide list={list} doc={doc} contents={contents} reading={reading || section} onOpen={open} />
      </Panel>
      <Panel title={title} footer={isMarks ? undefined : "This text comes with BARREL and describes the version that you use."}>
        <div className={s.page} ref={page} onScroll={follow} tabIndex={0} role="document" aria-label={title}>
          {isMarks ? <DataMarks /> : query.error ? <ErrorNote error={query.error} title="This document could not be opened" onRetry={() => void query.refetch()} /> : text ? <Article blocks={blocks} doc={doc} onOpen={open} titleOf={titleOf} /> : <Skeleton rows={14} />}
        </div>
      </Panel>
    </SplitPane>
  );
}

interface GuideProps { list: Pick<UseQueryResult<Schema<"DocumentInfo">[], ApiError>, "data" | "error" | "refetch">; doc: string; contents: Heading[]; reading: string; onOpen: (to: { doc: string; id: string }) => void }

function Guide({ list, doc, contents, reading, onOpen }: GuideProps) {
  const [question, setQuestion] = useState(""), [asked, setAsked] = useState(false), all = useQuery({ queryKey: ["search", "Sections"], queryFn: loadSections, enabled: asked, staleTime: Infinity });
  const found = useMemo(() => find(all.data ?? [], question), [all.data, question]), isSearching = question.trim() !== "", nav = useRef<HTMLElement>(null);
  // Chapters show their sections only while one of them is being read.
  const chapters = useMemo(() => { let chapter = ""; return contents.map((h) => { if (h.level === 2) chapter = h.id; return { ...h, chapter }; }); }, [contents]);
  const current = chapters.find((h) => h.id === reading)?.chapter;
  useEffect(() => { nav.current?.querySelector("[aria-current=location]")?.scrollIntoView({ block: "nearest" }); }, [reading, chapters]);
  const key = (e: KeyboardEvent) => {
    if (e.key === "Enter" && found[0]) { e.preventDefault(); onOpen(found[0]); }
    else if (e.key === "Escape" && question) { e.preventDefault(); setQuestion(""); }
  };
  return (
    <div className={s.guide}>
      <label className={s.find}><Icon name="search" size={14} /><input type="search" aria-label="Find a section in the documents" placeholder="Find a section" value={question} spellCheck={false} onFocus={() => setAsked(true)} onChange={(e) => setQuestion(e.target.value)} onKeyDown={key} /></label>
      {isSearching ? (
        <nav className={s.list} aria-label="Sections found">
          {all.isPending ? <Skeleton rows={6} /> : all.error ? <ErrorNote inline title="The documents could not be searched" error={all.error} onRetry={() => void all.refetch()} /> : !found.length ? <p className={s.none}>{`No section holds "${question.trim()}".`}</p> : found.map((f) => <Hit key={`${f.doc}#${f.id}`} found={f} onOpen={onOpen} />)}
        </nav>
      ) : (
        <>
          <ul className={s.documents} aria-label="Documents">
            {[{ id: MARKS, title: "How figures are marked" }, ...(list.data ?? [])].map((d) => <li key={d.id}><button type="button" aria-current={d.id === doc ? "page" : undefined} onClick={() => onOpen({ doc: d.id, id: "" })}>{d.title}</button></li>)}
          </ul>
          {list.error && <ErrorNote inline title="The list of documents could not be loaded" error={list.error} onRetry={() => void list.refetch()} />}
          {chapters.length > 0 && (
            <nav className={s.list} aria-label="Contents" ref={nav}>
              {chapters.filter((h) => h.level === 2 || h.chapter === current).map((h) => (
                <button key={h.id} type="button" className={cx(h.level === 3 && s.under)} aria-current={h.id === reading ? "location" : undefined} onClick={() => onOpen({ doc, id: h.id })}>{h.text}</button>
              ))}
            </nav>
          )}
        </>
      )}
    </div>
  );
}

const Hit = ({ found, onOpen }: { found: Found; onOpen: GuideProps["onOpen"] }) => <button type="button" onClick={() => onOpen(found)}>{found.text}<small>{found.chapter ? `${found.title}, ${found.chapter}` : found.title}</small></button>;
