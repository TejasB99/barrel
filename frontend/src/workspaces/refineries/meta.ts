import type { WorkspaceMeta } from "@/app/registry";

const meta: WorkspaceMeta = {
  id: "refineries", label: "Refineries", group: "Market", order: 60, key: "r",
  about: "Every US refinery: units, owner, reported events and what stands nearby, a process model of what each plant can make, its margin, and how close the model comes to EIA's yields. Outage, FCC, coker, hydrocracker, crack.",
  // A tall tower and a low one, with the line between them.
  icon: "M2 13.5h12M4 13.5V3h3v10.5M10 13.5V7h3v6.5M7 5.5h1.5V10H10",
};
export default meta;
