import type { LegalArea } from "@/map/inputs";
import { day as dayName, num, type Token } from "@/ui";
import type { Area, Changes, Delivery, LimitClass, RuleMap } from "./data";
import { isOrdinary, levelName, limitColour, MOVE, shortLimit, VERDICT, type Move, type Verdict } from "./limits";
import { onDay } from "./when";

/** What the map can show: the limits, where one blend may go, or what differs from the year before. */
export type Shade = "limit" | "blend" | "change";
/** An area ready to draw. `group` is its row in the key. A `tone` of null is the hatch: not known. */
export type Drawn = Omit<LegalArea, "color"> & { tone: Token | null; group: string };

export interface KeyRow {
  id: string;
  tone: Token | null;
  /** The limit with 10% ethanol and without. Rows that are no pressure have a name instead. */
  figures?: [e10: number, base: number];
  name: string;
  areas: number;
  /** Percent of US demand. */
  share: number | null;
}
export interface Picture { drawn: Drawn[]; key: KeyRow[] }

const common = (a: Area) => ({ id: a.id, name: a.name, counties: a.counties, weight: a.share.value ?? 0 });
const demandOf = (share: number | null) => (share === null ? [] : [{ name: "US demand", value: `${num(share, "%")}%` }]);
const ACTION = "Show its rules";
/** Up to this many places without a known limit get a question mark. A letter that covers half of the country shows as the hatch alone. */
const FEW = 12;

/** The class of every area on a day. The year is on file, so a slider needs no new answer from the server. */
export const classesOn = (map: RuleMap, day: string) => map.areas.map((a) => onDay(a.periods, day)?.class_id ?? a.class_id);

/** The limits of one day. What depends on the exact day, such as the reason, is there only for the day that the server answered. */
export function limitPicture(map: RuleMap, day: string, classes: ReadonlyMap<string, LimitClass>): Picture {
  const now = classesOn(map, day), isExact = day === map.date, open = now.filter((id) => id === "unknown").length, use = new Map((onDay(map.spans, day)?.classes ?? []).map((c) => [c.id, c]));
  const drawn = map.areas.map((a, i): Drawn => {
    const c = classes.get(now[i]!)!, share = a.share.value;
    return {
      ...common(a), tone: limitColour(c), group: c.id, text: c.id === "unknown" ? (open <= FEW ? "?" : undefined) : isOrdinary(c) ? undefined : shortLimit(c) || undefined,
      card: {
        title: a.label, period: `${dayName(day)}, ${levelName(map.level)}`, action: ACTION,
        rows: [{ name: "Limit", value: c.label }, ...(isExact && a.grade ? [{ name: "Grade", value: a.grade.name }] : []), ...demandOf(share), ...(isExact && a.next ? [{ name: "Then", value: a.next.text }] : [])],
        note: isExact ? a.reason : undefined,
      },
    };
  });
  const key = map.classes.map((c): KeyRow => ({
    id: c.id, tone: limitColour(c), name: c.label, areas: use.get(c.id)?.areas ?? 0, share: use.get(c.id)?.share.value ?? (c.share.value === null ? null : 0), ...(c.e10 !== null && c.base !== null && { figures: [c.e10, c.base] as [number, number] }),
  }));
  return { drawn, key };
}

const VERDICTS: Verdict[] = ["yes", "no", "unknown"];
/** Where one blend may go. Every area has an answer of its own. */
export function blendPicture(map: RuleMap, answer: Delivery): Picture {
  const { answers, regions } = answer.elsewhere, all = regions.find((r) => r.id === "US"), of = (id: string): Verdict => answers[id] ?? "unknown";
  const drawn = map.areas.map((a): Drawn => ({
    ...common(a), tone: VERDICT[of(a.id)].colour, group: of(a.id),
    card: { title: a.label, period: `${dayName(answer.date)}, ${levelName(answer.level)}`, action: ACTION, rows: [{ name: "This blend", value: VERDICT[of(a.id)].name }, { name: "Limit", value: map.classes.find((c) => c.id === a.class_id)?.label ?? "Not known" }, ...demandOf(a.share.value)] },
  }));
  return { drawn, key: VERDICTS.map((v) => ({ id: v, tone: VERDICT[v].colour, name: { yes: "May be delivered", no: "May not", unknown: "Not known" }[v], areas: map.areas.filter((a) => of(a.id) === v).length, share: all?.[v] ?? null })) };
}

const MOVES: Move[] = ["tighter", "looser", "mixed", "unclear", "same"];
/** What differs from the year before. Areas can be drawn in another way that year, so one of today can lie in several pieces. */
export function changePicture(map: RuleMap, changes: Changes): Picture {
  const own = new Map(map.areas.map((a) => [a.id, a])), moved = new Set(changes.areas.flatMap((c) => c.counties)), from = dayName(changes.first), to = dayName(changes.last);
  const limit = (side: Changes["areas"][number]["before"]) => side.limits?.text ?? map.classes.find((c) => c.id === side.class_id)?.label ?? "No pressure limit";
  const pieces = changes.areas.map((c): Drawn => {
    const area = own.get(c.id), isWhole = area?.counties.length === c.counties.length, now = map.classes.find((x) => x.id === c.after.class_id);
    return {
      id: isWhole ? c.id : `${c.id}|${c.counties[0]}`, name: area?.name ?? c.label, counties: c.counties, weight: c.share.value ?? 0, tone: MOVE[c.direction].colour, group: c.direction, text: c.direction === "same" || !now ? undefined : shortLimit(now) || undefined,
      card: {
        title: c.label, period: levelName(changes.level), action: ACTION,
        rows: [{ name: from, value: limit(c.before) }, { name: to, value: limit(c.after) }, ...(c.direction === "same" ? [{ name: "10 to 15% ethanol", value: MOVE[c.e15_direction].name }] : []), ...demandOf(c.share.value)],
      },
    };
  });
  const rest = map.areas.flatMap((a): Drawn[] => {
    const counties = a.counties.filter((c) => !moved.has(c)), label = map.classes.find((c) => c.id === a.class_id)?.label ?? "";
    return counties.length ? [{ ...common(a), counties, tone: MOVE.same.colour, group: "same", card: { title: a.label, period: levelName(changes.level), action: ACTION, rows: [{ name: "Limit on both days", value: label }, ...demandOf(a.share.value)] } }] : [];
  });
  // Where only the limit for 10 to 15% ethanol moved, ordinary gasoline is unchanged, and the card says the rest.
  const high = changes.areas.reduce((sum, c) => sum + (c.direction === "same" ? c.share.value ?? 0 : 0), 0), still = changes.unchanged.value;
  const drawn = [...pieces, ...rest], share = (m: Move) => (m !== "same" ? changes.shares[m].value : still === null ? null : still + high);
  const key = MOVES.map((m): KeyRow => ({ id: m, tone: MOVE[m].colour, name: MOVE[m].name, areas: drawn.filter((d) => d.group === m).length, share: share(m) }));
  return { drawn, key: key.filter((k) => k.areas > 0 || k.id === "tighter" || k.id === "looser") };
}

/** The area behind a piece on the map of changes. */
export const areaOfPiece = (id: string) => id.split("|")[0]!;
