import { get } from "@/api/client";
import type { SearchSource } from "@/app/search";
import { useApp } from "@/app/store";
import { writeAsk } from "./ask";

/** Every example question, so the search box can ask it from any screen. */
export default {
  group: "Questions",
  load: async () => {
    const { examples, tools } = await get("/api/assistant/examples"), questions = new Set([...examples, ...tools.filter((t) => t.available).flatMap((t) => t.examples)]);
    return [...questions].map((q) => ({ id: q, label: q, words: tools.find((t) => t.examples.includes(q))?.title, run: () => useApp.getState().open("assistant", { params: writeAsk({ question: q, picks: {}, after: null }) }) }));
  },
} satisfies SearchSource;
