import { COLUMN_NAMES, parseRef } from "@/app/lineage";
import type { Calculation } from "@/app/store";
import { inSentence, period, type DataClass, type Lineage } from "@/ui";
import { addressOf, referencesOf, type Answer, type Source } from "./ask";

type Figure = Answer["figures"][number];
type Input = Calculation["inputs"][number];
type Cell = NonNullable<Answer["table"]>["rows"][number]["cells"][number];

/** Inputs listed under one figure. A count of every refinery in the country has 130. */
const MOST = 200;

/**
 * What a figure means, by the last part of its field name. A name that means something else at one address stands there with
 * that address. For a figure without a rule, the panel only says where it is.
 */
const RULES: Record<string, string> = {
  avg: "The average for the same time of year over the last five years.",
  min: "The lowest figure for the same time of year in the last five years.",
  max: "The highest figure for the same time of year in the last five years.",
  deviation: "The figure for this date minus its average for the same time of year over the last five years.",
  deviation_pct: "The distance from the average for the same time of year over the last five years, as a percentage of that average.",
  change: "The figure for this date minus the one for the period before.",
  change_4: "The figure for this date minus the one four weeks before.",
  yoy: "The figure for this date minus the one a year before.",
  change_week: "The latest price minus the price five trading days before.",
  average_5y: "The average of the last five years.",
  percentile_5y: "The share of the last five years in which the figure was lower.",
  pace_kbd: "The change over the last four weeks, divided by 28 days.",
  normal_pace_kbd: "The average daily change over the same four weeks in the last five years.",
  after_4: "Stocks four weeks later minus stocks in this week.",
  after_8: "Stocks eight weeks later minus stocks in this week.",
  average_after_4: "The average change over the next four weeks, in the earlier years of the table.",
  average_after_8: "The average change over the next eight weeks, in the earlier years of the table.",
  production_share: "The region's own production as a percentage of its supply in the month.",
  receipts_share: "What came from other US regions as a percentage of supply in the month.",
  imports_share: "Imports as a percentage of supply in the month.",
  production_cover: "The region's own production as a percentage of its demand in the month.",
  "/api/flows/trade share": "This volume as a percentage of all imports or exports of the region in the month.",
  "/api/flows/trade share_12": "The same percentage over the last twelve months.",
  landed_low: "The cost on arrival with every part at the low end of its range.",
  landed_high: "The cost on arrival with every part at the high end of its range.",
  low80: "The low end of the 80% range, from the past misses of the same method.",
  high80: "The high end of the 80% range, from the past misses of the same method.",
  average_miss: "The average distance between forecasts of this kind and the figures that EIA published, since 2022.",
  rule_miss: "The same average distance for the best of the simple rules, such as the five-year average.",
  gain_pct: "How much smaller the average miss is than that of the best simple rule.",
  direction: "The share of rises and falls that the forecast called correctly.",
  cover80: "The share of published figures that fell inside the 80% range.",
  "/api/forecast/fan change": "The forecast minus the latest published figure.",
  "/api/forecast/fan normal": "The average for that week over the last five years.",
  "/api/forecast/forward-balance normal": "The average for that month over the last five years.",
  "/api/nowcast change": "The estimate minus the latest published figure.",
  "/api/events/moves change": "The figure at the end of these weeks minus the figure before them.",
  "/api/events/moves usual": "The usual change for the time of year. For a price: the usual size of a change over as many weeks.",
  "/api/scenario/run gap_no_response": "Stocks in the scenario if nobody responds, minus stocks in the baseline, on the day when they are furthest apart.",
  "/api/scenario/run gap": "Stocks in the scenario with the market's responses, minus stocks in the baseline, on the day when they are furthest apart.",
  "/api/scenario/run gap_low": "One end of the band that holds this gap in 80% of the random draws of what BARREL assumes.",
  "/api/scenario/run gap_high": "One end of the band that holds this gap in 80% of the random draws of what BARREL assumes.",
  "/api/scenario/run gap_baseline": "Stocks on that day without the shock.",
  "/api/scenario/run baseline": "The figure without the shock.",
  "/api/scenario/run gap_level": "Stocks without the shock plus the gap, with the market's responses.",
  "/api/scenario/run no_response": "Stocks without the shock plus the gap, if nobody responds.",
  "/api/scenario/run cover": "Stocks in the scenario divided by demand, on the day of the largest gap.",
  "/api/scenario/run cover_baseline": "Stocks without the shock divided by demand, on the day of the largest gap.",
  "/api/scenario/run replacement": "The largest gap if nobody responds: this much more supply brings stocks back.",
  "/api/scenario/run rate": "The supply that brings stocks back, spread over 30 days.",
  "/api/scenario/run needed": "The gap spread over 30 days. For refinery runs, the crude that makes that much product.",
  "/api/scenario/run room": "How far the most helpful month of the last five years lies from the baseline.",
  "/api/scenario/run best": "The most helpful month of the last five years.",
  "/api/scenario/reverse volume": "The change times its length in days.",
  "/api/seasonal percentile": "The share of the same weeks or months in the last five years in which the figure was lower.",
  "/api/forecast/fan effect": "What these inputs add to the forecast. The effects of all inputs add up to the forecast change.",
  "/api/forecast/validation better": "Forecasts whose average miss since 2022 is smaller than that of every simple rule.",
  "/api/signals/tightness change_1w": "The score minus the score of the week before.",
  "/api/signals/tightness change_4w": "The score minus the score four weeks before.",
  "/api/signals/tightness/board change_1w": "The score minus the score of the week before.",
  "/api/signals/tightness/board change_4w": "The score minus the score four weeks before.",
  "/api/signals/tightness/board score": "The weighted average of the seasonal percentiles of the parts, each turned so that 100 is tight.",
  "/api/signals/tightness tightness": "The seasonal percentile of this part, turned so that 100 is tight.",
  "/api/signals/tightness points": "What this part adds to 50, or takes away from it.",
  "/api/signals/tightness average": "The average for the same week in the last five years.",
  "/api/signals/anomalies difference_pct": "The figure minus its normal, as a percentage of normal.",
  "/api/signals/analogs similarity": "The share of ordinary pairs of weeks that are further apart than these two.",
  "/api/network/optimize delivered": "The cost of the trip plus what the barrel is worth where it starts.",
  "/api/marginal/run covers_pct": "The share of the volume in the question that fits under the highest month in five years.",
  "/api/refining/economics percentile": "The share of the last ten years in which the same output earned less.",
  "/api/refining/economics per_dollar": "The change of the margin when this price rises by one dollar a barrel.",
};
const ruleOf = ({ path, field }: Source) => { const name = (field?.split(".").at(-1) ?? "").replace(/\[\d+\]$/, ""); return RULES[`${path.split("?")[0]} ${name}`] ?? RULES[name]; };
const BASIS: Partial<Record<DataClass, string>> = {
  REPORTED: "A published figure, read from the data on this computer.",
  SCENARIO: "BARREL's server worked this out. It rests on the inputs and assumptions listed with the answer.",
  FORECAST: "BARREL's server worked this out with a documented model.",
  ESTIMATED: "BARREL's server worked this out with a documented model.",
};
const WORKED_OUT = "BARREL's server worked this out.";

