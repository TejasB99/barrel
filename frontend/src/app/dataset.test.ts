import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import { get, post } from "@/api/client";
import { followDataset } from "./dataset";

const OLD = "v20261223T160000Z", NEW = "v20261230T160000Z";
const answer = (version?: string) => new Response(JSON.stringify({ version: version ?? null }), { headers: version ? { "X-Barrel-Dataset": version } : {} });
const settled = () => new Promise((done) => setTimeout(done, 20));

/** Two panels on one screen, and a server that has published `live`. */
function screen() {
  const server = { live: OLD as string | undefined, asked: [] as string[] }, client = new QueryClient(), said: string[] = [];
  vi.stubGlobal("fetch", (url: string) => { server.asked.push(url); return Promise.resolve(answer(server.live)); });
  const panels = (["/api/meta", "/api/balance"] as const).map((path) => {
    const panel = new QueryObserver(client, { queryKey: [path], queryFn: ({ signal }) => get(path, undefined, undefined, signal) as Promise<unknown>, staleTime: Infinity });
    panel.subscribe(() => undefined);
    return panel;
  });
  const stop = followDataset(client, (text) => said.push(text));
  return { server, client, said, stop, shown: () => panels.map((p) => (p.getCurrentResult().data as { version: string }).version) };
}

/** A request sets out while the old dataset is live, a refresh publishes the new one, and only then the old answer arrives. */
async function overtaken(server: { live?: string }, send: () => Promise<unknown>): Promise<string> {
  let arrive = (_: Response) => {};
  const quick = fetch;
  vi.stubGlobal("fetch", () => { vi.stubGlobal("fetch", quick); return new Promise<Response>((done) => { arrive = done; }); });
  const slow = send();
  server.live = NEW;
  await get("/api/regions");
  arrive(answer(OLD));
  return ((await slow) as { version: string }).version;
}

afterEach(() => vi.unstubAllGlobals());

it("reloads every open figure as soon as one answer comes from a newer dataset", async () => {
  const { server, said, stop, shown } = screen();
  await settled();
  expect([shown(), said]).toEqual([[OLD, OLD], []]);

  server.live = NEW;
  await get("/api/regions");                 // the reader opens one more panel
  await settled();
  expect(shown()).toEqual([NEW, NEW]);
  expect(said).toHaveLength(1);
  stop();
});

it("fetches an answer again that set out before the refresh and came in after it", async () => {
  const { server, said, stop } = screen();
  await settled();
  expect([await overtaken(server, () => get("/api/regions")), said.length]).toEqual([NEW, 1]);
  stop();
});

it("does a calculation again in the same case, but stores nothing twice", async () => {
  for (const [signal, version] of [[new AbortController().signal, NEW], [undefined, OLD]] as const) {
    const { server, stop } = screen();
    await settled();
    expect(await overtaken(server, () => post("/api/scenario/run", {} as never, signal))).toBe(version);
    stop();
  }
});

it("forgets the figures of a closed screen, so it cannot open with the old ones", async () => {
  const { server, client, stop } = screen();
  client.setQueryData(["/api/brief"], { version: OLD });
  await settled();
  server.live = NEW;
  await get("/api/regions");
  expect(client.getQueryData(["/api/brief"])).toBeUndefined();
  stop();
});

it("repeats a request once at most, and leaves an answer alone that names no dataset", async () => {
  const { server, said, stop } = screen();
  await settled();
  const asked = async (live?: string) => { const before = server.asked.length; server.live = live; await get("/api/regions"); await settled(); return server.asked.length - before; };
  expect([await asked("v20261216T160000Z"), await asked(), said]).toEqual([2, 1, []]);
  stop();
});
