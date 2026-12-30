import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import type { Calculation } from "@/app/store";
import { day, type DataClass, type Option } from "@/ui";
import { money, OWN, UNITS, type UnitKey } from "./deal";

export type Tariff = Schema<"ArbitrageTariff">;

/** Pipeline tariffs on file, first the ones that join the two prices. BARREL does not know the place of a typed or imported price. */
export function useTariffs(from: string, to: string) {
  const published = (id: string) => (id === OWN || id.includes(":") ? undefined : id);
  return useApi("/api/prices/arbitrage/tariffs", { origin: published(from), destination: published(to) });
}

/** "8.82 c/gal": what the worksheet takes for this trip. */
export const charge = (t: Tariff, unit: UnitKey) => `${money(t.cost[unit], unit)} ${UNITS[unit]}`;

/** The list beside the tariff line: trips between the two places first, then the others under the name of their pipeline. */
export const trips = (tariffs: Tariff[], unit: UnitKey): Option[] => [
  { value: "", label: "None", brief: "Choose" },
  ...tariffs.map((t): Option => ({ value: t.route, label: t.fits ? t.name : t.trip, brief: t.pipeline, group: t.fits ? "Joins these two places" : t.pipeline, hint: charge(t, unit) })),
];

/** Few pipelines publish how long a trip takes, so the reader has to know where the days come from. */
const DAYS: Partial<Record<DataClass, string>> = { REPORTED: "as published", DERIVED: "worked out from published figures", SCENARIO: "BARREL's assumption" };
export const tripDays = (t: Tariff) => (t.days === null ? "" : `A typical trip takes ${t.days} days (${t.days_low} to ${t.days_high}, ${DAYS[t.days_class ?? "SCENARIO"]}). That does not include the wait for a slot.`);

/** A tariff in the panel of sources, with the document it was copied from. */
export function filing(t: Tariff, key: UnitKey): Calculation {
  const unit = UNITS[key], line = (label: string, of: Tariff["cost"]) => ({ label, value: of[key], unit }), wide = t.lowest.bbl !== t.highest.bbl;
  return {
    title: `${t.name}. In force from ${day(t.effective)}`, value: t.cost[key], unit, data_class: t.data_class, basis: `${t.loss_charge ? "Added up" : "Copied"} from the pipeline's public tariff.`,
    formula: t.loss_charge ? "The tariff plus the pipeline's charge for losses" : "The tariff that most shippers pay",
    inputs: [line("Tariff", t.typical), ...(t.loss_charge ? [line("Charge for losses", t.loss_charge)] : []), ...(wide ? [line("Lowest rate on this trip", t.lowest), line("Highest rate on this trip", t.highest)] : [])],
    note: [t.how, tripDays(t), "A tariff does not mean that the pipeline has room for your barrels."].filter(Boolean).join(" "),
    sources: t.sources.map(({ publisher, title, url, date }) => ({ publisher, title, url, date: date && day(date) })),
  };
}
