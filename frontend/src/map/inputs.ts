import type { Schema } from "../api/client";
import type { Card, Evidence, Hit, HitKind } from "./engine/types";

/** One colour for each reporting region, with the text written on it. */
export interface RegionMeasure {
  title: string;
  unit: string;
  /** By region code. A region that is missing here has no data and gets the hatch. */
  regions: Record<string, { value: number; color: string; text: string; detail?: string }>;
  /** The figures are the effect of the scenario itself, so the scenario layer need not write them a second time. */
  isScenario?: boolean;
}

/** What a scenario changes on the map. All of it is model output. */
export interface ScenarioImpact {
  name: string;
  /** What the map prints beside a changed figure when it is not "Scenario", such as "Cheapest" for the answer of a cost model. */
  word?: string;
  /** Draw only the movements that change, as wide as their change and on a scale of its own. What moved in the month is left out, because beside it most changes would be hairlines. */
  alone?: boolean;
  /** Day that the stocks below stand for, in ISO form. Cards name it when it is given. */
  day?: string;
  /** First and last day over which the changed movements below are averaged. The card and the legend name them when they are given. */
  during?: readonly [start: string, end: string];
  /** Share of normal runs that is lost, 0 to 1, by refinery id. */
  outages: Record<string, number>;
  /** Stocks on the chosen date without and with the scenario, by region, in the unit of `Gauges`. */
  stocks: Record<string, { base: number; scenario: number }>;
  /** Movements that change, by id of the edge in `FlowNetwork`, in its unit. Null means no such movement. */
  movements: Record<string, { base: number | null; scenario: number | null }>;
  /** Sites and lines that the scenario limits: share of normal capacity that is lost. */
  limits: { kind: Extract<HitKind, "pipeline" | "port" | "terminal">; id: string; share: number }[];
}

/** A past track or an active system. */
export interface StormTrack {
  id: string;
  name: string;
  active: boolean;
  /** Longitude, latitude, wind in knots, time in ISO form. */
  points: [number, number, number, string][];
  source: string;
}

/** One way to bring a barrel to a market. It is a result of the sourcing model: nobody has reported or offered this trip. */
export interface SourcingRoute {
  id: string;
  /** The ids are those of the places in `data/reference/logistics.json`. */
  from: { id: string; name: string; lat: number; lon: number };
  to: { id: string; name: string; lat: number; lon: number };
  way: "pipeline" | "marine" | "rail" | "truck";
  /** The canal or the cape, where the same two ports have more than one way: "suez" or "cape". */
  by?: string;
  /** The cheapest that does the job, another with a price, one that waits for a price, or one that cannot do the job. */
  state: "next" | "ranked" | "open" | "closed";
  /** Under the name of the origin on the map, for example "139.56, lands 19 Jan". */
  note: string;
  /** On the card: the way, its landed cost, and one line more. */
  name: string;
  value: string;
  detail?: string;
  /** The option that the reader selected. */
  isChosen?: boolean;
}

/** An area of a law, made of whole counties: the place where one rule holds. It is not a region that reports figures. */
export interface LegalArea {
  id: string;
  name: string;
  /** The codes (FIPS) of its counties. */
  counties: readonly string[];
  /** Null: it is not known what holds here, and the area gets the hatch. */
  color: string | null;
  /** A short figure to write on it, such as "7.4". */
  text?: string;
  /** The largest get their figures first where not all have room. */
  weight?: number;
  /** What the pointer shows. */
  card: Card;
}

/** The areas of a law on one day, for a screen about rules. */
export interface AreaMap {
  areas: readonly LegalArea[];
  /** The area that the reader chose. */
  chosen?: string | null;
  /** While this is set, only these areas keep their full colour, for example those of one row of the key. */
  lit?: ReadonlySet<string> | null;
}

/**
 * Everything on the map that comes from the API. The stage fetches it and fills it in; layers read it and never fetch.
 * Null means "not loaded" or "not wanted": the layer then draws nothing, and never a zero.
 */
export interface MapInputs {
  product: string;
  region: string;
  refineries: Schema<"Plants"> | null;
  basins: Schema<"Basins"> | null;
  gauges: Schema<"Gauges"> | null;
  /** Refinery utilization in percent, by region: the brightness of the plants there. */
  runs: Record<string, number> | null;
  /** Movements for one product and month, with one edge for each way of transport. */
  network: Schema<"FlowNetwork"> | null;
  measure: RegionMeasure | null;
  /** Weekly history while the reader plays time. `week` may lie between two weeks. It replaces `gauges` and `network`. */
  playback: { data: Schema<"Playback">; week: number } | null;
  scenario: ScenarioImpact | null;
  storms: StormTrack[] | null;
  /** What is out of the ordinary on the date on screen: documented events, live weather alerts, and unusual figures of every product. */
  events: Schema<"MapEvents"> | null;
  weather: Schema<"MapWeather"> | null;
  alerts: Schema<"AlertsResponse">["alerts"] | null;
  /** Places where the product trades, with the spot prices of the day on screen. */
  hubs: Schema<"MapHubs"> | null;
  /** Trips that a screen compares, for the preset "sourcing". */
  routes: SourcingRoute[] | null;
  /** Areas of a law that a screen shows, for the preset "specs". */
  areas: AreaMap | null;
  /** What the reader selected anywhere in BARREL, and what the pointer or a list points at. */
  selected: Pick<Hit, "kind" | "id"> | null;
  pointed: Pick<Hit, "kind" | "id"> | null;
}

type Listener<K extends keyof MapInputs> = (value: MapInputs[K]) => void;

export class Inputs {
  private readonly values: MapInputs = {
    product: "DISTILLATE", region: "US", refineries: null, basins: null, gauges: null, runs: null, network: null, measure: null,
    playback: null, scenario: null, storms: null, events: null, weather: null, alerts: null, hubs: null, routes: null, areas: null, selected: null, pointed: null,
  };
  private readonly listeners = new Map<keyof MapInputs, Set<Listener<never>>>();

  /** `changed` runs once after each update, so the map draws a new picture. */
  constructor(private readonly changed: () => void = () => {}) {}

  get<K extends keyof MapInputs>(key: K): MapInputs[K] {
    return this.values[key];
  }

  /** Change one or more inputs. Only listeners of values that really changed are called. */
  set(patch: Partial<MapInputs>) {
    const keys = (Object.keys(patch) as (keyof MapInputs)[]).filter((k) => patch[k] !== undefined && patch[k] !== this.values[k]);
    if (!keys.length) return;
    Object.assign(this.values, Object.fromEntries(keys.map((k) => [k, patch[k]])));
    for (const k of keys) this.listeners.get(k)?.forEach((run) => (run as Listener<typeof k>)(this.values[k] as never));
    this.changed();
  }

  /** Listen to one input. The listener runs now with the present value, and again after each change. Returns "stop". */
  on<K extends keyof MapInputs>(key: K, run: Listener<K>): () => void {
    const set = this.listeners.get(key) ?? new Set();
    this.listeners.set(key, set);
    set.add(run as Listener<never>);
    run(this.values[key]);
    return () => set.delete(run as Listener<never>);
  }
}

/** Line style and wording for a figure from the API. */
export function evidenceOf(dataClass: Schema<"Quantity">["data_class"]): Evidence {
  return dataClass === "REPORTED" || dataClass === "DERIVED" ? "observed" : "estimated";
}
