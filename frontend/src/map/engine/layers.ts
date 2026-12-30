import type { Evidence, MapMode } from "./types";

export type LayerGroup = "Land" | "Industry" | "Movement" | "Market" | "Conditions" | "Names";

export interface LayerInfo {
  /** Name in the layer panel and legend. */
  name: string;
  group: LayerGroup;
  /** On when the map opens. The reader can change it, except for layers with `fixed`. */
  on: boolean;
  /** How strongly each mode shows the layer, 0 to 1. */
  modes: Record<MapMode, number>;
  evidence?: Evidence;
  /** One line for the legend: what the drawing means, and what it does not claim. */
  note?: string;
  /** Part of the base picture, so it has no switch. */
  fixed?: boolean;
  /** A part of another layer. It has a small switch below that one, and shows only while both are on. The layer asks `frame.shown` for it. */
  partOf?: string;
}

const all = { hex: 1, terminal: 1, fundamentals: 1, flows: 1 };
const hexOnly = { hex: 1, terminal: 0, fundamentals: 0, flows: 0 };
const flat = { hex: 0, terminal: 1, fundamentals: 0, flows: 1 };

/**
 * Every layer of the map, in drawing order. The engine, the layer panel and the legend all read this one table.
 * Detail by zoom belongs to each layer; whether a mode shows it belongs here.
 */
export const LAYERS = {
  // The flat map brings its own water, so the hexagon sea would be drawn for nothing there.
  sea: { name: "Sea", group: "Land", on: true, fixed: true, modes: { hex: 1, terminal: 0, fundamentals: 1, flows: 0 } },
  flatland: { name: "Land", group: "Land", on: true, fixed: true, modes: flat },
  tiles: { name: "Terrain", group: "Land", on: true, fixed: true, modes: { hex: 1, terminal: 0, fundamentals: 1, flows: 0 },
    note: "Each large hexagon covers about 1,500 km². Cover and height come from land-cover and elevation surveys." },
  relief: { name: "Mountains and hills", group: "Land", on: true, modes: hexOnly },
  plants: { name: "Forests and fields", group: "Land", on: true, modes: hexOnly },
  measure: { name: "Regional measure", group: "Market", on: true, modes: { hex: 0, terminal: 1, fundamentals: 1, flows: 0 }, evidence: "observed",
    note: "One value for each reporting region. Every hexagon in a region has the same colour." },
  areas: { name: "Legal areas", group: "Market", on: true, fixed: true, modes: flat,
    note: "Areas of a law, by county, on the screen about gasoline rules. They are not reporting regions." },
  rivers: { name: "Rivers", group: "Land", on: true, modes: { hex: 1, terminal: 0.7, fundamentals: 0, flows: 0.5 } },
  borders: { name: "Borders", group: "Land", on: true, modes: all },
  stateLines: { name: "states", group: "Land", on: true, partOf: "borders", modes: all },
  regionLines: { name: "regions", group: "Land", on: true, partOf: "borders", modes: all },

  waterways: { name: "Waterways for petroleum", group: "Industry", on: false, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed",
    note: "Width follows the crude oil and products that each stretch carried in 2023, both ways together. Dotted lines only join places across open water." },
  pipelines: { name: "Pipelines", group: "Industry", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed",
    note: "Routes from public maps. Movement is drawn only where a source states the direction." },
  productLines: { name: "products", group: "Industry", on: true, partOf: "pipelines", modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 } },
  crudeLines: { name: "crude", group: "Industry", on: true, partOf: "pipelines", modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 } },
  gasLines: { name: "gas liquids", group: "Industry", on: true, partOf: "pipelines", modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 } },
  basins: { name: "Oil fields", group: "Industry", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 0 }, evidence: "illustrative",
    note: "On the hexagon map one pumpjack stands for 100,000 b/d of the crude output of its basin, and its position inside the field is illustrative. The flat map shows the outlines of the fields." },
  platforms: { name: "Offshore platforms", group: "Industry", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 0.6 }, evidence: "observed" },
  ports: { name: "Petroleum ports and docks", group: "Industry", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed" },
  terminals: { name: "Tank terminals", group: "Industry", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 0.6 }, evidence: "observed",
    note: "Terminals for products and crude, and the Strategic Petroleum Reserve. Size follows storage capacity where a source gives it." },
  rail: { name: "Rail terminals", group: "Industry", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 0.6 }, evidence: "observed" },
  biofuels: { name: "Ethanol and biofuel plants", group: "Industry", on: false, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 0 }, evidence: "observed" },
  refineries: { name: "Refineries", group: "Industry", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0.8, flows: 1 }, evidence: "observed",
    note: "Size follows reported crude capacity. The units shown are units the plant reports; their arrangement is illustrative. Lamps follow the utilization of the whole region, and a dark plant is idle or closed." },

  storage: { name: "Regional stock levels", group: "Market", on: true, modes: { hex: 1, terminal: 0, fundamentals: 1, flows: 0 }, evidence: "observed",
    note: "Each tank group shows the whole region's reported stocks against its own ten-year range. It does not show one site." },
  flows: { name: "Movements between regions", group: "Movement", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed",
    note: "Volumes are reported by region. The path drawn between regions is illustrative." },
  trade: { name: "Imports and exports", group: "Movement", on: true, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed",
    note: "Volumes are reported by region and country. Sea lanes are illustrative." },
  tankers: { name: "Tankers", group: "Movement", on: true, modes: { hex: 1, terminal: 0, fundamentals: 0, flows: 1 }, evidence: "illustrative",
    note: "Ships show how much trade moves on a lane. They are not real vessels or live positions." },
  sourcing: { name: "Sourcing options", group: "Movement", on: true, fixed: true, modes: all, evidence: "estimated",
    note: "Trips that the Marginal Barrel compares. None has sailed, and the paths are illustrative." },
  scenario: { name: "Scenario impact", group: "Market", on: true, modes: all, evidence: "estimated",
    note: "Results of the active scenario. They are model output, not observations." },
  storms: { name: "Storm tracks", group: "Movement", on: false, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed" },
  weather: { name: "Weather alerts", group: "Conditions", on: false, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed",
    note: "Alerts of the National Weather Service that are in effect now, one sign for each state and kind of hazard. They say nothing about any plant." },
  alerts: { name: "Unusual figures", group: "Conditions", on: false, modes: all, evidence: "observed",
    note: "A triangle at each region with a figure far outside its usual range for the time of year. It points up for above and down for below normal." },
  events: { name: "Disruptions and events", group: "Conditions", on: false, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed",
    note: "Storms, outages, closures and other events from BARREL's library, each with a dated source. Some events are missing, and BARREL does not say that an event caused a move." },
  hubs: { name: "Market hubs and prices", group: "Market", on: false, modes: { hex: 1, terminal: 1, fundamentals: 0, flows: 1 }, evidence: "observed",
    note: "Places where barrels trade. EIA publishes a daily spot price for a few of them, and the others say that they have none. A price location can cover many sites." },
  names: { name: "Place names", group: "Names", on: true, modes: all },
  stateNames: { name: "states", group: "Names", on: true, partOf: "names", modes: all },
  cityNames: { name: "cities", group: "Names", on: true, partOf: "names", modes: all },
  waterNames: { name: "waters", group: "Names", on: true, partOf: "names", modes: all },
} satisfies Record<string, LayerInfo>;

export type LayerId = keyof typeof LAYERS;
