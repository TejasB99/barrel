import { Fault, FORMAT, WORDS, type Manifest } from "./protocol";

/**
 * Brings files of the engine: from the browser's own store if they were here before, else over the network. Every file has a
 * fingerprint in its name, so a copy is good for ever. The store keeps files longer than the ordinary cache of a browser, which
 * GitHub Pages limits to ten minutes.
 */
const STORE = "barrel-engine";
/** A connection that brings nothing for this long is dead. */
const SILENCE_MS = 45_000;

export interface Item { file: string; bytes: number; sha256: string }

/** Counts the bytes of everything that loads at the moment. */
export class Meter {
  loaded = 0;
  total = 0;
  constructor(private readonly tell: (loaded: number, total: number) => void) {}
  expect(bytes: number): void { this.total += bytes; this.tell(this.loaded, this.total); }
  add(bytes: number): void { this.loaded += bytes; this.tell(this.loaded, this.total); }
}

const openStore = async (): Promise<Cache | null> => { try { return await caches.open(STORE); } catch { return null; } };       // not over plain http, and not in some private windows

async function isRight(data: Uint8Array<ArrayBuffer>, item: Item): Promise<boolean> {
  if (data.byteLength !== item.bytes) return false;
  if (!globalThis.crypto?.subtle) return true;                 // browsers offer it only over https
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
  return Array.from(digest, (b) => b.toString(16).padStart(2, "0")).join("") === item.sha256;
}

async function download(url: string, item: Item, meter: Meter): Promise<Uint8Array<ArrayBuffer>> {
  const stop = new AbortController();
  let timer = setTimeout(() => stop.abort(), SILENCE_MS), got = 0;
  const alive = () => { clearTimeout(timer); timer = setTimeout(() => stop.abort(), SILENCE_MS); };
  try {
    const reply = await fetch(url, { signal: stop.signal });
    // A host answers for a file that is gone with an error, or with the page itself.
    if (!reply.ok || !reply.body || (reply.headers.get("content-type") ?? "").includes("html")) throw new Fault(reply.ok || reply.status === 404 ? WORDS.changed : WORDS.offline);
    const data = new Uint8Array(item.bytes), reader = reply.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      alive();
      if (got + value.byteLength > data.byteLength) throw new Fault(WORDS.damaged);
      data.set(value, got);
      got += value.byteLength;
      meter.add(value.byteLength);
    }
    if (got !== data.byteLength) throw new Fault(WORDS.stalled);
    return data;
  } catch (cause) {
    meter.add(-got);
    throw cause instanceof Fault ? cause : new Fault(stop.signal.aborted ? WORDS.stalled : WORDS.offline);
  } finally {
    clearTimeout(timer);
  }
}

/** One file of the engine, checked against its fingerprint. */
export async function bring(base: string, item: Item, meter: Meter): Promise<Uint8Array<ArrayBuffer>> {
  const url = base + item.file, store = await openStore();
  meter.expect(item.bytes);
  const held = await store?.match(url).catch(() => undefined);
  if (held) {
    const data = new Uint8Array(await held.arrayBuffer());
    if (await isRight(data, item)) { meter.add(data.byteLength); return data; }
    await store?.delete(url).catch(() => false);
  }
  for (let isLast = false; ; isLast = true) {
    try {
      const data = await download(url, item, meter);
      if (!(await isRight(data, item))) { meter.add(-data.byteLength); throw new Fault(WORDS.damaged); }
      await store?.put(url, new Response(data, { headers: { "Content-Type": "application/octet-stream" } })).catch(() => undefined);        // the store may be full
      return data;
    } catch (cause) {
      if (isLast || (cause as Error).message === WORDS.changed) throw cause;
    }
  }
}

/** Take away stored files that the engine of today no longer has. */
export async function tidy(base: string, files: Iterable<string>): Promise<void> {
  const store = await openStore(), current = new Set([...files].map((f) => new URL(base + f, location.href).href));
  for (const request of (await store?.keys().catch(() => [])) ?? []) if (!current.has(request.url)) await store?.delete(request).catch(() => false);
}

/** What the engine consists of today. */
export async function readManifest(base: string): Promise<Manifest> {
  let reply: Response;
  try {
    reply = await fetch(`${base}manifest.json`, { cache: "no-cache" });
  } catch {
    throw new Fault(WORDS.offline);
  }
  if (!reply.ok || !(reply.headers.get("content-type") ?? "").includes("json")) throw new Fault(WORDS.offline);
  const manifest = (await reply.json()) as Manifest;
  if (manifest.format !== FORMAT) throw new Fault(WORDS.changed);
  return manifest;
}

/** Content packed with gzip, open. Some hosts and programs open it on the way, so look at the first bytes. */
export function gunzipped(data: Uint8Array<ArrayBuffer>): ReadableStream<Uint8Array<ArrayBuffer>> {
  const stream = new Blob([data]).stream() as ReadableStream<Uint8Array<ArrayBuffer>>;
  return data[0] === 0x1f && data[1] === 0x8b ? stream.pipeThrough(new DecompressionStream("gzip")) : stream;
}
