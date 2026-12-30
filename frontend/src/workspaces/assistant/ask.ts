import { useQuery } from "@tanstack/react-query";
import { post, type ApiError, type PostBody, type Schema } from "@/api/client";
import { knowsMore, useApi } from "@/api/hooks";
import { SNAPSHOT } from "@/api/snapshot";
import { WORKSPACES } from "@/app/registry";
import { useApp } from "@/app/store";
import { formatUrl, parseUrl } from "@/app/url";
import { atStart, day, month } from "@/ui/format";

export type Answer = Schema<"AssistantAnswer">;
export type Passage = Schema<"AssistantPassage">;
export type Source = Schema<"AssistantSource">;
export type Input = Schema<"AssistantInput">;
export type Choice = Schema<"AssistantChoice">;
export type Previous = Schema<"AssistantPrevious">;
export type Examples = Schema<"AssistantExamples">;

/** The address bar drops a value that is longer than this. */
export const LONGEST = 300;
const PATH = "/api/assistant/ask", PICK = "pick-";

/** Everything that decides an answer, apart from the product, region and dates in the top bar. All of it lives in the address, so a link gives the same answer again. */
export interface Ask {
  question: string;
  /** Buttons pressed so far, by the name of the input. */
  picks: Record<string, string>;
  /** The answer this question follows on from, as the server described it. */
  after: Previous | null;
}

function parsePrevious(text: string | undefined): Previous | null {
  try {
    const x = JSON.parse(text ?? "null") as Partial<Previous> | null;
    return x && typeof x.tool === "string" && x.inputs && typeof x.inputs === "object" ? { tool: x.tool, inputs: x.inputs } : null;
  } catch {
    return null;          // somebody changed the address by hand
  }
}

export function readAsk(params: Record<string, string>): Ask | null {
  const question = params.q?.trim();
  if (!question) return null;
  const picks = Object.fromEntries(Object.entries(params).filter(([k]) => k.startsWith(PICK)).map(([k, v]) => [k.slice(PICK.length).replaceAll("-", "_"), v]));
  return { question, picks, after: parsePrevious(params.after) };
}

export function writeAsk({ question, picks, after }: Ask): Record<string, string> {
  const before = after ? JSON.stringify(after) : "";
  return {
    q: question.trim().slice(0, LONGEST),
    ...Object.fromEntries(Object.entries(picks).map(([k, v]) => [PICK + k.replaceAll("_", "-"), v])),
    ...(before && before.length <= LONGEST && { after: before }),
  };
}

/** Ask the server. The last answer stays on screen while the next one is on its way, unless it knows what nobody could know at the date on screen. */
export function useAnswer(ask: Ask | null) {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf);
  const body = ask && ({ question: ask.question, context: { product, region, at }, previous: ask.after, choices: ask.picks } as PostBody<typeof PATH>);
  return useQuery<Answer, ApiError>({
    queryKey: [PATH, asOf, body],
    queryFn: ({ signal }) => post(`${PATH}${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ""}` as typeof PATH, body!, signal),
    enabled: body !== null,
    placeholderData: (held, by) => (knowsMore(by?.queryKey[1] as string | null | undefined, asOf) ? undefined : held),
  });
}
/** The part of the key that every question shares. */
export const ASKED = [PATH];

/** The example questions, what BARREL can do, and whether a language model is on. None of it depends on a date. */
export const useExamples = () => useApi("/api/assistant/examples", undefined, { timeless: true });

export interface Destination { href: string; label: string; open: () => void }
/** Where a link in an answer leads, or null while that screen is not finished. The point in time stays the same. */
export function destination(to: string): Destination | null {
  const [path = "", search = ""] = to.split("?"), there = parseUrl(path, search), screen = to.startsWith("/") && WORKSPACES.find((w) => w.id === there.workspace);
  if (!screen) return null;
  const { workspace, ...patch } = { ...there, asOf: there.asOf ?? useApp.getState().asOf };
  return { href: formatUrl({ workspace, ...patch }), label: screen.label, open: () => useApp.getState().open(workspace, patch) };
}

/** Inputs that say something. A list that is still empty does not. */
export const inputsOf = (a: Answer): Input[] => a.tool?.inputs.filter((i) => i.text !== "") ?? [];
export const plain = (p: Passage) => p.parts.map((x) => x.text).join("");

/** Where an answer of the server can be read as it is. A calculation with inputs of its own has no address, and the public site has no server. */
export const addressOf = (source: Source | null | undefined): string | undefined => (source?.method === "GET" && !SNAPSHOT ? source.path : undefined);

type Reference = Answer["references"][number];
/** The references of the answer, and the data behind each table and chart that they leave out. A sentence points to them by number. */
export function referencesOf(a: Answer): Reference[] {
  const known = new Set(a.references.map((r) => r.source?.path)), more: Reference[] = [];
  for (const x of [a.table, ...a.charts]) {
    if (!x?.source || known.has(x.source.path)) continue;
    known.add(x.source.path);
    more.push({ label: `${atStart(x.title)} (BARREL)`, source: x.source });
  }
  return [...a.references, ...more];
}

/** The whole answer in words, with its sources, for a note or a message. */
export function asText(a: Answer, home: string): string {
  const list = (title: string, lines: string[]) => (lines.length ? ["", title, ...lines] : []), inputs = inputsOf(a).map((i) => `${i.label}: ${i.text}`);
  const place = (r: Reference) => { const own = addressOf(r.source); return r.url ?? (own ? home + own : ""); };
  return [
    a.question, "", plain(a.headline), ...a.caveats, ...a.evidence.map((e) => plain(e).trim()),
    ...(a.tool ? ["", [`Worked out with: ${a.tool.title}`, ...inputs].join(". ") + "."] : []),
    ...list("Assumptions", a.assumptions.map((x) => `- ${x}`)), ...list("Limits", a.limits.map((x) => `- ${x}`)),
    ...list("References", referencesOf(a).map((r, i) => [`${i + 1}. ${r.label}`, place(r)].filter(Boolean).join(" "))),
    "", dataNote(a),
  ].join("\n");
}

/** Which reports the answer rests on. */
export const dataNote = ({ dataset: d }: Answer) => `Latest data: week ending ${day(d.week)}, month ${month(d.month)}${d.as_of ? `, as published by ${day(d.as_of)}` : ""}`;
