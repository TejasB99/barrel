import { num, withUnit } from "../../ui/format";
import type { ScenarioImpact } from "../inputs";
import { STANDS } from "./stands";

/** What a scenario does to the stocks of one region. Both figures come from the model, for the same day. */
export interface Change {
  id: string;
  base: number;
  value: number;
  /** Share of the stocks that is lost, 0 to 1. Below 0 when stocks grow. */
  lost: number;
  /** The fall is large enough for a warning line round the region. */
  isWarned: boolean;
}

/** From this share on, a fall gets a warning line. Most regions of a scenario change by less than that, and a map full of warnings warns of nothing. */
export const WARN = 0.01;

/** The regions that a scenario touches and the map can show, largest loss first. The total of the country has no place on the map. */
export function changesOf(scenario: ScenarioImpact | null): Change[] {
  return Object.entries(scenario?.stocks ?? {}).filter(([id]) => id in STANDS).map(([id, { base, scenario: value }]): Change => {
    const lost = base > 0 ? 1 - value / base : 0;
    return { id, base, value, lost, isWarned: lost >= WARN };
  }).sort((a, b) => b.lost - a.lost);
}

const UP = "\u2191", DOWN = "\u2193";

/**
 * The scenario's figure, and the line below it: "↓ 0.05 from 28.36". Both stocks get as many decimals as the change between
 * them. With fewer, a small change would read "28.4, up 0.05 from 28.4". A change that rounds to nothing has no arrow.
 */
export function impactText({ base, value }: Pick<Change, "base" | "value">, unit: string): { main: string; by: string; second: string; brief: string; only: string } {
  const change = num(Math.abs(value - base), unit), digits = change.split(".")[1]?.length, only = /[1-9]/.test(change) ? `${value < base ? DOWN : UP} ${change}` : "no change", by = `${only} from ${num(base, unit, digits)}`;
  // The word "Scenario" always stands beside the figures: here, or in the heading above them.
  return { main: withUnit(value, unit, digits), by, second: `Scenario: ${by}`, brief: `Scenario: ${only}`, only };
}
