import { get } from "@/api/client";
import { parse, sections, type Section } from "./markdown";

/** Which document an address inside another document leads to. A file that is not in this list cannot be opened here. */
const FILES: Record<string, string> = {
  "METHODOLOGY.md": "methodology", "DATA_SOURCES.md": "sources", "DATA_COVERAGE.md": "coverage", "DATA_DICTIONARY.md": "dictionary",
  "MODEL_VALIDATION.md": "validation", "SCENARIO_ASSUMPTIONS.md": "assumptions", "LIMITATIONS.md": "limitations",
};

/** The entry that no document covers in one place: what R, D, E, F, S and U mean. */
export const MARKS = "marks";

export type Target = { kind: "page"; url: string } | { kind: "section"; doc: string; id: string } | null;

/** Where a link in the document `here` leads. Null means that BARREL cannot open it, so it stays plain text. */
export function target(href: string, here: string): Target {
  if (/^https?:\/\//i.test(href)) return { kind: "page", url: href };
  const [, path = "", id = ""] = /^([^#]*)#?(.*)$/.exec(href) ?? [];
  if (!path) return id ? { kind: "section", doc: here, id } : null;
  const doc = FILES[path.replace(/^(\.{1,2}\/|docs\/)+/, "")];
  return doc ? { kind: "section", doc, id } : null;
}

export interface Found extends Section { doc: string; title: string; /** The chapter that a smaller section is in. */ chapter?: string }

/** The sections of one document. Its own list of contents is left out: it repeats every heading and answers nothing. */
export function sectionsOf(doc: { id: string; title: string }, markdown: string): Found[] {
  let chapter = "";
  return sections(parse(markdown)).flatMap((x) => {
    if (x.level < 3) chapter = x.level === 2 ? x.text : "";
    return x.text === CONTENTS ? [] : [{ ...x, doc: doc.id, title: doc.title, ...(x.level > 2 && chapter ? { chapter } : {}) }];
  });
}
export const CONTENTS = "Contents";

/** Every section of every document. The search boxes load this once. */
export async function loadSections(): Promise<Found[]> {
  const list = await get("/api/data/documents");
  return (await Promise.all(list.map(async (d) => sectionsOf(d, (await get("/api/data/documents/{id}", undefined, { id: d.id })).markdown)))).flat();
}

/** Sections that hold every word of the question: first those that name it in the heading, then those that mention it. */
export function find(all: Found[], question: string, most = 80): Found[] {
  const wanted = question.toLowerCase().split(/\s+/).filter(Boolean);
  if (!wanted.length) return [];
  const named = all.filter((x) => wanted.every((w) => x.text.toLowerCase().includes(w))), seen = new Set(named);
  return [...named, ...all.filter((x) => !seen.has(x) && wanted.every((w) => x.text.toLowerCase().includes(w) || x.body.includes(w)))].slice(0, most);
}
