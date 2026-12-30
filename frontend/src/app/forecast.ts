import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useVocab, type Offer } from "./meta";
import { periodAt } from "./periods";
import { scenarioGap } from "./scenario";
import { useApp } from "./store";

/**
 * Forecast mode: the date in the top bar, the balance strip and the workbook go on past the last monthly report.
 *
 * The months come from the forward balance. `at` holds the month on screen, as for any other date, so an address with a
 * month ahead can be shared. Endpoints for published figures answer such a date with their latest period, so the other
 * screens keep what was reported, under its own date.
 */
export type Forward = Schema<"ForwardResponse">;
export type ForwardMonth = Forward["months"][number];

export interface ForecastState {
  /** Months after the last report, the nearest first. Empty while they load and where there are none. */
  months: ForwardMonth[];
  /** The month on screen. Null when the reader has gone back to a published one, or when there are no months ahead. */
  month: ForwardMonth | null;
  data: Forward | undefined;
  /** Why the published figures stay on screen, in a few words and in full, and a way out. */
  note?: { brief: string; reason?: string; fix?: Offer; retry?: () => void };
}

/** The month that a date on screen stands for. No date means the month that is running. */
export function monthOf(months: ForwardMonth[], at: string | null): ForwardMonth | null {
  if (at === null) return months.find((m) => (m.lead ?? 0) >= 0) ?? months[0] ?? null;
  const last = months.at(-1);
  return last && at > last.month ? last : (months.find((m) => m.month === periodAt(at, "M")) ?? null);
}

/** The months ahead for a product and region, or null in the other modes. Every screen that asks shares one request. */
export function useForecast({ product, region }: { product: string; region: string }): ForecastState | null {
  const isOn = useApp((a) => a.mode === "forecast"), freq = useApp((a) => a.freq), at = useApp((a) => a.at), vocab = useVocab(), monthly = freq === "M";
  const { data: held, error, refetch } = useApi("/api/forecast/forward-balance", { product, region }, { enabled: isOn && monthly });
  // The last answer stays on screen while the next one loads, and it may be about another product.
  const data = held?.product === product && held.region === region ? held : undefined;
  return useMemo(() => {
    if (!isOn) return null;
    const none = { months: [], month: null, data: undefined };
    if (!monthly) return { ...none, note: { brief: "The forecast balance is by month.", reason: "EIA's weekly report has too few lines for a balance that adds up, so BARREL forecasts the balance by month.", fix: { label: "Show monthly", patch: { freq: "M", at: null } } } };
    if (error) return { ...none, note: { brief: "The forecast did not load.", reason: error.message, retry: () => void refetch() } };
    if (!data) return { ...none, note: { brief: "Working out the forecast" } };
    if (!data.available) return { ...none, note: { brief: "No forecast balance here.", reason: data.reason ?? undefined, fix: scenarioGap(vocab, product, region)?.fix } };
    const months = data.months.filter((m) => m.kind !== "reported");
    return { months, month: monthOf(months, at), data };
  }, [isOn, monthly, data, error, refetch, vocab, product, region, at]);
}
