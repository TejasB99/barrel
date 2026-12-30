/** For tests only: answers `fetch` from the project's own `data` folder, so tests check the files that readers get. */

interface Disk { readFileSync(path: string): Uint8Array<ArrayBuffer>; existsSync(path: string): boolean }

// The interface has no types for Node, because nothing else in it runs there.
const node = "node:fs";
const disk = (await import(/* @vite-ignore */ node)) as Disk;

/** Vitest starts in `frontend/`. */
const DATA = "../data/";

export function serveData() {
  globalThis.fetch = (async (address: string | URL | Request) => {
    const path = DATA + String(address).replace(/^.*\/?geo\//, "geo/").replace(/\?.*$/, "");
    return disk.existsSync(path) ? new Response(disk.readFileSync(path)) : new Response("", { status: 404 });
  }) as typeof fetch;
}

/** A file from `data/`, or null when it is not there. */
export function readData<T>(path: string): T | null {
  return disk.existsSync(DATA + path) ? (JSON.parse(new TextDecoder().decode(disk.readFileSync(DATA + path))) as T) : null;
}

/** The dates in a text, such as "January 2020" or "2023". */
export const datesIn = (text: string): string[] => text.match(/(?:[A-Z][a-z]+ )?\b20\d\d\b/g) ?? [];

/**
 * The dates that the list of sources gives as the edition of these map files. Cards hold the edition as text, so tests compare
 * the two. When a refresh of the map files brings a newer edition, they name each card that still shows the old one.
 */
export function editionsOf(...ids: string[]): string[] {
  const { layers } = readData<{ layers: { id: string; sources: { vintage: string }[] }[] }>("geo/manifest.json")!;
  return layers.filter(({ id }) => ids.includes(id)).flatMap(({ sources }) => sources.flatMap(({ vintage }) => datesIn(vintage)));
}