const maps = new WeakMap<Answer, Map<string, Figure>>();
function figuresOf(a: Answer): Map<string, Figure> {
  let map = maps.get(a);
  if (!map) maps.set(a, (map = new Map(a.figures.map((f) => [f.id, f]))));
  return map;
}

/** The figure's name, with its period unless the name already says it. */
const titleOf = (f: Figure) => { const when = f.period && f.freq ? period(f.period, f.freq) : ""; return when && !f.label.includes(when.slice(-4)) ? `${f.label}, ${when}` : f.label; };

/** The published figure behind a comparison with earlier years, if the answer shows it. */
function observation(answer: Answer, { path }: Source): Input[] {
  const [head, search] = path.split("?"), q = new URLSearchParams(search), key = q.get("key"), at = q.get("at");
  if (head !== "/api/seasonal" || !key || !at) return [];
  const ref = `series:${key}@${at}`, f = answer.figures.find((x) => x.ref === ref);
  return f ? [{ label: titleOf(f), value: f.value, unit: f.unit, ref }] : [];
}

/** What the question set, for a figure that was worked out for this question alone. */
const settings = (answer: Answer, { method, path }: Source): Input[] => (method === "GET" ? [] : answer.figures.filter((f) => f.source?.path === path && f.source.field?.startsWith("scenario.")).map((f) => ({ label: f.label, value: f.value, unit: f.unit })));

/** A figure that the server read from one of its own answers: what it means, and exactly where it is. */
function fromSource(answer: Answer, source: Source, title: string, value: number | null, unit: string, data_class: DataClass): Calculation {
  const url = addressOf(source), where = `${source.method} ${decodeURIComponent(source.path)}${source.field ? `, field ${source.field}` : ""}`;
  const named = referencesOf(answer).find((r) => r.source?.path === source.path)?.label.replace(/\s*\(BARREL\)$/, "");
  return {
    title, value, unit, data_class, basis: BASIS[data_class] ?? WORKED_OUT, formula: ruleOf(source), inputs: [...observation(answer, source), ...settings(answer, source)], note: `In the data: ${where}.`,
    sources: url ? [{ publisher: "BARREL", title: named ?? "The data behind this figure", url }] : undefined,
  };
}

/** What opens when the reader clicks a figure: its lineage if it was published, otherwise how it was worked out. */
export function trace(answer: Answer, id: string | null | undefined): Lineage {
  const f = id ? figuresOf(answer).get(id) : undefined;
  if (!f) return null;
  if (f.ref) return f.ref;
  const { working, source } = f, only = working?.of.length === 1 ? working.of[0]! : "";
  if (parseRef(only)) return only;
  if (working && (working.of.length || !source)) {
    const { of, values } = working;
    return () => ({
      title: titleOf(f), value: f.value, unit: f.unit, data_class: f.data_class, formula: `${working.text}.`.replace("..", "."), basis: of.length ? "BARREL's server worked this out from the figures below." : WORKED_OUT,
      note: of.length > MOST ? `The first ${MOST} of ${of.length} figures are listed.` : undefined,
      inputs: of.slice(0, MOST).map((x, i): Input => {
        const part = figuresOf(answer).get(x), ref = parseRef(x);
        if (part) return { label: titleOf(part), value: part.value, unit: part.unit, ref: trace(answer, x) };
        return { label: ref ? [period(ref.period, ref.body.slice(0, 1)), ref.column && inSentence(COLUMN_NAMES[ref.column] ?? "")].filter(Boolean).join(", ") : x, value: values?.[i] ?? null, unit: f.unit, ref: x };
      }),
    });
  }
  return source ? () => fromSource(answer, source, titleOf(f), f.value, f.unit, f.data_class) : null;
}

/** The same for a cell of a table. `source` is that of its row, or of the table. */
export function traceCell(answer: Answer, cell: Cell | undefined, source: Source | null | undefined, title: string, unit: string): Lineage {
  if (!cell) return null;
  if (cell.ref) return cell.ref;
  if (cell.figure) return trace(answer, cell.figure);
  const { value, field, data_class } = cell;
  return field && source && typeof value === "number" ? () => fromSource(answer, { ...source, field }, title, value, unit, data_class ?? "DERIVED") : null;
}
