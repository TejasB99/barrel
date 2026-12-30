import type { components, paths } from "./schema";
import { answerFor, SNAPSHOT, watchSite, type Reply } from "./snapshot";

/** Response models by name, for example `Schema<"BalanceResponse">`. */
export type Schema<K extends keyof components["schemas"]> = components["schemas"][K];

type Ok<T> = T extends { responses: { 200: { content: { "application/json": infer R } } } } ? R : never;
type QueryOf<T> = T extends { parameters: { query?: infer Q } } ? Q : never;
type PathOf<T> = T extends { parameters: { path: infer P } } ? P : never;
type BodyOf<T> = T extends { requestBody: { content: { "application/json": infer B } } } ? B : never;

export type GetPath = { [P in keyof paths]: paths[P] extends { get: unknown } ? P : never }[keyof paths];
export type PostPath = { [P in keyof paths]: paths[P] extends { post: unknown } ? P : never }[keyof paths];
export type GetResult<P extends GetPath> = paths[P] extends { get: infer O } ? Ok<O> : never;
export type GetQuery<P extends GetPath> = paths[P] extends { get: infer O } ? QueryOf<O> : never;
export type GetParams<P extends GetPath> = paths[P] extends { get: infer O } ? PathOf<O> : never;
export type PostResult<P extends PostPath> = paths[P] extends { post: infer O } ? Ok<O> : never;
export type PostBody<P extends PostPath> = paths[P] extends { post: infer O } ? BodyOf<O> : never;
export type PostParams<P extends PostPath> = paths[P] extends { post: infer O } ? PathOf<O> : never;
export type PostQuery<P extends PostPath> = paths[P] extends { post: infer O } ? QueryOf<O> : never;

export type PutPath = { [P in keyof paths]: paths[P] extends { put: { responses: unknown } } ? P : never }[keyof paths];
export type PutResult<P extends PutPath> = paths[P] extends { put: infer O } ? Ok<O> : never;
export type PutBody<P extends PutPath> = paths[P] extends { put: infer O } ? BodyOf<O> : never;
export type PutParams<P extends PutPath> = paths[P] extends { put: infer O } ? PathOf<O> : never;
export type PutQuery<P extends PutPath> = paths[P] extends { put: infer O } ? QueryOf<O> : never;

export type DeletePath = { [P in keyof paths]: paths[P] extends { delete: { responses: unknown } } ? P : never }[keyof paths];
export type DeleteResult<P extends DeletePath> = paths[P] extends { delete: infer O } ? Ok<O> : never;
export type DeleteParams<P extends DeletePath> = paths[P] extends { delete: infer O } ? PathOf<O> : never;

/** A page outside BARREL. */
export interface Page { text: string; url: string }

/** A failed request. `message` is written for the user by the server. `see` is the page that shows what is missing here, if there is one. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly see?: Page | null) {
    super(message);
    this.name = "ApiError";
  }
  /** Nobody answered, as while the server restarts. 502 to 504 come from a program in between. */
  get isAway(): boolean { return this.status === 0 || (this.status >= 502 && this.status <= 504); }
}

/**
 * Whether to read something again after so many failures. A server that did not answer gets two more chances. The answer 422
 * gets one, at once: the server also gives it when two first calls collide inside it, and then the next one works. A request
 * that is really wrong fails again, and its message comes a moment later.
 */
export const isWorthAnother = (failures: number, error: unknown): boolean => error instanceof ApiError && failures < (error.isAway ? 2 : error.status === 422 ? 1 : 0);
/** How long to wait before that, in milliseconds. */
export const pauseBefore = (failures: number, error: unknown): number => (error instanceof ApiError && error.status === 422 ? 150 : Math.min(1000 * 2 ** failures, 30_000));

const AWAY = SNAPSHOT ? "This could not be loaded. Check your internet connection." : "BARREL's server is not responding. Check that start.ps1 is still running.";

let told: ((version: string) => boolean) | undefined;

/**
 * Hear which dataset each answer came from. Saved answers do not say. The listener returns true if the answer is older than
 * what is on screen: BARREL then asks once more. Returns a function that stops this.
 */
export function onDataset(listener: (version: string) => boolean): () => void {
  told = listener;
  // The public site has no server that names a version. It hears of a new publication, and counts them.
  const name = (n: number) => String(n).padStart(6, "0"), stop = SNAPSHOT ? watchSite((n) => void listener(name(n))) : undefined;
  if (SNAPSHOT) listener(name(0));
  return () => { told = undefined; stop?.(); };
}

type Values = Record<string, unknown> | undefined;

export function buildUrl(path: string, query?: Values, params?: Values): string {
  const filled = path.replace(/\{(\w+)\}/g, (_, k: string) => encodeURIComponent(String(params?.[k] ?? "")));
  const search = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) for (const one of [v].flat()) if (one !== undefined && one !== null && one !== "") search.append(k, String(one));
  const text = search.toString();
  return text ? `${filled}?${text}` : filled;
}

async function request<T>(url: string, init?: RequestInit, body?: unknown, again = false): Promise<T> {
  let response: Reply;
  try {
    response = await (SNAPSHOT ? answerFor(init?.method ?? "GET", url, body, init?.signal) : fetch(url, init));
  } catch (cause) {
    if ((cause as Error).name === "AbortError") throw cause;
    throw new ApiError(AWAY, 0);
  }
  // The public site counts its publications, see `onDataset`. There the engine's name for its dataset would look like news.
  const version = SNAPSHOT ? null : response.headers.get("X-Barrel-Dataset"), storesNothing = !init?.method || !!init.signal;       // only a calculation comes with a signal
  if (version && told?.(version) && !again && storesNothing) return request(url, init, body, true);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: string; see?: Page | null } | null;
    const { status } = response, isAway = status >= 502 && status <= 504;
    throw new ApiError(body?.error ?? (isAway ? AWAY : `The server returned an error (${status}).`), status, body?.see);
  }
  try {
    return (await response.json()) as T;
  } catch (cause) {                                                  // a page of a program in between, or half an answer
    if ((cause as Error).name === "AbortError") throw cause;
    throw new ApiError("The server sent something that BARREL cannot read.", response.status);
  }
}

export const get = <P extends GetPath>(path: P, query?: GetQuery<P>, params?: GetParams<P>, signal?: AbortSignal) =>
  request<GetResult<P>>(buildUrl(path, query as Values, params as Values), { signal });

const sent = (method: "POST" | "PUT", body: unknown, signal?: AbortSignal): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });

/**
 * Ask for a calculation. Give the "as of" date in `query` if the answer depends on it, and the `signal` of the query: a calculation
 * that a refresh overtook is then done again. Leave the signal out for a request that stores something, which must run once.
 */
export const post = <P extends PostPath>(path: P, body: PostBody<P>, signal?: AbortSignal, query?: PostQuery<P>, params?: PostParams<P>) =>
  request<PostResult<P>>(buildUrl(path, query as Values, params as Values), sent("POST", body, signal), body);

/** Replace something the user stored. `params` is undefined for a path without a name in it. */
export const put = <P extends PutPath>(path: P, body: PutBody<P>, params: [PutParams<P>] extends [never] ? undefined : PutParams<P>, query?: PutQuery<P>) => request<PutResult<P>>(buildUrl(path, query as Values, params as Values), sent("PUT", body), body);

/** Delete something the user stored. */
export const remove = <P extends DeletePath>(path: P, params: DeleteParams<P>) => request<DeleteResult<P>>(buildUrl(path, undefined, params as Values), { method: "DELETE" });
