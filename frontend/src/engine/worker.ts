/**
 * The engine's worker: Python in the browser with BARREL's own calculations. It answers one question at a time, in the order in
 * which the page asks. `index.ts` keeps the queue; `backend/barrel/web.py` is the other half of this file.
 *
 * Python and the data of the first questions load at the start. A calculation that opens another file or package stops, and its
 * reply names the parcel. The worker brings the parcel and asks again.
 */
import { Keeper, type Files } from "./keep";
import { bring, gunzipped, Meter, readManifest, tidy } from "./parcels";
import { Fault, WORDS, type EngineState, type FromWorker, type Manifest, type Question, type ToWorker } from "./protocol";

/** The few parts of Pyodide that this file uses. */
interface Proxy { destroy: () => void }
interface Bytes extends Proxy { getBuffer: (type: "u8") => { data: Uint8Array<ArrayBuffer>; release: () => void } }
interface FileSystem { mkdirTree: (path: string) => void; writeFile: (path: string, data: Uint8Array, options?: { canOwn?: boolean }) => void; utime: (path: string, accessed: number, changed: number) => void }
interface Python { FS: FileSystem; _module: { HEAPU8: Uint8Array }; runPython: (code: string) => unknown; toPy: (value: unknown) => Proxy }
interface Reply extends Proxy { head: string; body: Bytes; changed: Proxy & { toJs: (options: object) => Record<string, Uint8Array<ArrayBuffer> | undefined> } }
interface Engine { ask: (method: string, path: string, query: string, body: string | null) => Promise<Reply>; arrived: (parcel: string) => void; keep: (files: Proxy) => void }

const scope = globalThis as unknown as { postMessage: (message: FromWorker, transfer?: Transferable[]) => void; onmessage: ((event: MessageEvent<ToWorker>) => void) | null };
const state = (phase: EngineState["phase"], what: string, loaded = 0, total = 0) => scope.postMessage({ kind: "state", state: { phase, what, loaded, total } });

/** All files of the engine carry one time. A cache in BARREL takes a new time for a new file, and a parcel that arrives brings no new content. */
const TIME = 1_000_000_000_000;

/** After this long the site may hold newer figures than the engine, so look before the next answer. */
const CHECK_MS = 5 * 60_000;

let base = "", manifest: Manifest, python: Python, engine: Engine, open: (packed: Uint8Array) => Bytes, keeper: Keeper, checked = 0;

/** Answers `fetch` for two of Pyodide's files, which it asks for by name: they come packed, checked and from the browser's store. */
function serve(files: Record<string, () => Response>): void {
  const usual = globalThis.fetch.bind(globalThis);
  globalThis.fetch = async (input, init) => {
    const held = files[input instanceof Request ? input.url : String(input)];
    return held ? held() : usual(input, init);
  };
}

/** Write the files of an open parcel where Python looks for them. */
function unpack(packed: Uint8Array): void {
  const proxy = open(packed), view = proxy.getBuffer("u8"), data = view.data.slice();         // a copy outside Python's memory, which would never shrink again
  view.release();
  proxy.destroy();
  const at = 4 + new DataView(data.buffer).getUint32(0, true), folders = new Set<string>();
  let from = at;
  for (const [name, size] of JSON.parse(new TextDecoder().decode(data.subarray(4, at))) as [string, number][]) {
    write(name, data.subarray(from, from + size), folders);
    from += size;
  }
}

function write(name: string, content: Uint8Array, folders: Set<string>): void {
  const folder = name.slice(0, name.lastIndexOf("/"));
  if (!folders.has(folder)) { python.FS.mkdirTree(folder); folders.add(folder); }
  python.FS.writeFile(name, content, { canOwn: true });
  python.FS.utime(name, TIME, TIME);
}

const OPENER = `
def opener():
    from compression import zstd
    return lambda packed: zstd.decompress(packed.to_bytes())
opener()`;

async function start(): Promise<void> {
  state("loading", "Loading the list of parts");
  manifest = await readManifest(base);
  checked = performance.now();
  const { python: core, parcels, home } = manifest, folder = `${core.folder}/`;
  let what = "Python";
  const meter = new Meter((loaded, total) => state("loading", `Loading ${what}`, loaded, total));
  // Everything is asked for at once. Python starts as soon as its own files are here.
  const [wasm, library] = ["pyodide.asm.wasm.gz", "python_stdlib.zip.gz"].map((name) => bring(base, { file: folder + name, ...core.files[name]! }, meter));
  const parts = manifest.start.map((name) => ({ name, data: bring(base, parcels[name]!, meter) }));
  for (const { data } of parts) data.catch(() => undefined);              // the first fault counts, and the others must not go unheard
  keeper = new Keeper();
  const held = await Promise.all([wasm!, library!]);
  serve({
    [`${base}${folder}pyodide.asm.wasm`]: () => new Response(gunzipped(held[0]!), { headers: { "Content-Type": "application/wasm" } }),
    [`${base}${folder}python_stdlib.zip`]: () => new Response(gunzipped(held[1]!)),
  });
  // Pyodide only writes a note to the console when a browser refuses its WebAssembly, and then waits for ever.
  const refused = new Promise<never>((_, fail) => {
    const usual = WebAssembly.instantiateStreaming;
    WebAssembly.instantiateStreaming = (...args) => usual(...args).catch((cause: unknown) => { fail(cause instanceof RangeError ? cause : new Fault(WORDS.old)); throw cause; });
  });
  const { loadPyodide } = (await import(/* @vite-ignore */ `${base}${folder}pyodide.mjs`).catch(() => { throw new Fault(WORDS.offline); })) as { loadPyodide: (options: object) => Promise<Python> };
  python = await Promise.race([refused, loadPyodide({
    indexURL: base + folder, lockFileContents: { info: core.info, packages: {} }, packageBaseUrl: base, stderr: (text: string) => console.debug(text),
    env: { HOME: home, BARREL_DATA_DIR: `${home}/data`, BARREL_EDITION: manifest.edition, BARREL_OFFLINE: "1", PYTHONDONTWRITEBYTECODE: "1" },
  })]);
  open = python.runPython(OPENER) as typeof open;
  for (const { name, data } of parts) {
    what = parcels[name]!.what;
    unpack(await data);
  }
  state("loading", "Getting ready", meter.loaded, meter.total);
  const folders = new Set<string>(), nothing = new Uint8Array(0);
  for (const name of Object.keys(manifest.listing.files)) write(name, nothing, folders);         // an empty file in the place of each one that waits
  python.FS.writeFile(`${home}/listing.json`, new TextEncoder().encode(JSON.stringify(manifest.listing)));
  engine = python.runPython(`import sys\nsys.path.insert(0, "${home}/backend")\nimport barrel\nfrom barrel import web\nweb.start(open("${home}/listing.json", encoding="utf-8").read())`) as Engine;
  void tidy(base, [...Object.keys(core.files).map((name) => folder + name), ...Object.values(parcels).map((p) => p.file)]);
}

