import type { WorkspaceMeta } from "@/app/registry";

export default {
  id: "forecasts", label: "Forecasts", group: "Analysis", order: 80, key: "e",
  about: "The next EIA report, the weeks and months ahead, and how good past forecasts have been",
  // History, then three ways it can go.
  icon: "M1.5 10.5 4.5 8 7.5 9.5M7.5 9.5 14.5 3M7.5 9.5 14.5 8M7.5 9.5 14.5 13",
} satisfies WorkspaceMeta;
