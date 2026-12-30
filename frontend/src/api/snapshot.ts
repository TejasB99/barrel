import { create } from "zustand";

/**
 * The public site has no server. An answer comes from one of two places:
 *
 *  - saved: `tools/site/build_site.py` asked the application for everything that a reader is likely to open, and stored each
 *    answer as a file. The name of the file follows from the request, so no list has to load first.
 *  - engine: the same Python code runs in the reader's browser (`src/engine`). It loads when something was not saved, such as
 *    a scenario with the reader's own figures or a date in the past.
 *
 * What the reader stores, such as a watchlist, stays in the browser. The engine keeps it, so it also answers for it.
 */
export const SNAPSHOT = import.meta.env.VITE_SNAPSHOT === "1";

/** What a caller needs of an answer. A `Response` is one. */
export type Reply = Pick<Response, "ok" | "status" | "json" | "blob"> & { headers: Pick<Headers, "get"> };

/**
 * Fetch a file of the site. The page sends for the first ones itself, before the program is here (`EARLY` in
 * tools/site/build_site.py). Such an answer is taken once. It is an ordinary request and no `<link rel="preload">`: Chromium now
 * and then breaks off a file that a program picks up from there while it is still arriving.
 */
export function siteFile(address: string, init?: RequestInit): Promise<Response> {
  const sent = (globalThis as { barrelSent?: Record<string, Promise<Response>> }).barrelSent, early = sent?.[address];
  if (!early) return fetch(address, init);
  delete sent![address];
  return early.catch(() => fetch(address, init));
}

// The name of a request

/** One spelling for one request: inputs in order, and the keys of a body in order at every level. `request_key` in tools/site/answers.py writes the same. */
export function requestKey(url: string, body?: unknown): string {
  const [path, query = ""] = url.split("?") as [string, string?];
  const search = new URLSearchParams([...new URLSearchParams(query)].sort(([a, x], [b, y]) => (a < b ? -1 : a > b ? 1 : x < y ? -1 : x > y ? 1 : 0))).toString();
  const address = search ? `${path}?${search}` : path;
  return body === undefined ? address : `POST ${address} ${JSON.stringify(inOrder(body))}`;
}

function inOrder(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(inOrder);
  if (value === null || typeof value !== "object") return value;
  return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== undefined).sort(([a], [b]) => (a < b ? -1 : 1)).map(([k, v]) => [k, inOrder(v)]));
}

/** Sixteen characters for a request, the same as `file_name` in tools/site/answers.py. Browsers offer cryptography only over https, so this is a plain calculation. */
export function fileName(key: string): string {
  let a = 0x9e3779b9, b = 0x85ebca6b;
  for (let i = 0; i < key.length; i++) {
    const c = key.charCodeAt(i);
    a = Math.imul(a ^ c, 0xcc9e2d51);
    a ^= a >>> 15;
    b = Math.imul(b ^ c, 0x1b873593);
    b ^= b >>> 13;
  }
  a = Math.imul(a ^ (b >>> 16), 0x85ebca6b);
  b = Math.imul(b ^ (a >>> 13), 0xc2b2ae35);
  const text = (n: number) => (n >>> 0).toString(16).padStart(8, "0");
  return text(a ^ (b >>> 16)) + text(b ^ (a >>> 15));
}

// The state of the site

/** `snapshot/status.json`, the one file that the page reads fresh each time. */
export interface SiteStatus {
  /** Folder with the saved answers. A new name means that a new version of the site is out. */
  saved: string;
  dataset: string;
  /** When new figures last came in. */
  refreshed_at: string;
  /** When somebody last asked EIA and got an answer, new or not. */
  checked_at: string;
  covers: { week: string; month: string };
  failed: { at: string; step: string; reason: string } | null;
  built_at: string;
  commit: string | null;
}

const ROOT = `${import.meta.env.BASE_URL}snapshot/`;
const written = (name: string) => (typeof document === "undefined" ? null : document.querySelector<HTMLMetaElement>(`meta[name="${name}"]`)?.content ?? null);

/** `status` is null until the file is here. `isLost` means that it could not be read, so nobody knows how fresh the figures are. */
export const useSite = create<{ status: SiteStatus | null; isLost: boolean }>()(() => ({ status: null, isLost: false }));

/** The page names the folder it was built with, so the first answers do not wait for the status. */
let folder = written("barrel-saved"), version = 0, asking: Promise<void> | null = null;
const listeners = new Set<(version: number) => void>();

/** Read the status again. If a new version of the site is out, every later answer comes from it. */
export function readStatus(): Promise<void> {
  asking ??= fetch(`${ROOT}status.json`, { cache: "no-store", priority: "low" }).then(async (reply) => {
    if (!reply.ok || !isJson(reply)) throw new Error("There is no status.");
    const status = (await reply.json()) as SiteStatus;
    useSite.setState({ status, isLost: false });
    if (status.saved === folder) return;
    const isNew = folder !== null;
    folder = status.saved;
    names = null;
    if (!isNew) return;
    version += 1;
    listeners.forEach((tell) => tell(version));
  }).catch(() => useSite.setState((s) => ({ ...s, isLost: true }))).finally(() => { asking = null; });
  return asking;
}

