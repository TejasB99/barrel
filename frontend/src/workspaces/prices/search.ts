import { get } from "@/api/client";
import type { SearchItem, SearchSource } from "@/app/search";
import { useApp } from "@/app/store";
import type { Row } from "./data";

const show = (params: Record<string, string>) => useApp.getState().open("prices", { params });
const item = (r: Row): SearchItem => ({ id: r.id, label: r.name, hint: r.kind === "spread" ? "spread" : (r.place ?? "imported by you"), words: `${r.short} ${r.formula ?? ""} price ${r.unit}`, run: () => show({ row: r.id }) });
/** Views that a trader looks for by what they do or hold. */
const VIEWS: SearchItem[] = [
  { id: "arbitrage", label: "Arbitrage worksheet", hint: "landed cost and margin", words: "arb freight landed cost margin break-even netback transit storage interest losses forward", run: () => show({ tab: "arbitrage" }) },
  { id: "fair", label: "Fair value of the NYH \u2212 USGC ULSD spread", hint: "model against spread", words: "model estimate regression residual drivers", run: () => show({ tab: "fair" }) },
  { id: "lease", label: "Crude at the lease: LLS, Mars, ANS and others", hint: "monthly averages", words: "light louisiana sweet HLS heavy mars WTS west texas sour wyoming alaska north slope first purchase wellhead gulf coast price", run: () => show({ below: "lease" }) },
  { id: "premium", label: "Premium gasoline at the pump", hint: "weekly averages", words: "regular retail grade price", run: () => show({ below: "premium" }) },
];

/** What the public edition has in the place of spot prices: prices at the pump by region, and averages for the country. */
const PUMP: SearchItem[] = [
  { id: "regular", label: "Regular gasoline at the pump", hint: "weekly averages", words: "retail price region state california", run: () => show({ below: "regular" }) },
  { id: "diesel", label: "Diesel at the pump", hint: "weekly averages", words: "retail price region state california", run: () => show({ below: "diesel" }) },
];
const average = (r: { id: string; name: string }): SearchItem => ({ id: `average-${r.id}`, label: `${r.name}, US average`, hint: "monthly averages", words: "price wholesale outlook steo crack margin", run: () => show({ row: r.id }) });

/** Every price and spread on the board, and the views beside it. */
export default {
  group: "Prices and spreads",
  load: async () => {
    const [board, spreads] = await Promise.all([get("/api/prices/board"), get("/api/prices/spreads")]);
    if (board.missing) return [...VIEWS.filter((v) => v.id !== "fair"), ...PUMP, ...(board.context.find((t) => t.id === "wholesale")?.rows ?? []).map(average), ...board.imports.map(item)];
    return [...VIEWS, ...[...board.groups, ...spreads.groups].flatMap((g) => g.rows).concat(board.imports).map(item)];
  },
} satisfies SearchSource;
