import { useCallback, useEffect, useRef, useState } from "react";
import type { Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { latestPeriod, useMeta } from "@/app/meta";
import { useParam } from "@/app/params";
import { shownPeriod } from "@/app/periods";
import { useApp } from "@/app/store";
import { readWeights, reported, usable, writeWeights, type Weights } from "./facts";

export type SignalView = Schema<"SignalView">;
export type Detail = Schema<"TightnessDetail">;
export type Board = Schema<"TightnessBoard">;
export interface Market { product: string; region: string }

/** The market and the week that the whole screen is about. Signals are weekly, so a month on screen means its last week. */
export function useSubject() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), asOf = useApp((a) => a.asOf);
  const { data: meta } = useMeta(), latest = latestPeriod(meta, "W"), at = reported(useApp((a) => a.at), latest), week = latest && shownPeriod(at, latest, "W");
  const pickWeek = useCallback((date: string) => useApp.getState().set({ at: date === latest ? null : date, freq: "W" }), [latest]);
  return { product, region, at, asOf, latest, week, pickWeek, key: [product, region, at, asOf].join("|") };
}

/** Whether a view has an answer for the market and the week on screen. The server knows, so nothing asks for what cannot exist. */
export function useCoverage(id: SignalView["id"], { product, region, week }: Market & { week: string | undefined }) {
  const query = useApi("/api/signals/coverage", { product, region }, { timeless: true }), { data } = query;
  const view = data?.product === product && data.region === region ? data.views.find((v) => v.id === id) : undefined, early = !!view && !!week && week < view.start;
  return {
    query, view, ready: !!view?.available && !!week && !early, gap: view && !view.available ? view : null,
    /** The view, when the week on screen is older than the first one it can answer for. */
    early: early ? view : null,
    /** For answers about every market at once, which need the week and not the market. */
    dated: !!view && !!week && !early,
  };
}

/** True while the answer on screen belongs to another market or week, so it is dimmed. */
export const useStale = (query: { isPlaceholderData: boolean }, key: string) => useLabel(query, key) !== key;

/**
 * The weights the user works with. The sliders follow the hand. The server gets the newest set as soon as it has answered
 * for the one before, so the matrix moves along without a queue. The address keeps the set the user stops at.
 */
export function useWeights(busy: boolean) {
  const [saved, save] = useParam("weights", ""), [draft, setDraft] = useState(saved), [sent, setSent] = useState(saved), held = useRef(saved);
  useEffect(() => { if (saved !== held.current) { held.current = saved; setDraft(saved); setSent(saved); } }, [saved]);
  const chosen = readWeights(draft), valid = !chosen || usable(chosen), sentWeights = readWeights(sent);
  useEffect(() => { if (!busy && valid && sent !== draft) setSent(draft); }, [busy, valid, sent, draft]);
  useEffect(() => {
    if (!valid || draft === held.current) return;
    const timer = setTimeout(() => { held.current = draft; save(draft || null); }, 300);
    return () => clearTimeout(timer);
  }, [draft, valid, save]);
  return {
    /** Null while the documented weights apply. */
    chosen, valid,
    /** For requests. A bad set in the address counts as no choice. */
    query: sentWeights && usable(sentWeights) ? sent : undefined,
    set: useCallback((w: Weights | null) => setDraft(w ? writeWeights(w) : ""), []),
  };
}
export type WeightControl = ReturnType<typeof useWeights>;
