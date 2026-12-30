import type { WorkspaceMeta } from "@/app/registry";

const meta: WorkspaceMeta = {
  id: "about", label: "About this site", group: "Tools", order: 160, key: "w", onlyOnSite: true,
  about: "What this public edition of BARREL is, how fresh its figures are, what it leaves out, and who made the data and the software in it. Credits, licences, code, privacy.",
  icon: "M8 14.2A6.2 6.2 0 1 0 8 1.8a6.2 6.2 0 0 0 0 12.4ZM8 7.3v3.9M8 4.8v.1",
};
export default meta;
