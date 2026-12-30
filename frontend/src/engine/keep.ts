/**
 * Keeps what the reader stores: scenarios, the watchlist, imported prices, calls in the replay. It stays in this browser, in its
 * database, and goes nowhere else. For the engine these are the files of `data/user`; here each one is a name and its content.
 * If the browser refuses a database, as in some private windows, the files last until the page closes.
 */
export type Files = Record<string, Uint8Array<ArrayBuffer> | null>;

const DATABASE = "barrel", TABLE = "user", CHANGED = "barrel-user-files";

const asked = <T>(request: IDBRequest<T>) => new Promise<T>((done, fail) => { request.onsuccess = () => done(request.result); request.onerror = () => fail(request.error); });

async function open(): Promise<IDBDatabase> {
  const request = indexedDB.open(DATABASE, 1);
  request.onupgradeneeded = () => request.result.createObjectStore(TABLE);
  return asked(request);
}

/** Every stored file. */
async function everything(): Promise<Files> {
  const db = await open();
  try {
    const table = db.transaction(TABLE).objectStore(TABLE);
    const [names, contents] = await Promise.all([asked(table.getAllKeys()), asked(table.getAll() as IDBRequest<Uint8Array<ArrayBuffer>[]>)]);
    return Object.fromEntries(names.map((name, i) => [String(name), contents[i]!]));
  } finally {
    db.close();
  }
}

/** Store changed files, and take away those that are null. All of them or none. */
async function write(files: Files): Promise<void> {
  const db = await open();
  try {
    const work = db.transaction(TABLE, "readwrite"), table = work.objectStore(TABLE);
    for (const [name, content] of Object.entries(files)) if (content) table.put(content, name); else table.delete(name);
    await new Promise<void>((done, fail) => { work.oncomplete = () => done(); work.onabort = work.onerror = () => fail(work.error); });
  } finally {
    db.close();
  }
}

/** The stored files as the engine last saw them. Another tab may change them, so ask for `news` before each question. */
export class Keeper {
  private seen = new Set<string>();
  private isStale = true;
  private readonly channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(CHANGED);

  constructor() {
    if (this.channel) this.channel.onmessage = () => { this.isStale = true; };
  }

  /** What changed since the last call: new content, or null for a file that is gone. Null if nothing did. */
  async news(): Promise<Files | null> {
    if (!this.isStale) return null;
    this.isStale = false;
    const now = await everything().catch(() => ({}) as Files);
    const files: Files = { ...Object.fromEntries([...this.seen].map((name) => [name, null])), ...now };
    this.seen = new Set(Object.keys(now));
    return Object.keys(files).length ? files : null;
  }

  async store(files: Files): Promise<void> {
    for (const [name, content] of Object.entries(files)) if (content) this.seen.add(name); else this.seen.delete(name);
    await write(files).then(() => this.channel?.postMessage(null)).catch(() => undefined);
  }
}
