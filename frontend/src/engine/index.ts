/**
 * The engine of the public site: BARREL's own Python in the reader's browser. It answers what `tools/site/answers.py` did not save.
 *
 * `src/api/snapshot.ts` loads this file when somebody needs it. The files of the engine come from `tools/site/engine.py`, and
 * `backend/barrel/web.py` is its Python half.
 */
import { Engine } from "./queue";

export type { EngineState } from "./protocol";

const base = new URL(`${import.meta.env.BASE_URL}engine/`, location.href).href;
const engine = new Engine(base, () => new Worker(new URL("./worker.ts", import.meta.url), { type: "module" }));

/** Answer a request in this browser, as the server would. If the engine cannot, the answer has status 503 and says why. */
export const engineAnswer = (method: string, url: string, body?: unknown, signal?: AbortSignal | null): Promise<Response> => engine.ask(method, url, body, signal);

/** Load the engine now, because the reader opened a screen that will need it. */
export const startEngine = (): void => engine.start();

/** The memory that Python holds, in bytes. For tests. */
export const engineHeap = (): number => engine.heap;

/** Hear how far the engine is. Returns a function that stops this. */
export const watchEngine = (listener: Parameters<Engine["watch"]>[0]): (() => void) => engine.watch(listener);