const PAUSE_MS = 5 * 60_000;
/** Hear when a new version of the site is out. Returns a function that stops this. */
export function watchSite(listener: (version: number) => void): () => void {
  listeners.add(listener);
  let last = Date.now();
  const look = () => { if (document.visibilityState === "visible" && Date.now() - last > PAUSE_MS - 1000) { last = Date.now(); void readStatus(); } };
  const timer = setInterval(look, PAUSE_MS);
  document.addEventListener("visibilitychange", look);
  void readStatus();
  return () => { listeners.delete(listener); clearInterval(timer); document.removeEventListener("visibilitychange", look); };
}

// Saved answers

const isJson = (reply: Response) => (reply.headers.get("content-type") ?? "").includes("json");
/** The first half of every name in the folder, in order. Null until the list is here, and then nobody waits for it: a file that is missing says so itself. */
let names: Uint32Array | null = null, listing = "";

function readNames(of: string): void {
  if (listing === of) return;
  listing = of;
  fetch(`${ROOT}${of}/saved.bin`, { priority: "low" }).then(async (reply) => {
    if (reply.ok && !(reply.headers.get("content-type") ?? "").includes("html") && folder === of) names = new Uint32Array(await reply.arrayBuffer());
  }).catch(() => { listing = ""; });
}

function isListed(name: string): boolean {
  if (!names) return true;
  const wanted = parseInt(name.slice(0, 8), 16);
  let low = 0, high = names.length - 1;
  while (low <= high) {
    const middle = (low + high) >> 1, here = names[middle]!;
    if (here === wanted) return true;
    if (here < wanted) low = middle + 1; else high = middle - 1;
  }
  return false;
}

