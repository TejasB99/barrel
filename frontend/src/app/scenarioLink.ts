import { create } from "zustand";
import type { Scenario } from "./scenario";
import { DEFAULTS, useApp } from "./store";
import { formatUrl } from "./url";

/**
 * A scenario inside a link, so that it opens in another browser as well. On the public site a scenario of the reader's own
 * lives in one browser only, so its id alone leads nowhere else.
 *
 * It stands behind the `#`. A browser keeps that part to itself, so the company that hosts the site never sees the figures.
 */
const MARK = "#scenario=";
/** Longer than any scenario that somebody types. What is longer is damaged or made to harm. */
const MOST = 60_000;

/** `origin` is the date of the latest stocks when the dates were chosen. A link that is opened later moves them, as BARREL does for its own copies. */
export interface Passed { spec: Scenario; origin: string }

/** Text with letters and figures of any alphabet, in the 64 characters that an address may hold. */
export function pack({ spec, origin }: Passed): string {
  const bytes = new TextEncoder().encode(JSON.stringify({ origin, spec }));
  let text = "";
  for (const b of bytes) text += String.fromCharCode(b);
  return btoa(text).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

/** What a link holds, or null if it was cut or changed on the way. The server or the engine checks every input again. */
export function unpack(text: string): Passed | null {
  try {
    const bytes = Uint8Array.from(atob(text.slice(0, MOST).replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
    const x = JSON.parse(new TextDecoder().decode(bytes)) as Partial<Passed> | null, spec = x?.spec;
    const isWhole = !!spec && typeof spec.name === "string" && Array.isArray(spec.shocks) && typeof spec.horizon_days === "number" && /^\d{4}-\d{2}-\d{2}$/.test(x?.origin ?? "");
    return isWhole ? { spec, origin: x!.origin! } : null;
  } catch {
    return null;
  }
}

/** The address that opens this scenario for the same product and region. */
export function linkTo(passed: Passed): string {
  const { product, region, freq } = useApp.getState();
  return `${location.origin}${formatUrl({ ...DEFAULTS, product, region, freq, workspace: "scenarios" })}${MARK}${pack(passed)}`;
}

const inAddress = () => (typeof location !== "undefined" && location.hash.startsWith(MARK) ? location.hash.slice(MARK.length) : null);

/** The scenario that came with the address and that no screen has opened yet. It is read here at once, because the address loses it as soon as the shared state is written into it. */
export const usePassed = create<{ text: string | null }>()(() => ({ text: inAddress() }));
if (typeof window !== "undefined") addEventListener("hashchange", () => { const text = inAddress(); if (text) usePassed.setState({ text }); });
