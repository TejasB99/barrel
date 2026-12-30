import { EARLIEST, isDay } from "./periods";
import { DEFAULTS, useApp, type Freq, type Mode, type Shared } from "./store";

const SHORT = { product: "p", region: "r", freq: "f", at: "at", asOf: "asof", mode: "mode", refinery: "refinery", scenario: "scenario" } as const;
const TAKEN = new Set<string>(Object.values(SHORT));
/** The folder of the web address that BARREL stands in: "/" on a computer, and perhaps "/barrel/" on a public host. */
const BASE = import.meta.env.BASE_URL;

/** Read shared state from an address. Anything unknown or malformed falls back to the default. */
export function parseUrl(pathname: string, search: string): Shared {
  const q = new URLSearchParams(search);
  const text = (k: keyof typeof SHORT) => q.get(SHORT[k]);
  const id = (k: "product" | "region", fallback: string) => (/^[A-Z0-9_]+$/.test(text(k) ?? "") ? text(k)! : fallback);
  const date = (k: "at" | "asOf", from = "") => { const t = text(k); return isDay(t) && t >= from ? t : null; };
  const mode = text("mode") as Mode | null;
  // Whatever is left belongs to the workspace. It decides what the values mean.
  const params = Object.fromEntries([...q].filter(([k, v]) => !TAKEN.has(k) && /^[a-z][a-z0-9-]*$/.test(k) && v !== "" && v.length <= 2000));
  return {
    workspace: /^([a-z-]+)/.exec(pathname.startsWith(BASE) ? pathname.slice(BASE.length) : "")?.[1] ?? DEFAULTS.workspace,
    product: id("product", DEFAULTS.product), region: id("region", DEFAULTS.region), freq: (text("freq") === "W" ? "W" : "M") as Freq,
    at: date("at"), asOf: date("asOf", EARLIEST), mode: mode && ["historical", "forecast", "scenario"].includes(mode) ? mode : DEFAULTS.mode,
    refinery: text("refinery"), scenario: text("scenario"), params,
  };
}

export function formatUrl(s: Shared): string {
  const q = new URLSearchParams();
  for (const [key, short] of Object.entries(SHORT) as [keyof typeof SHORT, string][]) {
    const value = s[key];
    if (value !== null && value !== DEFAULTS[key]) q.set(short, value);
  }
  for (const key of Object.keys(s.params).sort()) q.set(key, s.params[key]!);
  const text = q.toString();
  return `${BASE}${s.workspace}${text ? `?${text}` : ""}`;
}

/**
 * Keep the address bar and shared state in step. Changing workspace adds a history entry; other changes replace it.
 * `known` swaps a workspace that does not exist for one that does, without leaving a dead entry in the history.
 * `say` tells the reader when a past date in the address cannot be shown. Today's figures must never pass for older ones.
 */
export function connectUrl(known: (workspace: string) => string = (w) => w, say: (message: string) => void = () => undefined): () => void {
  const back = () => {
    const s = parseUrl(location.pathname, location.search), past = new URLSearchParams(location.search).get(SHORT.asOf);
    if (past && !s.asOf) say(`BARREL cannot go back to "${past}". This is the view of today.`);
    const { set, context, selectRefinery, closeContext } = useApp.getState();
    set({ ...s, workspace: known(s.workspace) });
    if (s.refinery) selectRefinery(s.refinery);
    else if (context?.kind === "refinery") closeContext();
  };
  back();
  history.replaceState(null, "", formatUrl(useApp.getState()));
  addEventListener("popstate", back);
  const stop = useApp.subscribe((s, old) => {
    const next = formatUrl(s);
    if (next === location.pathname + location.search) return;
    if (s.workspace !== old.workspace) history.pushState(null, "", next);
    else history.replaceState(null, "", next);
  });
  return () => { removeEventListener("popstate", back); stop(); };
}
