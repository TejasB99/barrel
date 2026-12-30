import type { Delivery } from "./data";

/**
 * What a layer adds to the reason at the top of the answer. The layer that decides repeats that reason word for word, and
 * the reader has just read it. Empty if the layer says nothing else.
 */
export const beyond = (text: string, reason: string) => text.replace(reason, "").replace(/\s+/g, " ").trim();

type Pipeline = Delivery["pipelines"][number];
/** Several pipelines often say the same about a blend. They share one line, in the order of the server. */
export function together(list: readonly Pick<Pipeline, "name" | "answer" | "text">[]) {
  const out: { names: string[]; answer: Pipeline["answer"]; text: string }[] = [];
  for (const { name, answer, text } of list) {
    const same = out.find((x) => x.answer === answer && x.text === text);
    if (same) same.names.push(name); else out.push({ names: [name], answer, text });
  }
  return out;
}

/** A text that starts with the name of who it is about, such as "Wolverine's tariff lists no grades", without that name: it stands in front already. */
export const afterName = (text: string, name: string) => (text.startsWith(name) ? text.slice(name.length) : ` ${text}`);

/** The steps of the chain where the answer is another one than at the step on screen. */
export const elsewhereInChain = (chain: Delivery["chain"], answer: Delivery["answer"]) => chain.filter((x) => x.answer !== answer);
