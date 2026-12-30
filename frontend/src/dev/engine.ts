/**
 * The engine of the public site without the rest of the interface. `tools/site/engine_test.py` builds this page beside the folder
 * `engine/` and asks it through `window.engine`.
 */
import { engineAnswer, engineHeap, startEngine, watchEngine, type EngineState } from "@/engine";

const states: (EngineState & { at: number })[] = [], log = document.getElementById("log")!;
watchEngine((state) => {
  states.push({ ...state, at: performance.now() });
  log.textContent = `${state.phase} ${state.what} ${(state.loaded / 1e6).toFixed(1)} of ${(state.total / 1e6).toFixed(1)} MB`;
});

/** Ask, and give back what a test can compare: status, headers, text and how long it took. */
async function ask(method: string, url: string, body?: unknown) {
  const start = performance.now(), reply = await engineAnswer(method, url, body);
  return { status: reply.status, dataset: reply.headers.get("X-Barrel-Dataset"), text: await reply.text(), ms: performance.now() - start };
}

Object.assign(window, { engine: { ask, engineAnswer, engineHeap, startEngine, states } });
