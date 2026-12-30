import { afterEach, describe, expect, it, vi } from "vitest";

const sources = import.meta.glob<string>(["../{app,map,workspaces,charts,ui}/**/*.{ts,tsx}", "!../**/*.test.*"], { query: "?raw", import: "default", eager: true });

it("fetches every file of the map through mapFile or mapUrl", () => {
  // The public site stores these files packed, in a folder whose name changes with them. An address written by hand works on a computer and fails there.
  const direct = Object.entries(sources).filter(([, text]) => /BASE_URL\}geo|fetch\((["'`])\/geo\//.test(text)).map(([path]) => path);
  expect(direct).toEqual([]);
});

describe("a file of the map", () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); });
  const at = async (site: boolean, answer: (address: string) => Response) => {
    const asked: string[] = [];
    vi.stubGlobal("fetch", async (address: string) => { asked.push(address); return answer(address); });
    if (site) { vi.stubEnv("VITE_SNAPSHOT", "1"); vi.stubEnv("VITE_GEO", "ab12"); }
    vi.resetModules();
    return { ...(await import("./files")), asked };
  };
  const text = '{"features":[]}';

  it("comes from the server on a computer, as it is", async () => {
    const { mapFile, mapUrl, asked } = await at(false, () => new Response(text));
    expect(await (await mapFile("hex/level0.bin?v=1")).text()).toBe(text);
    expect([asked, mapUrl("hex/relief.webp")]).toEqual([["/geo/hex/level0.bin?v=1"], "/geo/hex/relief.webp"]);
  });
  it("is unpacked on the public site, also if the host has unpacked it already", async () => {
    const packed = await new Response(new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer();
    for (const body of [packed, text]) {
      const { mapFile, asked } = await at(true, () => new Response(body, { headers: { "content-type": "application/gzip" } }));
      expect(await (await mapFile("base/rivers.geojson?v=1")).text()).toBe(text);
      expect(asked).toEqual(["/geo/ab12/base/rivers.geojson.gz"]);
    }
  });
  it("is the one that the page has sent for already, once", async () => {
    const { mapFile, mapPicture, asked } = await at(true, () => new Response("later")), address = "/geo/ab12/hex/level0.bin.gz";
    vi.stubGlobal("barrelSent", { [address]: Promise.resolve(new Response("early")), "/geo/ab12/hex/heights.webp": Promise.reject(new TypeError("Failed to fetch")) });
    expect([await (await mapFile("hex/level0.bin")).text(), asked]).toEqual(["early", []]);
    expect([await (await mapFile("hex/level0.bin")).text(), asked]).toEqual(["later", [address]]);
    expect(await (await mapPicture("hex/heights.webp")).text()).toBe("later");
  });
  it("is fetched once more when the connection breaks off halfway", async () => {
    let times = 0;
    const broken = () => new Response(new ReadableStream({ start: (c) => c.error(new TypeError("Failed to fetch")) })), { mapFile, mapPicture, asked } = await at(true, () => (times++ % 2 ? new Response(text) : broken()));
    expect(await (await mapFile("base/rivers.geojson")).text()).toBe(text);
    expect(await (await mapPicture("hex/heights.webp")).text()).toBe(text);
    expect(asked).toHaveLength(4);
  });
  it("is missing when the host answers with the first page", async () => {
    const { mapFile } = await at(true, () => new Response("<h1>BARREL</h1>", { headers: { "content-type": "text/html" } }));
    expect((await mapFile("base/none.geojson")).status).toBe(404);
  });
});
