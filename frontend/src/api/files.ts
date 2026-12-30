import { siteFile, SNAPSHOT } from "./snapshot";

/** On the public site the folder is named after what is in it, so a browser can keep the files for good. */
const FOLDER = `${import.meta.env.BASE_URL}geo/${SNAPSHOT ? `${import.meta.env.VITE_GEO}/` : ""}`;

/** The address of a picture of the map. */
export const mapUrl = (path: string): string => FOLDER + path;

/** A file with its whole body. If the connection breaks off halfway, it is fetched once more. */
async function whole(address: string): Promise<[Response, ArrayBuffer]> {
  const body = async (reply: Response): Promise<[Response, ArrayBuffer]> => [reply, await reply.arrayBuffer()];
  return siteFile(address).then(body).catch(async () => body(await fetch(address)));
}

/** A picture itself, for a program that reads its pixels. */
export async function mapPicture(path: string): Promise<Response> {
  if (!SNAPSHOT) return fetch(FOLDER + path);
  const [{ status, headers }, bytes] = await whole(FOLDER + path);
  return new Response(bytes, { status, headers });
}

/**
 * Fetch a file of the map, such as "base/rivers.geojson". The public site stores these files packed, because its hosts do
 * not compress every kind of file. The build script writes them, see `write_geo` in tools/site/build_site.py.
 */
export async function mapFile(path: string): Promise<Response> {
  if (!SNAPSHOT) return fetch(FOLDER + path);
  const [reply, bytes] = await whole(`${FOLDER}${path.split("?", 1)[0]!}.gz`), [a, b] = new Uint8Array(bytes);
  // A host answers for a missing file with an error or with the page itself.
  if (!reply.ok || (reply.headers.get("content-type") ?? "").includes("html")) return new Response(null, { status: 404 });
  // Some hosts unpack such a file on the way. Then it no longer starts as a packed one does.
  return new Response(a === 0x1f && b === 0x8b ? new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip")) : bytes);
}
