import { WORDS, type EngineState, type FromWorker, type Question, type ToWorker } from "./protocol";

/** The part of a `Worker` that the queue uses. A test gives it another one. */
export interface WorkerLike {
  postMessage: (message: ToWorker) => void;
  terminate: () => void;
  onmessage: ((event: MessageEvent<FromWorker>) => void) | null;
  onerror: ((event: ErrorEvent) => void) | null;
}

interface Job extends Question { done: (reply: Response) => void; fail: (cause: unknown) => void; signal: AbortSignal | null; leave: () => void }

/** Python never gives memory back. Above this size, in bytes, a fresh worker takes over as soon as nobody waits. */
export const LARGEST_HEAP = 1_200_000_000;

const refusal = (text: string) => new Response(JSON.stringify({ error: text }), { status: 503, headers: { "Content-Type": "application/json" } });
const aborted = (signal: AbortSignal) => (signal.reason instanceof Error ? signal.reason : new DOMException("The question was withdrawn.", "AbortError"));

/**
 * The questions to the engine, first come, first served. The worker gets one at a time, so a question that the reader withdraws
 * while it waits never runs. One that runs already goes on, because nothing can interrupt Python on a plain web host. Its answer
 * is dropped, and the next question starts when it is done: a second or two at most.
 */
export class Engine {
  private worker: WorkerLike | null = null;
  private waiting: Job[] = [];
  private running: Job | null = null;
  private isReady = false;
  private last = 0;
  /** The memory that Python holds, in bytes, as of the last answer. */
  heap = 0;
  private now: EngineState = { phase: "off", loaded: 0, total: 0, what: "" };
  private readonly listeners = new Set<(state: EngineState) => void>();

  constructor(private readonly base: string, private readonly open: () => WorkerLike) {}

  /** Load the engine, because the reader opened a screen that will need it. */
  start(): void { this.begin(true); }

  /** Hear how far the engine is, now and at each change. Returns a function that stops this. */
  watch(listener: (state: EngineState) => void): () => void {
    this.listeners.add(listener);
    listener(this.now);
    return () => { this.listeners.delete(listener); };
  }

  /** Answer a request as the server would, status and words included. Rejects only if `signal` withdraws it. */
  ask(method: string, url: string, body?: unknown, signal?: AbortSignal | null): Promise<Response> {
    if (signal?.aborted) return Promise.reject(aborted(signal));
    const [path, query = ""] = url.split("?", 2) as [string, string?];
    return new Promise<Response>((done, fail) => {
      const job: Job = { id: ++this.last, method: method.toUpperCase(), path, query, body: body === undefined || body === null ? null : typeof body === "string" ? body : JSON.stringify(body), done, fail, signal: signal ?? null, leave: () => undefined };
      if (signal) {
        const leave = () => { this.waiting = this.waiting.filter((j) => j !== job); fail(aborted(signal)); };
        signal.addEventListener("abort", leave, { once: true });
        job.leave = () => signal.removeEventListener("abort", leave);
      }
      this.waiting.push(job);
      this.begin(false);
      this.next();
    });
  }

  private tell(state: EngineState): void {
    this.now = state;
    this.listeners.forEach((listener) => listener(state));
  }

  private begin(isEager: boolean): void {
    if (this.worker) return;
    this.isReady = false;
    this.tell({ phase: "loading", loaded: 0, total: 0, what: "" });
    let worker: WorkerLike;
    try {
      worker = this.worker = this.open();
    } catch {
      this.fault(WORDS.old);
      return;
    }
    // A worker that was replaced may still have a word on the way. Nobody listens to it any more.
    worker.onmessage = ({ data }) => { if (worker === this.worker) this.hear(data); };
    worker.onerror = (event) => { event.preventDefault?.(); if (worker === this.worker) this.fault(this.isReady ? WORDS.stopped : WORDS.offline); };
    worker.postMessage({ kind: "start", base: this.base, isEager });
  }

  private next(): void {
    if (!this.worker || !this.isReady || this.running || !this.waiting.length) return;
    const { id, method, path, query, body } = (this.running = this.waiting.shift()!);
    this.worker.postMessage({ kind: "ask", id, method, path, query, body });
  }

  private hear(message: FromWorker): void {
    if (message.kind === "fault") this.fault(message.text);
    else if (message.kind === "outdated") {
      if (this.running && !this.running.signal?.aborted) this.waiting.unshift(this.running);
      this.running = null;
      this.replace();
    } else if (message.kind === "state") {
      this.isReady ||= message.state.phase === "ready";
      this.tell(message.state);
      this.next();
    } else {
      const job = this.running;
      this.running = null;
      this.heap = message.heap || this.heap;
      if (job?.id === message.id) {
        job.leave();
        job.done(new Response(message.status === 204 ? null : message.body, { status: message.status, headers: message.headers }));
      }
      if (message.heap > LARGEST_HEAP && !this.waiting.length) this.replace();
      else this.next();
    }
  }

  /** The worker is lost. Everybody who waits hears why, and the next question starts a new one. */
  private fault(text: string): void {
    this.worker?.terminate();
    this.worker = null;
    this.isReady = false;
    const lost = [...(this.running ? [this.running] : []), ...this.waiting];
    this.running = null;
    this.waiting = [];
    this.tell({ phase: "failed", loaded: 0, total: 0, what: text });
    for (const job of lost) { job.leave(); job.done(refusal(text)); }
  }

  /** Change the worker for a fresh one. Most of its files are in the browser's store, so this takes seconds. */
  private replace(): void {
    this.worker?.terminate();
    this.worker = null;
    this.begin(false);
  }
}
