/** The name of a colour in `styles/tokens.css`. Components and charts accept nothing else, so no colour is ever written twice. */
export type Token = `--${string}`;

const PRODUCTS: Record<string, Token> = {
  DISTILLATE: "--p-distillate", DIST_LS: "--p-distillate", DIST_HS: "--p-distillate", ULSD: "--p-ulsd",
  GASOLINE: "--p-gasoline", GASOLINE_FIN: "--p-gasoline", GASOLINE_BC: "--p-gasoline", GASOLINE_RFG: "--p-gasoline", GASOLINE_CONV: "--p-gasoline", RBOB: "--p-gasoline", CBOB: "--p-gasoline",
  JET: "--p-jet", CRUDE: "--p-crude", RESID: "--p-resid",
  ETHANOL: "--p-ethanol", RENEWABLE_DIESEL: "--p-ethanol", BIODIESEL: "--p-ethanol", OTHER_BIOFUELS: "--p-ethanol",
};

/** Each product keeps one colour on every screen. */
export const productColour = (product: string): Token => PRODUCTS[product] ?? "--ink-2";

/** For lines that are not products, such as countries. The order passed the colour-blind and contrast checks, so use it from the start. */
export const SERIES: Token[] = ["--p-distillate", "--p-gasoline", "--p-jet", "--p-crude", "--p-ulsd", "--p-ethanol", "--p-resid"];
export const seriesColour = (index: number): Token => SERIES[index % SERIES.length]!;

/** Seven steps from far below normal to far above it. */
export const DEVIATION: Token[] = ["--dev-1", "--dev-2", "--dev-3", "--dev-4", "--dev-5", "--dev-6", "--dev-7"];
/** Six steps from small to large. */
export const MAGNITUDE: Token[] = ["--mag-1", "--mag-2", "--mag-3", "--mag-4", "--mag-5", "--mag-6"];

/**
 * Colour for a distance from normal. `limit` is where the strongest colour starts, for example 30 for 30%.
 * The middle step is grey, so an ordinary reading never looks like a signal.
 */
export function deviationColour(value: number | null | undefined, limit: number): Token | null {
  if (value === null || value === undefined || !Number.isFinite(value)) return null;
  const step = Math.round((Math.max(-1, Math.min(1, value / limit)) * 3)) + 3;
  return DEVIATION[step]!;
}

export function magnitudeColour(value: number | null | undefined, max: number): Token | null {
  if (value === null || value === undefined || !Number.isFinite(value) || max <= 0) return null;
  return MAGNITUDE[Math.max(0, Math.min(5, Math.floor((Math.abs(value) / max) * 6)))]!;
}

const literal = new Map<Token, string>();
/** The colour itself, for charts and the map, which cannot read CSS variables. */
export function paint(token: Token): string {
  let value = literal.get(token);
  if (!value) {
    value = getComputedStyle(document.documentElement).getPropertyValue(token).trim();
    if (!value) throw new Error(`There is no colour called ${token} in tokens.css.`);
    literal.set(token, value);
  }
  return value;
}

/** Black or white text, whichever reads better on a filled cell. */
export function inkOn(token: Token): Token {
  const hex = paint(token).replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => { const c = parseInt(hex.slice(i, i + 2), 16) / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.24 ? "--bg-0" : "--ink-1";
}
