import type { Schema } from "../../api/client";
import { day, delta, withUnit } from "../../ui/format";
import type { Sign } from "../conditions/model";
import { project } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import type { Card } from "../engine/types";

/**
 * Places where barrels trade, with the public spot price of each and its gap to the Gulf Coast. The server decides which
 * price fits which place. Most have none, and then the map says so: it never lends a place the price of another in silence.
 */
export type Hub = Schema<"MapHub">;
export type HubsOf = Schema<"MapHubs">;
type Price = Hub["prices"][number];

/** Sage: no product, no signal and no other site has it. A place without a price is drawn small and darker. */
export const HUB_INK = "#a9c9a4", QUIET_INK = "#6d8370";

const KINDS: Record<Hub["kind"], string> = { physical_hub: "Market hub", assessment_location: "Price location", storage_hub: "Storage hub", infrastructure: "Junction of pipelines" };

/** "New York Harbor", "Houston": the place alone, as the market says it. */
export const placeName = (name: string) => name.replace(/ \([^)]*\)|, [A-Z]{2}$/g, "");
/** "ULSD" from "ULSD, New York Harbor": the grade without the place that it stands at anyway. */
const gradeOf = ({ name }: Price) => name.split(", ")[0]!;
/** The price that is quoted for this very place, if there is one. */
export const ownPrice = ({ prices }: Hub) => prices.find((p) => p.fit === "hub");

const FITS: Record<Price["fit"], string | null> = { hub: null, region: "The price of a wider area that holds this place.", nearest: "The price of another market, the nearest one that has any." };

/** EIA shows a price here that the public edition may not pass on. That is another thing than having none. */
const NOT_HERE = "not in this edition";

export function hubCard(hub: Hub, { source, kinds, missing }: Pick<HubsOf, "source" | "kinds" | "missing">): Card {
  const { name, kind, about, price_basis: basis, place_note: place, prices, source_url: url } = hub, rows: Card["rows"] = [], [first] = prices;
  for (const p of prices) {
    const { price: { value, unit }, change, gap } = p, step = change === null ? null : `${delta(change, unit)} on the trading day before.`;
    rows.push({ name: p.fit === "hub" ? gradeOf(p) : p.name, value: withUnit(value, unit), detail: [FITS[p.fit], step].filter(Boolean).join(" ") || undefined });
    if (gap) rows.push({ name: gap.name, value: `${delta(gap.difference.value, gap.difference.unit)} ${gap.difference.unit === "c/gal" ? "¢/gal" : gap.difference.unit}`, detail: gap.difference.note ?? undefined });
  }
  const isLeftOut = !first && hub.left_out && missing !== null;
  if (!first) rows.push({ name: "Spot price", value: isLeftOut ? NOT_HERE : "no public price", detail: isLeftOut ? missing.text : basis ?? undefined });
  return {
    title: name, subtitle: KINDS[kind], evidence: "observed", rows, note: [about, place ?? (first ? null : kinds[kind])].filter(Boolean).join(" "),
    period: first?.price.period ? day(first.price.period) : undefined, source: first ? source : hub.source, ref: first?.price.ref ?? undefined,
    link: isLeftOut && missing.see ? { name: missing.see.text, url: missing.see.url } : { name: "Read about this hub", url },
  };
}

/** One sign for each hub. Those with a price of their own are larger, carry it in words, and go first where room is short. */
export function hubSigns(answer: HubsOf): Sign[] {
  return answer.hubs.map((hub, i): Sign => {
    const own = ownPrice(hub), text = placeName(hub.name), gap = own?.gap?.difference;
    const against = gap && `${delta(gap.value, gap.unit)} ${gap.unit === "c/gal" ? "¢ vs Gulf Coast" : "$ vs Brent"}`;
    return {
      id: hub.id, at: project(hub.lon, hub.lat), shape: "disc", size: own ? 11 : 7, fill: own ? HUB_INK : QUIET_INK, seat: [0, 1],
      label: own ? { text, detail: [`${gradeOf(own)} ${withUnit(own.price.value, own.price.unit)}`, against].filter(Boolean).join("\n"), priority: PRIORITY.value - 20 - i } : { text, priority: PRIORITY.minor + 60 - i },
      card: hubCard(hub, answer), name: hub.name, extent: own ? withUnit(own.price.value, own.price.unit) : hub.left_out ? `price ${NOT_HERE}` : "no public price", weight: own ? 900 - i : 200 - i,
    };
  });
}
