import { get } from "@/api/client";
import type { SearchItem, SearchSource } from "@/app/search";
import { useApp } from "@/app/store";
import { loadSections } from "./documents";

const show = (params: Record<string, string>) => () => useApp.getState().open("data", { params });
/** Views that people look for by what they do. */
const VIEWS: SearchItem[] = [
  { id: "coverage", label: "What EIA publishes, and the gaps", hint: "coverage", words: "missing first last period history availability", run: show({ tab: "coverage" }) },
  { id: "checks", label: "Checks of the data", hint: "validation", words: "quality reconciliation residual failed warnings", run: show({ tab: "checks" }) },
  { id: "revisions", label: "Weekly report against the monthly report", hint: "revisions", words: "accuracy error revised bias", run: show({ tab: "revisions" }) },
  { id: "marks", label: "How figures are marked", hint: "R D E F S U", words: "reported derived estimated forecast scenario unavailable n/r n/a legend", run: show({ tab: "methods" }) },
];

/** Every source, and every chapter of the documents. */
export default {
  group: "Data and methods",
  load: async () => {
    const [{ sources, collected }, sections] = await Promise.all([get("/api/data/sources"), loadSections()]);
    return [
      ...VIEWS, ...sources.map((x): SearchItem => ({ id: x.id, label: x.name, hint: "source", words: `${x.publisher ?? ""} licence`, run: show({ source: x.id }) })),
      ...collected.map((x): SearchItem => ({ id: x.id, label: x.name, hint: "facts by hand", words: `${x.holds ?? ""} pages citations`, run: show({ source: `by-hand-${x.id}` }) })),
      ...sections.filter((x) => x.level === 2 || x.level === 3).map((x): SearchItem => ({ id: `${x.doc}/${x.id}`, label: x.text, hint: x.chapter ?? x.title, run: show({ tab: "methods", doc: x.doc, s: x.id }) })),
    ];
  },
} satisfies SearchSource;
