/** An area as the lists of the server hold it. */
export interface Place { id: string; state: string; padd: string; counties: readonly string[]; split: readonly string[]; share: { value: number | null } }

/**
 * The county that stands for a region until the reader picks an area: the one with its price hub, or its largest city.
 * It is a county because areas change their ids and borders from year to year, and counties do not.
 */
const HUBS: Record<string, string> = { US: "36061", P1: "36061", P1A: "25025", P1B: "36061", P1C: "13121", P2: "17031", P3: "48201", P4: "08031", P5: "06037" };
const isCounty = (text: string) => /^\d{5}$/.test(text);
const largest = <P extends Place>(places: readonly P[]) => places.reduce<P | undefined>((best, p) => (best && (best.share.value ?? 0) >= (p.share.value ?? 0) ? best : p), undefined);

/**
 * The area on screen. `wanted` is what the address says: an area, a county by its five digits, or a state by its two
 * letters. An area that this year does not have is found by a county of it (`known`), or else by its state.
 */
export function findArea<P extends Place>(areas: readonly P[], wanted: string, region: string, known?: string): P | undefined {
  const holding = (county: string | undefined) => (county ? areas.find((a) => a.counties.includes(county)) : undefined);
  const own = wanted ? areas.find((a) => a.id === wanted) ?? (isCounty(wanted) ? holding(wanted) : holding(known) ?? largest(areas.filter((a) => a.state === wanted.slice(0, 2)))) : undefined;
  return own ?? holding(HUBS[region] ?? HUBS.US) ?? areas[0];
}

/** What to ask the server for: one county if the address names one, because a county can lie in two areas. */
export const askFor = (area: Place, wanted: string) => (isCounty(wanted) && area.counties.includes(wanted) ? wanted : area.id);

/** A county that lies in the area as a whole, to find the area again in another year. */
export const anchorOf = (area: Place) => area.counties.find((c) => !area.split.includes(c)) ?? area.counties[0];

/** Whether an area belongs to the region that every screen shares. A part of the East Coast is a list of states. */
export const isInRegion = ({ padd, state }: Pick<Place, "padd" | "state">, region: string, states: readonly string[] | undefined) => region === "US" || region === padd || !!states?.includes(state);
