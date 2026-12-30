import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useLabel } from "@/api/hooks";
import { useArbitrage, usePriceDay } from "./data";
import { missing, requestOf, UNITS, type UnitKey } from "./deal";
import { useTariffs } from "./tariffs";
import type { Sheet } from "./useSheet";

export type Pipes = ReturnType<typeof useWorked>["pipes"];
export interface Question {
  board: Schema<"PriceBoardResponse"> | undefined;
  /** The board belongs to another day until its answer arrives. */
  waiting: boolean;
  sheet: Sheet; unit: UnitKey; from: string; to: string;
}

/** What the server makes of the worksheet on screen. The sheet and the notes above it both ask, and share one request. */
export function useWorked({ board, waiting: early, sheet, unit, from, to }: Question) {
  // Only the list knows if a pipeline has a tariff for these prices, so the question waits for it. A pipeline without one is left out, and its line says so.
  const { pipe } = sheet.deal, tariffs = useTariffs(from, to), settled = !tariffs.isPending && !tariffs.isPlaceholderData, waiting = early || (!!pipe && !settled);
  const trip = pipe ? tariffs.data?.tariffs.find((t) => t.route === pipe) : undefined, unknown = !!pipe && !trip, deal = useMemo(() => (unknown ? { ...sheet.deal, pipe: undefined } : sheet.deal), [sheet.deal, unknown]);
  // The newest day with prices, if the date on screen is a weekend, a holiday or later than the data.
  const at = usePriceDay(), date = at && board && !early && board.at < at ? board.at : at, need = missing(deal, from, to);
  const body = useMemo(() => (waiting ? null : requestOf(deal, from, to, UNITS[unit], date)), [deal, from, to, unit, date, waiting]);
  const query = useArbitrage(body), shown = useLabel(query, `${from}/${to}`);

  // What the costs need does not depend on the sale price. While that one is missing, ask with the purchase price in its place and use only the parts that stay true.
  const half = useMemo(() => (need === "destination" && !waiting ? requestOf({ ...deal, forward: undefined, destination: deal.origin }, from, from, UNITS[unit], date) : null), [need, waiting, deal, from, unit, date]);
  const other = useArbitrage(half), known = useLabel(other, from);

  return {
    need, query,
    /** The filed tariffs to choose from, the one in use, and whether the list belongs to these prices. */
    pipes: { list: tariffs, trip, settled },
    /** Without a price to work from there is no answer, and the last one belongs to another question. */
    answer: need || query.error || shown !== `${from}/${to}` ? undefined : query.data,
    /** The answer without a sale price: the purchase price, storage, interest and the sale price that covers the costs. */
    partly: half && !other.error && known === from ? other.data : undefined,
    /** What is wrong with the costs, found before there is a sale price. */
    trouble: half ? other.error : null, retry: () => void other.refetch(),
    stale: waiting || (need ? other : query).isPlaceholderData,
  };
}
