import { useMutation, useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useRef } from "react";
import { useApp } from "@/app/store";
import { get, post, type ApiError, type GetParams, type GetPath, type GetQuery, type GetResult, type PostBody, type PostPath, type PostResult } from "./client";

interface Options<P extends GetPath> {
  params?: GetParams<P>;
  enabled?: boolean;
  /** Leave out the shared "as of" date, for data that does not depend on it. */
  timeless?: boolean;
  /** Read the answer as published by this date, instead of by the shared one. */
  asOf?: string;
  /** The answer holds names that do not change with time, so the old one may stay when the "as of" date moves back. */
  names?: boolean;
}

/** Whether an answer holds figures that were not public yet on an "as of" date. */
export const knowsMore = (held: string | null | undefined, asOf: string | null | undefined): boolean => !!asOf && (!held || held.slice(0, 10) > asOf);

/**
 * Read an endpoint. The shared point-in-time date is added for you, and the previous answer stays on screen while a
 * new one loads. When the reader goes back in time it goes at once, because it knows what nobody could know then.
 */
export function useApi<P extends GetPath>(path: P, query?: Omit<GetQuery<P> & object, "as_of">, options: Options<P> = {}): UseQueryResult<GetResult<P>, ApiError> {
  const shared = useApp((s) => s.asOf), asOf = options.timeless ? null : options.asOf ?? shared;
  const full = { ...query, ...(asOf ? { as_of: asOf } : {}) } as GetQuery<P>;
  return useQuery<GetResult<P>, ApiError>({
    queryKey: [path, options.params ?? null, full],
    queryFn: ({ signal }) => get(path, full, options.params, signal),
    enabled: options.enabled ?? true,
    placeholderData: (held, by) => (!options.names && knowsMore((by?.queryKey[2] as { as_of?: string } | undefined)?.as_of, asOf) ? undefined : held),
  });
}

/**
 * The label that belongs to the answer on screen. While a new product or region loads, the old answer stays
 * visible, so it must keep its old label: `const shown = useLabel(query, product)`.
 */
export function useLabel<T>(query: { isPlaceholderData: boolean }, label: T): T {
  const held = useRef(label);
  if (!query.isPlaceholderData) held.current = label;
  return held.current;
}

/** Run a calculation on the server, such as a scenario. */
export function useRun<P extends PostPath>(path: P) {
  return useMutation<PostResult<P>, ApiError, PostBody<P>>({ mutationFn: (body) => post(path, body) });
}
