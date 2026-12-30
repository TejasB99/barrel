import type { MapMode } from "../engine/types";

/**
 * How wide a ribbon is. Width follows volume in a straight line: twice the barrels, twice the width. One product has one
 * scale for the whole map and for every month, so ribbons can be compared across the country and through time.
 *
 * The scale differs between products, because crude moves ten times as much as fuel oil. The legend therefore shows it:
 * see `legend()`.
 */
export const WIDTH = {
  /** Thousand barrels a day for each pixel of width, at the scale `at`. The largest movement of a product is about 16 pixels wide. */
  perPixel: {
    TOTAL: 280, CRUDE: 230, GASOLINE: 100, GASOLINE_FIN: 60, GASOLINE_CONV: 60, GASOLINE_RFG: 20, GASOLINE_BC: 100, CBOB: 95, RBOB: 40,
    DISTILLATE: 56, ULSD: 54, DIST_LS: 10, DIST_HS: 10, JET: 36, RESID: 14, ETHANOL: 28, RENEWABLE_DIESEL: 7, BIODIESEL: 3, OTHER_BIOFUELS: 2,
  } as Readonly<Record<string, number>>,
  /** For a product that is not in the list. */
  other: 50,
  at: 0.3,
  /** Ribbons grow with the zoom, but much more slowly than the land, and no further than the scale `until`. */
  growth: 0.36,
  until: 6,
  /** The same straight line in every mode, drawn finer in Terminal and stronger in Flows. */
  modes: { hex: 1, terminal: 0.4, fundamentals: 1, flows: 1.4 } as Readonly<Record<MapMode, number>>,
  /** Space between two ribbons that lie side by side, in pixels at the scale `at`. */
  gap: 1.3,
  /** Where a screen shows only what a model changes: the width of the largest change, in pixels at the scale `at`. */
  change: 20,
} as const;

export const perPixelOf = (product: string) => WIDTH.perPixel[product] ?? WIDTH.other;

/** Pixels of width for one thousand barrels a day. */
export function pixelsPerKbd(product: string, scale: number, mix: Readonly<Record<MapMode, number>>): number {
  const { modes, growth, at, until } = WIDTH;
  const mode = mix.hex * modes.hex + mix.terminal * modes.terminal + mix.fundamentals * modes.fundamentals + mix.flows * modes.flows;
  return (mode * (Math.min(scale, until) / at) ** growth) / perPixelOf(product);
}

/** One line of the legend: a ribbon drawn `pixels` wide, with its volume beside it. */
export interface LegendWidth { kbd: number; pixels: number }

/** Three volumes and their widths at the present scale, largest first. */
export function legend(product: string, scale: number, mode: MapMode): LegendWidth[] {
  const each = pixelsPerKbd(product, scale, { hex: 0, terminal: 0, fundamentals: 0, flows: 0, [mode]: 1 }), top = round(perPixelOf(product) * 12);
  return [top, round(top / 2.5), round(top / 10)].map((kbd) => ({ kbd, pixels: kbd * each }));
}

/** The nearest round figure: 1, 2 or 5 with zeros behind it. */
function round(value: number): number {
  const zeros = 10 ** Math.floor(Math.log10(value));
  return [1, 2, 5, 10].map((k) => k * zeros).reduce((a, b) => (Math.abs(Math.log(b / value)) < Math.abs(Math.log(a / value)) ? b : a));
}

/** Ships are counted, not measured: one for each fixed amount. A busy product takes a larger amount, so the sea stays calm. */
export const SHIPS = { amounts: [50, 75, 100, 150, 200, 250, 300, 400, 500], most: 60 } as const;

/** Thousand barrels a day that one ship stands for. `volumes` holds the volume of every lane at sea. */
export function shipAmount(volumes: readonly number[]): number {
  return SHIPS.amounts.find((amount) => volumes.reduce((n, v) => n + shipsFor(v, amount), 0) <= SHIPS.most) ?? SHIPS.amounts.at(-1)!;
}
export const shipsFor = (kbd: number | null, amount: number) => Math.round((kbd ?? 0) / amount);