/** Whether the site still has what this engine loaded. Without a connection the engine goes on with what it has. */
async function isCurrent(): Promise<boolean> {
  checked = performance.now();
  const now = await readManifest(base).catch((cause: unknown) => { if ((cause as Error).message === WORDS.changed) throw cause; return manifest; });
  return now.python.folder === manifest.python.folder && JSON.stringify(now.parcels) === JSON.stringify(manifest.parcels);
}

/** Bring parcels that a calculation needs. */
async function more(names: string[]): Promise<void> {
  const wanted = names.map((name) => ({ name, parcel: manifest.parcels[name]! })), what = `Loading ${[...new Set(wanted.map((w) => w.parcel.what))].join(", ")}`;
  const meter = new Meter((loaded, total) => state("loading", what, loaded, total));
  for (const { name, data } of wanted.map((w) => ({ name: w.name, data: bring(base, w.parcel, meter) }))) {
    unpack(await data);
    engine.arrived(name);
  }
}

/** The answer to a question, or the news that the site holds newer figures than this engine. */
async function answer(q: Question): Promise<Extract<FromWorker, { kind: "answer" | "outdated" }>> {
  if (performance.now() - checked > CHECK_MS && !(await isCurrent())) return { kind: "outdated" };
  const news = await keeper.news();
  if (news) {
    const files = python.toPy(news);
    engine.keep(files);
    files.destroy();
  }
  for (;;) {
    const reply = await engine.ask(q.method, q.path, q.query, q.body);
    const head = JSON.parse(reply.head) as { status: number; headers: Record<string, string>; needs: string[]; stored: string[] };
    if (head.needs.length) {
      reply.destroy();
      try {
        await more(head.needs);
      } catch (cause) {
        if (!(cause instanceof Fault)) throw cause;
        if (cause.message === WORDS.changed && !(await isCurrent())) return { kind: "outdated" };             // a publication took the old files away
        const body = new TextEncoder().encode(JSON.stringify({ error: cause.message })).buffer as ArrayBuffer;
        return { kind: "answer", id: q.id, status: 503, headers: [["content-type", "application/json"]], body, heap: 0 };        // the engine itself is well
      } finally {
        state("ready", "");
      }
      continue;
    }
    if (head.stored.length) await keeper.store(changed(reply, head.stored));
    const proxy = reply.body, view = proxy.getBuffer("u8"), body = view.data.slice().buffer;
    view.release();
    proxy.destroy();
    reply.destroy();
    if (head.status === 500 && new TextDecoder().decode(body).includes("MemoryError")) throw new Fault(WORDS.memory);
    return { kind: "answer", id: q.id, status: head.status, headers: Object.entries(head.headers), body, heap: python._module.HEAPU8.byteLength };
  }
}

function changed(reply: Reply, names: string[]): Files {
  const proxy = reply.changed, files = proxy.toJs({ dict_converter: Object.fromEntries });
  proxy.destroy();
  return Object.fromEntries(names.map((name) => [name, files[name] ?? null]));
}

/** What the reader may read about a fault. Python's own words are for the console. */
function words(cause: unknown): string {
  if (cause instanceof Fault) return cause.message;
  console.error(cause);
  const text = String((cause as Error)?.message ?? cause);
  return /memory|allocation|RangeError/i.test(`${(cause as Error)?.name} ${text}`) ? WORDS.memory : WORDS.stopped;
}

let isStarted: Promise<void> | null = null;
scope.onmessage = ({ data }) => {
  if (data.kind === "start") {
    base = data.base;
    isStarted = (async () => {
      if (typeof DecompressionStream === "undefined" || typeof WebAssembly === "undefined") throw new Fault(WORDS.old);
      await start();
      if (data.isEager) await answer({ id: 0, method: "GET", path: "/api/scenario/templates", query: "", body: null });
      state("ready", "");
    })();
    isStarted.catch((cause: unknown) => scope.postMessage({ kind: "fault", text: words(cause) }));
  } else {
    void isStarted?.then(() => answer(data)).then((reply) => scope.postMessage(reply, reply.kind === "answer" ? [reply.body] : [])).catch((cause: unknown) => scope.postMessage({ kind: "fault", text: words(cause) }));
  }
};