/** A saved refusal, such as "EIA does not publish trade for this product", starts like the first, and a saved file, such as a CSV file, like the second. No other answer does. */
const REFUSAL = /^\{"status":(\d{3}),"error":/, FILE = /^\{"file":"[^"]+","type":/;
function replyOf(text: string): Reply {
  const status = Number(REFUSAL.exec(text)?.[1] ?? 200), file = FILE.test(text) ? (JSON.parse(text) as { file: string; type: string; text: string }) : null;
  return {
    ok: status === 200, status, headers: { get: (name) => (file && name.toLowerCase() === "content-disposition" ? `attachment; filename="${file.file}"` : null) },
    json: async () => JSON.parse(text) as unknown, blob: async () => new Blob([file?.text ?? text], { type: file?.type ?? "application/json" }),
  };
}

/** The page carries the answer that every screen waits for. */
const carried = (key: string) => (key === "/api/meta" && version === 0 && typeof document !== "undefined" ? document.getElementById("barrel-meta")?.textContent || null : null);

async function read(from: string, key: string, signal?: AbortSignal | null): Promise<string | null> {
  const name = fileName(key);
  if (!isListed(name)) return null;
  const reply = await siteFile(`${ROOT}${from}/${name}.json`, { signal: signal ?? null });
  // A host answers for a missing file with an error or with the page itself. Neither is JSON.
  return reply.ok && isJson(reply) ? reply.text() : null;
}

/** A screen may name the latest date where another one names none. Both mean the same answer, and it says which date it is for. */
async function readLatest(from: string, key: string, signal?: AbortSignal | null): Promise<string | null> {
  const [, before, at, after] = /^([^{]*[?&])at=(\d{4}-\d{2}-\d{2})(?:&|$)(.*)$/.exec(key) ?? [];
  if (!before || !at) return null;
  const text = await read(from, `${before}${after}`.replace(/[?&]$/, ""), signal);
  return text?.slice(0, 600).includes(`"at":"${at}"`) ? text : null;
}

/** The saved answer, or null if nobody saved it. */
async function savedAnswer(key: string, signal?: AbortSignal | null): Promise<Reply | null> {
  const here = carried(key);
  if (here) return replyOf(here);
  if (!folder) await readStatus();
  const from = folder;
  if (!from) throw new TypeError("The site does not answer.");
  readNames(from);
  const isKnown = isListed(fileName(key)), found = (await read(from, key, signal)) ?? (await readLatest(from, key, signal));
  if (found) return replyOf(found);
  // A publication replaces the folder while the page is open. A file that should be there is then in the next one.
  if (isKnown) await readStatus();
  const next = folder && folder !== from ? await read(folder, key, signal) : null;
  return next === null ? null : replyOf(next);
}

// The engine

/** How far the engine is: bytes that are here, bytes in all, and what loads now, in a few words. */
export interface EngineState { phase: "off" | "loading" | "ready" | "failed"; loaded: number; total: number; what: string }
interface Engine {
  engineAnswer: (method: string, url: string, body: unknown, signal?: AbortSignal | null) => Promise<Reply>;
  startEngine: () => void;
  watchEngine: (listener: (state: EngineState) => void) => () => void;
}

/** What the top bar says about the engine. */
export const useEngine = create<EngineState>()(() => ({ phase: "off", loaded: 0, total: 0, what: "" }));

const [load] = SNAPSHOT ? Object.values(import.meta.glob<Engine>("../engine/index.ts")) : [];
let engine: Promise<Engine> | null = null;
function openEngine(): Promise<Engine> | null {
  if (!load) return null;
  engine ??= load().then((e) => { e.watchEngine((state) => useEngine.setState(state)); return e; });
  engine.catch(() => { engine = null; });         // its file did not arrive. The next question tries again
  return engine;
}

/** Load the engine now, because the screen that opens will need it. A reader who asked the browser to save data starts it with the first question instead. */
export function startEngine(): void {
  if (!(navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData) void openEngine()?.then((e) => e.startEngine()).catch(() => undefined);
}

// What the reader stores

/** Which saved answers no longer hold once the reader has stored something: the address that stores it, and the addresses that read it. */
const OWN: { id: string; stores: RegExp; reads: RegExp }[] = [
  { id: "watchlist", stores: /^\/api\/watchlist$/, reads: /^\/api\/(watchlist|brief)$/ },
  { id: "scenarios", stores: /^\/api\/scenario\/saved/, reads: /^\/api\/scenario\/saved/ },
  { id: "prices", stores: /^\/api\/prices\/imports?(\/|$)/, reads: /^\/api\/(prices|marginal)\// },
  { id: "calls", stores: /^\/api\/replay\/decisions/, reads: /^\/api\/replay\/decisions/ },
];
const OWN_KEY = "barrel.own";
const own = new Set<string>((() => { try { return JSON.parse(localStorage.getItem(OWN_KEY) ?? "[]") as string[]; } catch { return []; } })());
const noteOwn = (path: string) => {
  const hit = OWN.find((o) => o.stores.test(path));
  if (!hit || own.has(hit.id)) return;
  own.add(hit.id);
  try { localStorage.setItem(OWN_KEY, JSON.stringify([...own])); } catch { /* storage is blocked: the note lasts until the page closes */ }
};
const isOwn = (path: string) => OWN.some((o) => own.has(o.id) && o.reads.test(path));

/**
 * What the engine said about the reader's own things, kept in the browser until they or the figures change. Without this,
 * every visit of somebody with a watchlist would begin with loading the engine. Browsers offer this store only over https.
 */
const KEPT = "barrel-own-";
async function withKept<T>(use: (store: Cache) => Promise<T>): Promise<T | null> {
  try { return await use(await caches.open(KEPT + folder)); } catch { return null; }
}
const forget = async (but = ""): Promise<void> => { try { for (const name of await caches.keys()) if (name.startsWith(KEPT) && name !== but) await caches.delete(name); } catch { /* there is no store */ } };

// Everything together

const NOT_SAVED = "This copy of BARREL holds saved answers only, and this view is not one of them. The full application on a computer can show it.";

/** Where each answer came from. tools/site/visit.py reads it: a screen that opens should not have to wait for the engine. */
function note(key: string, from: "saved" | "engine" | "nowhere"): void {
  if (navigator.webdriver) ((window as Window & { barrelAsked?: [string, string][] }).barrelAsked ??= []).push([key, from]);
}

/** Answer a request as the server would: from the saved files if they have it, else from the engine. */
export async function answerFor(method: string, url: string, body?: unknown, signal?: AbortSignal | null): Promise<Reply> {
  const path = url.split("?", 1)[0]!, reads = method === "GET" || (method === "POST" && !OWN.some((o) => o.stores.test(path)));
  const key = reads ? requestKey(url, body) : `${method} ${url}`, isMine = reads && isOwn(path);
  if (reads) {
    if (isMine && !folder) await readStatus();
    const found = isMine ? await withKept(async (store) => { const held = await store.match(`/${fileName(key)}`); return held ? replyOf(await held.text()) : null; }) : await savedAnswer(key, signal);
    if (found) { note(key, "saved"); return found; }
  }
  const e = await openEngine();
  note(key, e ? "engine" : "nowhere");
  if (!e) return replyOf(`{"status":404,"error":${JSON.stringify(NOT_SAVED)}}`);
  const reply = await e.engineAnswer(method, url, body, signal);
  if (!reply.ok) return reply;
  if (isMine) {
    const text = await (await reply.blob()).text();
    await withKept((store) => store.put(`/${fileName(key)}`, new Response(text)));
    void forget(KEPT + folder);
    return replyOf(text);
  }
  if (!reads && !(body as { check_only?: boolean } | undefined)?.check_only) { noteOwn(path); await forget(); }
  return reply;
}
