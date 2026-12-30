import { afterEach, describe, expect, it, vi } from "vitest";
import { bring, gunzipped, Meter, readManifest, tidy } from "./parcels";
import { WORDS } from "./protocol";

const bytes = (text: string) => new TextEncoder().encode(text) as Uint8Array<ArrayBuffer>;
const digest = await crypto.subtle.digest("SHA-256", bytes("figures"));
const FIGURES = { file: "data.1234.zst", bytes: 7, sha256: Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("") };
const answers = (...replies: (() => Response | Promise<Response>)[]) => {
  const asked: string[] = [];
  vi.stubGlobal("fetch", async (url: string) => { asked.push(url); return (replies.length > 1 ? replies.shift()! : replies[0]!)(); });
  return asked;
};

/** The browser's store, as a list. */
function store() {
  const held = new Map<string, Response>();
  vi.stubGlobal("location", { href: "https://site/barrel/" });
  vi.stubGlobal("caches", { open: async () => ({
    match: async (url: string) => held.get(url)?.clone(), put: async (url: string, reply: Response) => { held.set(url, reply); },
    delete: async (url: string | { url: string }) => held.delete(typeof url === "string" ? url : url.url), keys: async () => [...held.keys()].map((url) => ({ url })),
  }) });
  return held;
}

afterEach(() => vi.unstubAllGlobals());

describe("bringing a file of the engine", () => {
  it("counts its bytes and checks its fingerprint", async () => {
    const seen: number[][] = [], meter = new Meter((loaded, total) => seen.push([loaded, total]));
    answers(() => new Response("figures"));
    expect(new TextDecoder().decode(await bring("https://site/engine/", FIGURES, meter))).toBe("figures");
    expect(seen[0]).toEqual([0, 7]);
    expect(seen.at(-1)).toEqual([7, 7]);
  });

  it("tries once more after a damaged or broken download, and counts no byte twice", async () => {
    const meter = new Meter(() => undefined), asked = answers(() => new Response("figureX"), () => new Response("figures"));
    await bring("https://site/engine/", FIGURES, meter);
    expect([asked.length, meter.loaded, meter.total]).toEqual([2, 7, 7]);
    answers(() => new Response("fig"));
    await expect(bring("https://site/engine/", FIGURES, new Meter(() => undefined))).rejects.toThrow(WORDS.stalled);
    answers(() => Promise.reject(new TypeError("no network")));
    await expect(bring("https://site/engine/", FIGURES, new Meter(() => undefined))).rejects.toThrow(WORDS.offline);
  });

  it("notices that a publication took the file away, whether the host answers with an error or with the page", async () => {
    for (const reply of [() => new Response("gone", { status: 404 }), () => new Response("<!doctype html>", { headers: { "content-type": "text/html" } })]) {
      const asked = answers(reply);
      await expect(bring("https://site/engine/", FIGURES, new Meter(() => undefined))).rejects.toThrow(WORDS.changed);
      expect(asked).toHaveLength(1);
    }
  });

  it("takes a file from the browser's store the second time, but not a damaged one", async () => {
    const held = store(), asked = answers(() => new Response("figures")), take = () => bring("https://site/engine/", FIGURES, new Meter(() => undefined));
    await take();
    await take();
    expect(asked).toHaveLength(1);
    held.set("https://site/engine/data.1234.zst", new Response("figureX"));
    expect(new TextDecoder().decode(await take())).toBe("figures");
    expect(asked).toHaveLength(2);
  });

  it("clears the store of files that are no longer part of the engine", async () => {
    const held = store();
    held.set("https://site/engine/old.zst", new Response("old"));
    held.set("https://site/engine/new.zst", new Response("new"));
    await tidy("https://site/engine/", ["new.zst"]);
    expect([...held.keys()]).toEqual(["https://site/engine/new.zst"]);
  });
});

describe("reading the list of parts", () => {
  const json = { headers: { "content-type": "application/json" } };
  it("refuses the page that a host sends for a missing file, and a list for another version of the program", async () => {
    answers(() => new Response("<!doctype html>", { headers: { "content-type": "text/html" } }));
    await expect(readManifest("https://site/engine/")).rejects.toThrow(WORDS.offline);
    answers(() => new Response('{"format":99}', json));
    await expect(readManifest("https://site/engine/")).rejects.toThrow(WORDS.changed);
    answers(() => new Response('{"format":1,"dataset":"v1"}', json));
    expect((await readManifest("https://site/engine/")).dataset).toBe("v1");
  });
});

it("opens gzip, and leaves alone what a host has opened already", async () => {
  const text = async (data: Uint8Array<ArrayBuffer>) => new Response(gunzipped(data)).text();
  const packed = await new Response(new Blob(["a library"]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer();
  expect(await text(new Uint8Array(packed))).toBe("a library");
  expect(await text(bytes("a library"))).toBe("a library");
});
