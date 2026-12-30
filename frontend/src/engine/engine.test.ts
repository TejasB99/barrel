import { describe, expect, it } from "vitest";
import { WORDS, type EngineState, type FromWorker, type ToWorker } from "./protocol";
import { Engine, LARGEST_HEAP, type WorkerLike } from "./queue";

/** A worker that does what the test says. */
class Fake implements WorkerLike {
  onmessage: WorkerLike["onmessage"] = null;
  onerror: WorkerLike["onerror"] = null;
  heard: ToWorker[] = [];
  isGone = false;
  postMessage(message: ToWorker) { this.heard.push(message); }
  terminate() { this.isGone = true; }
  say(message: FromWorker) { this.onmessage?.({ data: message } as MessageEvent<FromWorker>); }
  ready() { this.say({ kind: "state", state: { phase: "ready", loaded: 0, total: 0, what: "" } }); }
  asked() { return this.heard.filter((m) => m.kind === "ask"); }
  answer(text = "{}", heap = 0, status = 200) {
    const last = this.asked().at(-1)!;
    this.say({ kind: "answer", id: last.id, status, headers: [["x-barrel-dataset", "v1"]], body: new TextEncoder().encode(text).buffer as ArrayBuffer, heap });
  }
}

const make = () => {
  const workers: Fake[] = [], engine = new Engine("https://site/engine/", () => { const w = new Fake(); workers.push(w); return w; });
  return { engine, workers, now: () => workers.at(-1)! };
};

describe("the queue of the engine", () => {
  it("starts with the first question and gives the worker one at a time", async () => {
    const { engine, workers, now } = make();
    expect(workers).toHaveLength(0);
    const first = engine.ask("get", "/api/balance?product=JET&region=P1"), second = engine.ask("POST", "/api/scenario/run", { name: "Mine" });
    expect(now().heard).toEqual([{ kind: "start", base: "https://site/engine/", isEager: false }]);
    now().ready();
    expect(now().asked()).toMatchObject([{ method: "GET", path: "/api/balance", query: "product=JET&region=P1", body: null }]);
    now().answer('{"a":1}');
    const reply = await first;
    expect([reply.status, reply.headers.get("X-Barrel-Dataset"), await reply.json()]).toEqual([200, "v1", { a: 1 }]);
    expect(now().asked().at(-1)).toMatchObject({ path: "/api/scenario/run", query: "", body: '{"name":"Mine"}' });
    now().answer('{"error":"No."}', 0, 422);
    expect((await second).status).toBe(422);
    expect(workers).toHaveLength(1);
  });

  it("prepares for the scenario screen only when nobody asked yet", () => {
    const { engine, now } = make();
    engine.start();
    engine.start();
    expect(now().heard).toEqual([{ kind: "start", base: "https://site/engine/", isEager: true }]);
  });

  it("forgets a question that was withdrawn while it waited, and drops the answer of one that runs", async () => {
    const { engine, now } = make(), stopFirst = new AbortController(), stopSecond = new AbortController();
    const first = engine.ask("GET", "/a", undefined, stopFirst.signal), second = engine.ask("GET", "/b", undefined, stopSecond.signal), third = engine.ask("GET", "/c");
    now().ready();
    stopFirst.abort();
    stopSecond.abort();
    await expect(first).rejects.toMatchObject({ name: "AbortError" });
    await expect(second).rejects.toMatchObject({ name: "AbortError" });
    now().answer('"late"');
    expect(now().asked().map((m) => m.path)).toEqual(["/a", "/c"]);
    now().answer('"right"');
    expect(await (await third).json()).toBe("right");
    await expect(engine.ask("GET", "/d", undefined, stopFirst.signal)).rejects.toMatchObject({ name: "AbortError" });
  });

  it("tells everybody who waits when the engine cannot go on, and starts anew with the next question", async () => {
    const { engine, workers, now } = make(), seen: EngineState[] = [];
    engine.watch((s) => seen.push(s));
    const first = engine.ask("GET", "/a"), second = engine.ask("GET", "/b");
    now().ready();
    now().say({ kind: "fault", text: WORDS.memory });
    for (const reply of [await first, await second]) expect([reply.status, await reply.json()]).toEqual([503, { error: WORDS.memory }]);
    expect(seen.at(-1)).toMatchObject({ phase: "failed", what: WORDS.memory });
    expect(workers[0]!.isGone).toBe(true);
    const third = engine.ask("GET", "/c");
    expect(workers).toHaveLength(2);
    now().ready();
    now().answer('"well"');
    expect(await (await third).json()).toBe("well");
  });

  it("says that the browser is too old, or the connection is gone, when the worker does not open", async () => {
    const old = new Engine("https://site/engine/", () => { throw new Error("no module workers"); });
    expect(await (await old.ask("GET", "/a")).json()).toEqual({ error: WORDS.old });
    const { engine, now } = make(), reply = engine.ask("GET", "/a");
    now().onerror?.({} as ErrorEvent);
    expect(await (await reply).json()).toEqual({ error: WORDS.offline });
  });

  it("asks again in a new worker when newer figures came out", async () => {
    const { engine, workers, now } = make(), reply = engine.ask("GET", "/a"), next = engine.ask("GET", "/b");
    now().ready();
    now().say({ kind: "outdated" });
    expect(workers.map((w) => w.isGone)).toEqual([true, false]);
    now().ready();
    expect(now().asked().map((m) => m.path)).toEqual(["/a"]);
    now().answer('"new"');
    expect(await (await reply).json()).toBe("new");
    now().answer('"next"');
    expect(await (await next).json()).toBe("next");
  });

  it("does not ask a withdrawn question again, and does not listen to a worker that was replaced", async () => {
    const { engine, workers, now } = make(), stop = new AbortController(), first = engine.ask("GET", "/a", undefined, stop.signal), second = engine.ask("GET", "/b");
    now().ready();
    stop.abort();
    await expect(first).rejects.toMatchObject({ name: "AbortError" });
    now().say({ kind: "outdated" });
    workers[0]!.say({ kind: "fault", text: WORDS.stopped });
    now().ready();
    expect([workers.length, now().asked().map((m) => m.path)]).toEqual([2, ["/b"]]);
    now().answer('"well"');
    expect(await (await second).json()).toBe("well");
  });

  it("takes a fresh worker when Python has grown large, but not while somebody waits", async () => {
    const { engine, workers, now } = make(), first = engine.ask("GET", "/a"), second = engine.ask("GET", "/b");
    now().ready();
    now().answer("{}", LARGEST_HEAP + 1);
    await first;
    expect(workers).toHaveLength(1);
    now().answer("{}", LARGEST_HEAP + 1);
    await second;
    expect(workers.map((w) => w.isGone)).toEqual([true, false]);
  });
});
