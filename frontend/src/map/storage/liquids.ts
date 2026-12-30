import { productColour, type Token } from "../../ui/colour";

/** The product colours of `styles/tokens.css`. The map cannot read CSS, so they stand here once more, and a test compares both. */
export const LIQUIDS: Readonly<Partial<Record<Token, string>>> = {
  "--p-distillate": "#1fa3b3", "--p-gasoline": "#c98a1e", "--p-jet": "#9b82ea", "--p-crude": "#c4683a", "--p-ulsd": "#3d8fe0", "--p-ethanol": "#7e9b2f", "--p-resid": "#c06bc0",
};

/** Colour of a product in a tank. A product without a colour of its own is grey. */
export const liquidOf = (product: string) => LIQUIDS[productColour(product)] ?? "#8d98a1";
