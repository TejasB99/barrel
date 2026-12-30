import type { WorkspaceMeta } from "@/app/registry";

const meta: WorkspaceMeta = {
  id: "signals", label: "Market signals", group: "Analysis", order: 110, key: "t",
  about: "How tight each market is, which figures are unusual, what state a market is in, and the past weeks most like this one. Anomalies, regimes, analogs.",
  icon: "M1.5 9h3l2-5.5 3 9 2-5h3",
};
export default meta;
