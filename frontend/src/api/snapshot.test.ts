import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import cases from "../../../tools/site/names.json";
import { fileName, requestKey } from "./snapshot";

describe("the name of a request", () => {
  // backend/tests/test_site.py reads the same file, so the builder and the interface can never disagree.
  it.each(cases)("is the same as in the builder: $url", ({ url, body, key, name }) => {
    expect(requestKey(url, body)).toBe(key);
    expect(fileName(key)).toBe(name);
  });
  it("orders the keys of a body at every level and leaves lists alone", () => {
    expect(requestKey("/api/scenario/run", { b: [2, 1], a: { y: 1, x: null, z: undefined } })).toBe('POST /api/scenario/run {"a":{"x":null,"y":1},"b":[2,1]}');
  });
});

/** A site with a few files, and an engine that says what it was asked. */
async function site(files: Record<string, unknown>, saved = "v1-aaaa") {
  const host = { files, saved, asked: [] as string[] }, asked: string[] = [];
  const reply = (body: BodyInit, type: string) => new Response(body, { headers: { "content-type": type } });
  vi.stubGlobal("fetch", async (address: string) => {
    host.asked.push(address);
    if (address.endsWith("status.json")) return reply(JSON.stringify({ saved: host.saved }), "application/json");
    const [folder, file = ""] = address.replace("/snapshot/", "").split("/"), key = Object.keys(host.files).find((k) => `${fileName(k)}.json` === file);
    if (folder !== host.saved) return reply("<h1>first screen</h1>", "text/html");          // Cloudflare shows the first page for a file that is not there
    if (file === "saved.bin") return reply(new Uint32Array(Object.keys(host.files).map((k) => parseInt(fileName(k).slice(0, 8), 16)).sort((a, b) => a - b)).buffer, "application/octet-stream");
    return key ? reply(JSON.stringify(host.files[key]), "application/json") : reply("<h1>first screen</h1>", "text/html");
  });
  vi.stubEnv("VITE_SNAPSHOT", "1");
  vi.resetModules();
  vi.doMock("../engine/index.ts", () => ({
    engineAnswer: async (method: string, url: string) => { asked.push(`${method} ${url}`); return new Response('{"by":"engine"}', { headers: { "content-type": "application/json", "x-barrel-dataset": "v20261230T001625Z" } }); },
    startEngine: () => undefined, watchEngine: () => () => undefined,
  }));
  return { ...(await import("./snapshot")), host, asked };
}

