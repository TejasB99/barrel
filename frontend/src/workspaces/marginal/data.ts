import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useRef } from "react";
import { post, type ApiError, type PostBody, type Schema } from "@/api/client";
import { knowsMore, useApi } from "@/api/hooks";
import { today } from "@/app/periods";
import { useApp } from "@/app/store";
import type { Body } from "./ask";

export type Result = Schema<"MarginalResult">;
export type Option = Schema<"MarginalOption">;
export type CostLine = Option["lines"][number];
export type Network = Schema<"NetworkResult">;
export type Flow = Network["flows"][number];
export type NetworkBody = PostBody<"/api/network/optimize">;

/**
 * The day on which the reader decides. A past date on screen counts as well: nobody could buy on that day with prices and
 * movements that were published later. In forecast mode the date can lie ahead. The decision is then still made today.
 */
export const useKnown = () => useApp((a) => { const day = a.asOf ?? a.at; return day !== null && day < today() ? day : null; });

/** Destinations, grades and origins to choose from. */
export function useCatalogue() {
  const known = useKnown();
  return useApi("/api/marginal/options", undefined, { asOf: known ?? undefined, timeless: known === null });
}

export interface Answer<T> {
  query: UseQueryResult<T, ApiError>;
  /** What to show: the present answer, or the last good one to the same question while the server refuses an entry or fails. */
  shown: T | undefined;
  /** What is shown belongs to an earlier question. */
  stale: boolean;
  /** The server's words about an entry that it refuses. */
  refused: ApiError | null;
  /** Something went wrong that may work the next time. */
  failed: ApiError | null;
}

/** `subject` names what the answer is about, such as a product and a month. An old answer never stands in for one about something else. */
function useAnswer<B, T>(path: string, known: string | null, subject: string, body: B | null, ask: (body: B, signal: AbortSignal, asOf: string | undefined) => Promise<T>): Answer<T> {
  const about = `${subject}/${known}`, last = useRef<{ data: T; about: string } | null>(null);
  const query = useQuery<T, ApiError>({
    queryKey: [path, known, body], queryFn: ({ signal }) => ask(body!, signal, known ?? undefined), enabled: body !== null, gcTime: 120_000,
    placeholderData: (held, by) => (knowsMore(by?.queryKey[1] as string | null | undefined, known) ? undefined : held),
  });
  if (query.data && !query.isPlaceholderData) last.current = { data: query.data, about };
  const { error } = query, isRefused = error !== null && error.status >= 400 && error.status < 500, held = error && last.current?.about === about ? last.current.data : undefined;
  return { query, shown: query.data ?? held, stale: query.isPlaceholderData || !!held, refused: isRefused ? error : null, failed: isRefused ? null : error };
}

/** Every way to bring the barrel, for one question. */
export const useSourcing = (body: Body | null) => useAnswer<Body, Result>("/api/marginal/run", useKnown(), `${body?.destination}/${body?.grade}`, body, (b, signal, as_of) => post("/api/marginal/run", b, signal, { as_of }));

/** The cheapest pattern of movements for one month, beside what happened. Here the date on screen names the month and not the day of a decision. */
export const useNetwork = (body: NetworkBody | null) => useAnswer<NetworkBody, Network>("/api/network/optimize", useApp((a) => a.asOf), `${body?.product}/${body?.month}`, body, (b, signal, as_of) => post("/api/network/optimize", b, signal, { as_of }));
