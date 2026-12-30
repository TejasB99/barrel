import { useEffect, useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { fileName } from "@/api/snapshot";
import { draftId, onDates, startDraft, titleOf, useDrafts, useScenarios, useTemplates, type Scenario, type ScenarioResult, type ScenarioState } from "@/app/scenario";
import { unpack, usePassed } from "@/app/scenarioLink";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { day, inSentence, num, toast, type Option } from "@/ui";
import type { Known } from "./Fields";
import { FUEL, PLACE, title, type Fields, type Options, type Response, type Shock, type ShockType } from "./words";

export type Used = Schema<"ScenarioResponse">;

const useOptionsQuery = () => useApi("/api/scenario/options");
/** Every input a scenario can have, for the stocks known in this view. */
export const useOptions = (): Options | undefined => { const { data, isPlaceholderData } = useOptionsQuery(); return isPlaceholderData ? undefined : data; };
/** Why there are no forms to fill in, if the list of inputs did not arrive. */
export const useOptionsTrouble = () => { const { error, refetch } = useOptionsQuery(); return error && { error, onRetry: () => void refetch() }; };
export const useSavedList = () => useApi("/api/scenario/saved");

export interface Plant extends Option { kbd: number }
/** Refineries to choose from, largest first in each region. */
export function usePlants(enabled: boolean): Plant[] {
  const { data } = useApi("/api/map/refineries", undefined, { enabled });
  return useMemo(() => [...(data?.refineries ?? [])].filter((p) => p.capacity_bcd > 0).sort((a, b) => a.region.localeCompare(b.region) || b.capacity_bcd - a.capacity_bcd)
    .map((p) => ({ value: p.id, kbd: p.capacity_bcd / 1000, label: p.name, group: PLACE[p.region] ?? p.region, hint: `${num(p.capacity_bcd / 1000, "kb/d")} kb/d`, words: `${p.operator} ${p.site} ${p.state}` })), [data]);
}

export const NEW = "new";
/** Everything that can be opened or compared, as options of one list. */
export function useChoices(withNew = false): Option[] {
  const { data: templates } = useTemplates(), { data: saved } = useSavedList(), drafts = useDrafts((d) => d.drafts);
  return useMemo(() => [
    ...(templates?.templates ?? []).flatMap((t) => (t.compare ? t.scenarios : t.scenarios.slice(0, 1)).map((x, i) => ({ value: i ? `${t.id}:${i + 1}` : t.id, label: t.compare ? x.name : t.name, group: "Ready-made", disabled: !t.available, hint: t.available ? undefined : "not available yet", words: `${t.name} ${t.about}` }))),
    ...(saved?.items ?? []).map((x) => ({ value: x.id, label: x.name, group: "Saved", hint: day(x.updated), words: x.shocks.join(" ") })),
    ...Object.entries(drafts).sort(([, a], [, b]) => b.edited - a.edited).map(([id, d]) => ({ value: id, label: titleOf(id, d.source, d.spec.name), group: "Not saved yet" })),
    ...(withNew ? [{ value: NEW, label: "Empty scenario", group: "Start from nothing" }] : []),
  ], [templates, saved, drafts, withNew]);
}

/** Crude capacity of a hypothetical refinery until the user gives one, in kb/d. It is the size in the first ready-made scenario. */
export const EXAMPLE_SIZE = 300;
/** What every scenario of the reader's own starts from. Buyers share lost output, as in the ready-made outages, so one outage gives one answer wherever it is made. */
export const EMPTY: Scenario = { name: "New scenario", horizon_days: 120, shocks: [], responses: null, share_loss: true, overrides: [], focus: null, draws: 500 };

/** An id and a name that no unsaved scenario has yet: "New scenario", then "New scenario 2". */
export function freeName(id: string, name: string): { id: string; name: string } {
  const { drafts } = useDrafts.getState(), taken = (n: number) => !!drafts[draftId({ kind: "new", id: n === 1 ? id : `${id}-${n}`, name })];
  let n = 1;
  while (taken(n)) n += 1;
  return n === 1 ? { id, name } : { id: `${id}-${n}`, name: `${name} ${n}` };
}

/** `?outage=ID` opens an outage of that refinery. Other screens use it to send a plant here. */
export function useOutageLink(): void {
  const [plant, setPlant] = useParam("outage", ""), options = useOptions(), plants = usePlants(!!plant), place = usePlace();
  useEffect(() => {
    if (!plant || !options || (options.refineries && !plants.length)) return;
    setPlant(null);
    if (!options.refineries) return toast("BARREL has no list of refineries for this date.", { bad: true });
    const found = plants.find((p) => p.value === plant);
    if (!found) return toast("BARREL has no refinery with this id.", { bad: true });
    const name = `${found.label} outage`.slice(0, 80), shock = { ...newShock("refinery_outage", options, place), id: "s1", refinery_id: plant, capacity_kbd: null } as Shock;
    startDraft({ kind: "new", id: `outage-${plant}`, name }, { ...EMPTY, name, shocks: [shock] }, options.origin);
  }, [plant, options, plants, place, setPlant]);
}

/** A link can carry a scenario that somebody made in another browser. It opens as an unsaved copy, and the same link opens the same copy again. */
export function usePassedScenario(): void {
  const text = usePassed((p) => p.text), isReady = !!useTemplates().data;
  useEffect(() => {
    if (!text || !isReady) return;
    usePassed.setState({ text: null });
    const passed = unpack(text);
    if (!passed) return toast("This link does not hold a whole scenario. Copy it again.", { bad: true });
    const name = passed.spec.name.slice(0, 80) || EMPTY.name;
    startDraft({ kind: "new", id: `link-${fileName(text)}`, name }, { ...passed.spec, name }, passed.origin);
  }, [text, isReady]);
}

/** A new shock with BARREL's defaults, for the region and product on screen where the type allows them. */
export function newShock(type: ShockType, options: Options, place: { region: string; product: string }): Shock {
  const spec = options.shocks.find((x) => x.type === type)!, shock: Fields = { type, id: "" };
  for (const f of spec.fields) {
    const here = f.name === "destination" || f.name === "region" ? place.region : f.name === "product" ? place.product : null;
    shock[f.name] = here && f.choices.some((c) => c.id === here) ? here : f.kind === "refineries" ? [] : f.default;
  }
  shock.start = options.starts[type] ?? options.default_start;
  if ("capacity_kbd" in shock) shock.capacity_kbd = EXAMPLE_SIZE;
  if (shock.destination && shock.origin === shock.destination) shock.origin = "ANY";
  return shock as unknown as Shock;
}

export function newResponse(type: Response["type"], { region, product }: { region: string; product: string }): Response {
  const partner = type === "receipts" ? (region === "P3" ? "P2" : "P3") : null;
  return { id: "", type, region: region === "US" ? "P1" : region, product: ["runs", "demand"].includes(type) && product === "CRUDE" ? "GASOLINE" : product, partner, enabled: true, delay_days: null, ramp_days: null, limit_kbd: null, max_days: null } as Response;
}

/** The responses on screen: the user's own list, or the ones that BARREL suggests in its last answer. */
export function responsesOf(spec: Scenario, result: ScenarioResult | null): { spec: Response; used?: Used }[] {
  const known = new Map((result?.responses ?? []).map((r) => [r.id, r]));
  return spec.responses ? spec.responses.map((r) => ({ spec: r, used: known.get(r.id ?? "") })) : (result?.responses ?? []).map((r) => ({ spec: r.spec, used: r }));
}

/** What a form knows beyond its fields: what "Reset" brings back, and BARREL's own figure for a field that may stay empty. */
export function useForms({ id, source, origin }: ScenarioState) {
  const options = useOptions(), plants = usePlants(!!options?.refineries), draft = useDrafts((d) => d.drafts[id]), isMade = source.kind === "template" || source.kind === "saved", [made] = useScenarios([isMade ? source.id : id]);
  const before = isMade ? made?.spec : draft?.first && origin ? onDates(draft.first, draft.origin, origin) : undefined;
  return useMemo(() => options && {
    options, plants, before,
    shock: (x: Shock): Known => ({
      options, plants, before: before?.shocks?.find((y) => y.id === x.id && y.type === x.type) as unknown as Fields | undefined,
      // The regional rate can pass 100%. The server then uses 100% for a single plant.
      usual: (name) => (name === "utilization_pct" && "region" in x ? Math.min(options.utilization[x.region] ?? 100, 100) : name === "capacity_kbd" ? EXAMPLE_SIZE : undefined),
    }),
    response: (x: Response, used: Used | undefined, horizon: number): Known => {
      const type = options.responses.find((y) => y.type === x.type);
      return { options, plants, before: before?.responses?.find((y) => y.id === x.id) as unknown as Fields | undefined, usual: (name) => (name === "delay_days" ? type?.delay[1] : name === "ramp_days" ? type?.ramp[1] : name === "limit_kbd" ? used?.usual_limit : name === "max_days" ? horizon : undefined) };
    },
  }, [options, plants, before]);
}
export type Forms = NonNullable<ReturnType<typeof useForms>>;

/** The region and product of the top bar, when they can take part in a scenario. */
export const usePlace = () => { const region = useApp((a) => a.region), product = useApp((a) => a.product); return useMemo(() => ({ region, product }), [region, product]); };

/** "East Coast distillate". A region or a product that no scenario covers has its own name too: "New England propane". */
export function usePlaceName(): string {
  const place = usePlace(), vocab = useVocab(), { region, product } = place;
  return PLACE[region] && FUEL[product] ? title(place) : `${PLACE[region] ?? vocab.region(region)?.short ?? region} ${FUEL[product] ?? inSentence(vocab.product(product)?.short ?? product)}`;
}
