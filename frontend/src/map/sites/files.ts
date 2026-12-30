/**
 * The static files behind the physical system. `docs/research/geodata.md` describes their fields, dates and gaps, and
 * `data/geo/manifest.json` their sources. Each file is read once, when the first layer that needs it is on screen.
 */
import { mapFile } from "@/api/files";

type Position = readonly number[];
export interface Feature<P> {
  properties: P;
  geometry: { type: string; coordinates: unknown };
}

export interface PipelineFields {
  system: string;
  name: string;
  operator: string;
  product: "products" | "crude" | "hgl";
  miles: number;
  system_miles: number;
}
export interface ProductTerminalFields {
  name: string;
  operator: string;
  state: string;
  capacity_bbl?: number;
  products?: string;
  modes?: string;
  /** "BTS" when capacity, products and modes come from the Bureau of Transportation Statistics. */
  details_from?: string;
  position_note?: string;
}
export interface CrudeTerminalFields {
  name: string;
  operator: string;
  town: string;
  state: string;
  capacity_bbl?: number;
  products?: string;
  modes?: string;
}
export interface RailFields { name: string; town: string; state: string; handling: string; station_type: string; facility: string }
export interface ReserveFields { name: string; place: string; capacity_mmbbl: number; caverns: number; max_drawdown_mbd: number }
export interface PlantFields {
  name: string;
  operator: string;
  town: string;
  state: string;
  capacity_mmgal_y?: number;
  capacity_mbd?: number;
  /** "town" when only the town is known, so the point is approximate. */
  position: "site" | "town";
  note?: string;
}
export interface PortFields {
  name: string;
  state: string;
  type: "coastal" | "internal" | "great lakes";
  total_mst: number;
  imports_mst?: number;
  exports_mst?: number;
  petroleum_channel_mst?: number;
  petroleum_docks?: number;
}
export interface DockFields {
  name: string;
  town: string;
  state: string;
  port?: string | null;
  crude: boolean;
  products: boolean;
  trade: string;
  depth_ft?: number | null;
  berth_ft?: number | null;
}
export interface PlatformFields {
  id: string;
  name: string;
  named?: boolean;
  waters: "Gulf" | "Pacific";
  area_name?: string;
  block: string;
  type: string;
  floating?: boolean;
  water_depth_ft: number;
  installed: number;
  operator?: string;
}
export interface FieldFields {
  id: string;
  name: string;
  kind: "play" | "basin";
  basin?: string;
  states: string[];
  /** Id of the producing area in `inputs.basins`. */
  output_area: string;
  oil_series?: string;
  label: [number, number];
}

const FILES = {
  productLines: "infra/product_pipelines.geojson",
  crudeLines: "infra/crude_pipelines.geojson",
  hglLines: "infra/hgl_pipelines.geojson",
  productTerminals: "infra/product_terminals.geojson",
  crudeTerminals: "infra/crude_terminals.geojson",
  rail: "infra/crude_rail_terminals.geojson",
  reserve: "infra/spr_sites.geojson",
  ethanol: "infra/ethanol_plants.geojson",
  biodiesel: "infra/biodiesel_plants.geojson",
  renewableDiesel: "infra/renewable_diesel_plants.geojson",
  platforms: "infra/offshore_platforms.geojson",
  fields: "infra/oil_fields.geojson",
  ports: "water/principal_ports.geojson",
  docks: "water/petroleum_docks.geojson",
  waterways: "water/waterways.geojson",
  /** The rivers that the terrain draws. The browser has the file already. */
  rivers: "base/rivers.geojson",
} as const;

interface Fields {
  productLines: PipelineFields; crudeLines: PipelineFields; hglLines: PipelineFields;
  productTerminals: ProductTerminalFields; crudeTerminals: CrudeTerminalFields; rail: RailFields; reserve: ReserveFields;
  ethanol: PlantFields; biodiesel: PlantFields; renewableDiesel: PlantFields;
  platforms: PlatformFields; fields: FieldFields; ports: PortFields; docks: DockFields; waterways: { name: string; kind: string };
  /** `rank` is 1 for the Mississippi and 9 for the smallest. */
  rivers: { name?: string; rank: number };
}

const loading = new Map<string, Promise<Feature<never>[]>>();

/** Relative to the page, so the map also works in a sub-folder of a plain web host. */
export function load<K extends keyof typeof FILES>(key: K): Promise<Feature<Fields[K]>[]> {
  let answer = loading.get(key);
  if (!answer) {
    const file = FILES[key];
    answer = mapFile(file).then(async (reply) => {
      if (!reply.ok) throw new Error(`Could not load ${file} (${reply.status}).`);
      return ((await reply.json()) as { features: Feature<never>[] }).features;
    });
    // A failed download may succeed later, so it must not be remembered.
    answer.catch(() => loading.delete(key));
    loading.set(key, answer);
  }
  return answer as unknown as Promise<Feature<Fields[K]>[]>;
}

export const pointOf = ({ geometry }: Feature<unknown>) => geometry.coordinates as Position;
export const linesOf = ({ geometry: { type, coordinates } }: Feature<unknown>) =>
  (type === "LineString" ? [coordinates] : type === "MultiLineString" ? coordinates : []) as Position[][];
export const polygonsOf = ({ geometry: { type, coordinates } }: Feature<unknown>) =>
  (type === "Polygon" ? [coordinates] : type === "MultiPolygon" ? coordinates : []) as Position[][][];
