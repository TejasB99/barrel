/** What the page and the engine's worker say to each other, and what `tools/site/engine.py` writes into `engine/manifest.json`. */

/** How far the engine is: bytes that are here, bytes in all, and what happens now, in a few words that can start a sentence. After a fault, `what` says what went wrong. */
export interface EngineState { phase: "off" | "loading" | "ready" | "failed"; loaded: number; total: number; what: string }

/** One question. `body` is JSON. */
export interface Question { id: number; method: string; path: string; query: string; body: string | null }

export type ToWorker =
  /** `isEager`: nobody has asked anything yet, so prepare what the scenario screen asks first. */
  | { kind: "start"; base: string; isEager: boolean }
  | ({ kind: "ask" } & Question);

export type FromWorker =
  | { kind: "state"; state: EngineState }
  /** `heap`: the memory that Python holds, in bytes. It never becomes smaller, so the page starts a new worker when it is large. */
  | { kind: "answer"; id: number; status: number; headers: [string, string][]; body: ArrayBuffer; heap: number }
  /** New figures were published while the page was open. The question that runs must be asked again, in a new worker. */
  | { kind: "outdated" }
  /** The engine cannot go on. `text` is for the reader. */
  | { kind: "fault"; text: string };

/** Some files that travel as one, packed with zstd. A name holds a fingerprint, so its content never changes. */
export interface Parcel { file: string; bytes: number; sha256: string; what: string }

export interface Manifest {
  format: number;
  edition: string;
  dataset: string;
  /** BARREL's folder in the browser's file system. */
  home: string;
  python: { folder: string; info: Record<string, string>; files: Record<string, { bytes: number; sha256: string }> };
  parcels: Record<string, Parcel>;
  /** The parcels that the first question needs, in the order in which they are opened. */
  start: string[];
  /** For `start` in backend/barrel/web.py: files and packages that wait for their parcel, and the paths of every file with endpoints. */
  listing: { files: Record<string, string>; packages: Record<string, string>; routes: Record<string, string[]> };
}

/** The version of the manifest that this program reads. */
export const FORMAT = 1;

/** A fault whose words the reader may see. */
export class Fault extends Error {}

export const WORDS = {
  offline: "The calculation could not load. Check your internet connection, then try again.",
  stalled: "The connection stopped while the calculation was loading. Try again.",
  changed: "BARREL has been updated since you opened this page. Reload the page, then try again.",
  damaged: "A part of the calculation arrived damaged. Try again. If it happens again, reload the page.",
  old: "This browser cannot run BARREL's calculations. Use a current version of Chrome, Edge, Firefox or Safari.",
  memory: "This device has too little free memory for the calculation. Close other tabs or programs, then try again.",
  stopped: "The calculation stopped unexpectedly. BARREL has started it again. Try once more.",
} as const;