describe("an answer on the public site", () => {
  beforeEach(() => vi.stubGlobal("localStorage", (() => { const kept = new Map<string, string>(); return { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => kept.set(k, v) }; })()));
  afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.doUnmock("../engine/index.ts"); });

  it("comes from the saved file, and from the engine if nobody saved it", async () => {
    const { answerFor, asked } = await site({ "/api/regions?product=JET": { by: "file" } });
    expect(await (await answerFor("GET", "/api/regions?product=JET")).json()).toEqual({ by: "file" });
    expect(await (await answerFor("GET", "/api/regions?product=CRUDE")).json()).toEqual({ by: "engine" });
    expect(asked).toEqual(["GET /api/regions?product=CRUDE"]);
  });
  it("keeps the status and the words of a saved refusal", async () => {
    const { answerFor } = await site({ "/api/flows/trade?product=RBOB": { status: 422, error: "No trade by country.", see: { text: "EIA", url: "https://www.eia.gov" } } });
    const refusal = await answerFor("GET", "/api/flows/trade?product=RBOB");
    expect([refusal.ok, refusal.status]).toEqual([false, 422]);
    expect(await refusal.json()).toMatchObject({ error: "No trade by country.", see: { text: "EIA" } });
  });
  it("gives a saved file its name and its text", async () => {
    const { answerFor } = await site({ "/api/balance/export.csv?region=P1": { file: "barrel_p1.csv", type: "text/csv", text: "a,b\n1,2\n" } });
    const file = await answerFor("GET", "/api/balance/export.csv?region=P1");
    expect(file.headers.get("Content-Disposition")).toContain('filename="barrel_p1.csv"');
    expect(await (await file.blob()).text()).toBe("a,b\n1,2\n");
  });
  it("takes the latest answer for a request that names the latest date, and no other", async () => {
    const { answerFor, asked } = await site({ "/api/balance?freq=M&region=P1": { region: "P1", at: "2026-09-30" } });
    expect(await (await answerFor("GET", "/api/balance?region=P1&freq=M&at=2026-09-30")).json()).toMatchObject({ at: "2026-09-30" });
    expect(await (await answerFor("GET", "/api/balance?region=P1&freq=M&at=2026-08-31")).json()).toEqual({ by: "engine" });
    expect(asked).toEqual(["GET /api/balance?region=P1&freq=M&at=2026-08-31"]);
  });
  it("finds the new folder when the site is published again while the page is open", async () => {
    const { answerFor, watchSite, host } = await site({ "/api/brief": { week: 1 } });
    vi.stubGlobal("document", { visibilityState: "visible", addEventListener: () => undefined, removeEventListener: () => undefined, querySelector: () => null, getElementById: () => null });
    const news: number[] = [], stop = watchSite((n) => news.push(n));
    expect(await (await answerFor("GET", "/api/brief")).json()).toEqual({ week: 1 });
    Object.assign(host, { saved: "v2-bbbb", files: { "/api/brief": { week: 2 } } });
    expect(await (await answerFor("GET", "/api/brief")).json()).toEqual({ week: 2 });
    expect(news).toEqual([1]);
    stop();
  });
  it("does not take the name that the engine gives its dataset for news", async () => {
    await site({});
    vi.stubGlobal("document", { visibilityState: "visible", addEventListener: () => undefined, removeEventListener: () => undefined, querySelector: () => null, getElementById: () => null });
    const { get, onDataset } = await import("./client"), heard: string[] = [], stop = onDataset((name) => { heard.push(name); return false; });
    expect(await get("/api/brief")).toEqual({ by: "engine" });
    expect(heard).toEqual(["000000"]);
    stop();
  });
  it("asks the engine for the watchlist once the reader has changed it", async () => {
    const { answerFor, asked } = await site({ "/api/watchlist": { by: "file" }, "/api/regions": { by: "file" } });
    expect(await (await answerFor("GET", "/api/watchlist")).json()).toEqual({ by: "file" });
    await answerFor("PUT", "/api/watchlist", { ids: [] });
    expect(await (await answerFor("GET", "/api/watchlist")).json()).toEqual({ by: "engine" });
    expect(await (await answerFor("GET", "/api/regions")).json()).toEqual({ by: "file" });
    expect(asked).toEqual(["PUT /api/watchlist", "GET /api/watchlist"]);
  });
  it("keeps the engine's answer about the reader's own things until they change", async () => {
    const stores = new Map<string, Map<string, string>>();
    const open = async (name: string) => {
      const store = stores.get(name) ?? new Map<string, string>();
      stores.set(name, store);
      return { match: async (k: string) => (store.has(k) ? new Response(store.get(k)) : undefined), put: async (k: string, r: Response) => void store.set(k, await r.text()) };
    };
    vi.stubGlobal("caches", { open, keys: async () => [...stores.keys()], delete: async (name: string) => stores.delete(name) });
    const { answerFor, asked } = await site({ "/api/watchlist": { by: "file" } });
    await answerFor("PUT", "/api/watchlist", { ids: ["a"] });
    for (let visit = 0; visit < 3; visit++) expect(await (await answerFor("GET", "/api/watchlist")).json()).toEqual({ by: "engine" });
    expect(asked).toEqual(["PUT /api/watchlist", "GET /api/watchlist"]);
    await answerFor("PUT", "/api/watchlist", { ids: ["b"] });
    await answerFor("GET", "/api/watchlist");
    expect(asked.slice(2)).toEqual(["PUT /api/watchlist", "GET /api/watchlist"]);
  });
});
