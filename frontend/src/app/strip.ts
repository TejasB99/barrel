import type { Offer } from "./meta";
import type { Freq } from "./store";

export interface BalanceQuery { product: string; region: string; freq: Freq; at: string | null }

/** One figure of a scenario, and the same figure in the baseline of that scenario. */
export interface StripTerm { value: number | null; baseline: number | null }

/**
 * Scenario figures for the balance strip, in the units the strip uses: MMbbl for stocks, kb/d for flows, days for days of
 * supply. They cover the days of the scenario, not the published period, so the strip compares them with the scenario's own
 * baseline and shows nothing published beside them.
 */
export interface StripScenario {
  name: string;
  /** The days that the figures cover, such as "1 to 14 Jan". */
  when?: string;
  /** Null when there are none. The strip then shows the published balance after `note`. */
  figures: { opening: StripTerm; supply: StripTerm; disposition: StripTerm; closing: StripTerm; days: StripTerm } | null;
  /** Shows the scenario itself, where the reader can change it. */
  open?: () => void;
  /** The figures belong to inputs that have changed since. */
  isOld?: boolean;
  /** Why there are no figures, in a few words and in full, and a way out. Leave it out while they load. */
  note?: { brief: string; reason: string; fix?: Offer };
}

/**
 * The scenario workspace supplies these by exporting a hook as the default of `src/workspaces/<name>/strip.ts`.
 * It returns null when no scenario is running. Until that file exists the strip shows the published balance only.
 */
const found = import.meta.glob<{ default: (query: BalanceQuery) => StripScenario | null }>("../workspaces/*/strip.ts", { eager: true });
export const useStripScenario: (query: BalanceQuery) => StripScenario | null = Object.values(found)[0]?.default ?? (() => null);
