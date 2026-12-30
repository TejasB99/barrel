import type { WorkspaceMeta } from "@/app/registry";

const meta: WorkspaceMeta = {
  id: "prices", label: "Prices and arbitrage", group: "Market", order: 70, key: "p",
  about: "Spot prices, spreads and cracks, a worksheet for moving a barrel, and fair value for the ULSD spread between New York and the Gulf Coast",
  icon: "M2.5 11.5 6 7.5l2.5 2 5-6M10 3.5h3.5V7M2.5 14h11",
};
export default meta;
