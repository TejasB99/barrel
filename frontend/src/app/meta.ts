import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { knowsMore, useApi } from "@/api/hooks";
import { inSentence } from "@/ui/format";
import { shownPeriod } from "./periods";
import { useApp, type Freq, type Shared } from "./store";

export type Meta = Schema<"Meta">;
export type ProductMeta = Schema<"ProductMeta">;
export type RegionMeta = Schema<"RegionMeta">;

/** Vocabulary, release dates and data health. The shell loads this first. */
export function useMeta() {
  const asOf = useApp((s) => s.asOf), query = useApi("/api/meta", undefined, { names: true }), { data } = query;
  // When the reader goes back in time, the names stay on screen and the release dates of the later view do not.
  const isLater = query.isPlaceholderData && knowsMore(data?.as_of, asOf), names = useMemo(() => (data && isLater ? { ...data, as_of: asOf, releases: [] } : data), [data, isLater, asOf]);
  return isLater ? ({ ...query, data: names } as typeof query) : query;
}

/** A sentence to add to a title while BARREL shows the small reference set. Empty for downloaded data. */
export const useReferenceMark = () => (useMeta().data?.reference_set ? "Reference figures, not current." : "");

/** The public edition leaves out what may not be passed on, such as spot prices. The server's answers say why. */
export const useIsPublic = () => useMeta().data?.edition === "public";

export interface Vocab {
  products: ProductMeta[];
  regions: RegionMeta[];
  product: (id: string) => ProductMeta | undefined;
  region: (id: string) => RegionMeta | undefined;
}

/** A product in a title or a sentence. Two grades of gasoline have a short name that says nothing alone: "Conventional". */
export const titleOf = ({ short, name }: Pick<ProductMeta, "short" | "name">): string => (/^(Conventional|Reformulated)$/.test(short) ? name : short);

const NONE: Vocab = { products: [], regions: [], product: () => undefined, region: () => undefined };

/** Names for products and regions. */
export function useVocab(): Vocab {
  const { data } = useMeta();
  return useMemo(() => {
    if (!data) return NONE;
    const products = new Map(data.products.map((p) => [p.id, p])), regions = new Map(data.regions.map((r) => [r.id, r]));
    return { products: data.products, regions: data.regions, product: (id) => products.get(id), region: (id) => regions.get(id) };
  }, [data]);
}

export const latestPeriod = (meta: Meta | undefined, freq: Freq) => meta?.releases.find((r) => r.freq === freq)?.period;

/** The latest published period, and the one on screen. */
export function usePeriod(): { freq: Freq; latest: string | undefined; shown: string | undefined } {
  const { data } = useMeta();
  const freq = useApp((s) => s.freq), at = useApp((s) => s.at);
  const latest = latestPeriod(data, freq);
  return { freq, latest, shown: latest && shownPeriod(at, latest, freq) };
}

/** A way out of a screen without figures: what the button says, and what it changes. */
export interface Offer {
  label: string;
  patch: Partial<Shared>;
}

/** What to offer when the figures start after the date on screen: the latest period or, if the screen is rewound, today. */
export function laterDate(at: string | null, asOf: string | null, freq: Freq): Offer | null {
  if (at) return { label: `Show the latest ${freq === "M" ? "month" : "week"}`, patch: { at: null } };
  return asOf ? { label: "Back to today", patch: { asOf: null } } : null;
}

/** A region inside a sentence: "on the Gulf Coast", "in the Midwest", "in New England". */
export function inPlace({ id, name, short }: RegionMeta): string {
  if (id === "US") return `in the ${name}`;
  if (short.endsWith("Coast")) return `on the ${short}`;
  return short.startsWith("New ") ? `in ${short}` : `in the ${short}${id === "P4" ? " region" : ""}`;
}

/** One thing, then what contains it, then what contains that. */
const outward = <T>(from: T, container: (x: T) => T | undefined): T[] => {
  const next = container(from);
  return next ? [from, ...outward(next, container)] : [from];
};

/**
 * Why there is no balance for a product, region and frequency, and the nearest view that has figures.
 * The parts of the East Coast have none. `null` means that there is a balance.
 */
export function balanceGap(vocab: Vocab, product: string, region: string, freq: Freq): { reason: string; fix?: Offer } | null {
  const p = vocab.product(product), r = vocab.region(region);
  if (!p || !r) return null;
  const places = (q: ProductMeta, f: Freq) => (f === "M" ? q.monthly_regions : q.weekly_regions);
  if (places(p, freq).includes(region)) return null;

  const other: Freq = freq === "M" ? "W" : "M", word = { M: "monthly", W: "weekly" }, name = inSentence(p.name), stocks = p.stock_regions.includes(region);
  const named = name.includes(",") ? `${name},` : name, here = `${named} ${inPlace(r)}`;
  const reason = places(p, other).includes(region) ? `BARREL balances ${places(p, freq).length ? here : named} by ${{ M: "month", W: "week" }[other]} only.`
    : stocks ? `EIA publishes inventories but no balance for ${places(p, freq).length + places(p, other).length ? here : name}.`
    : `BARREL has no figures for ${here}.`;

  // Closest first: the other frequency, then the region around this one, then the product this one belongs to.
  for (const q of outward(p, (x) => (x.parent ? vocab.product(x.parent) : undefined))) {
    for (const at of outward(r, (x) => (x.parent ? vocab.region(x.parent) : undefined))) {
      const f = [freq, other].find((x) => places(q, x).includes(at.id));
      // Inventories alone are worth a visit only when the screen has nothing at all.
      if (!f && (stocks || !q.stock_regions.includes(at.id))) continue;
      const place = at.id === r.id ? "" : q.id !== p.id ? inPlace(at) : at.id === "US" ? `the ${at.name}` : at.short;
      const what = [q.id === p.id ? "" : inSentence(q.name), place].filter(Boolean).join(" "), when = f && f !== freq ? word[f] : "";
      return { reason, fix: { label: `Show ${[what, when].filter(Boolean).join(", ")}`, patch: { ...(q.id !== p.id && { product: q.id }), ...(at.id !== r.id && { region: at.id }), ...(when && f && { freq: f }) } } };
    }
  }
  // Nothing around it has figures, as for the whole country in the small reference set. Then offer the first place that does.
  const f = [freq, other].find((x) => places(p, x).length), at = f && vocab.region(places(p, f)[0]!);
  return at ? { reason, fix: { label: `Show ${at.id === "US" ? `the ${at.name}` : at.short}${f === freq ? "" : `, ${word[f]}`}`, patch: { region: at.id, ...(f !== freq && { freq: f }) } } } : { reason };
}
