import type { WorkspaceMeta } from "@/app/registry";

const meta: WorkspaceMeta = {
  id: "flows", label: "Physical flows", group: "Market", order: 40, key: "f",
  about: "Who supplies whom: movements between regions, imports by origin, exports by destination, and how much each region depends on others.",
  icon: "M2 3.5h2.5c4 0 3.5 4.5 7 4.5H14M2 12.5h2.5c4 0 3.5-4.5 7-4.5M11.5 5.5 14 8l-2.5 2.5",
};
export default meta;
