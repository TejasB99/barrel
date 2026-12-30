import { expect, it } from "vitest";
import type { WorkspaceMeta } from "./registry";

const metas = Object.entries(import.meta.glob<{ default: WorkspaceMeta }>("../workspaces/*/meta.ts", { eager: true })).map(([path, m]) => ({ folder: path.split("/").at(-2)!, ...m.default }));

it("gives every workspace its own name, its own shortcut and its own place in its group of the navigation", () => {
  const own: Record<string, (m: WorkspaceMeta) => string> = { id: (m) => m.id, label: (m) => m.label, key: (m) => m.key, place: (m) => `${m.group} ${m.order}` };
  for (const [what, of] of Object.entries(own)) {
    const shared = metas.filter((a) => metas.some((b) => a !== b && of(a) === of(b))).map((m) => `${m.folder} (${of(m)})`);
    expect(shared, `workspaces that share the same ${what}`).toEqual([]);
  }
});

it("describes every workspace for the navigation, the search box and the shortcut list", () => {
  // Links between screens use the name of the folder, and G with one letter opens a screen.
  expect(metas.filter((m) => m.id !== m.folder || !/^[a-z]$/.test(m.key) || !m.icon || !m.about || m.label.length > 26).map((m) => m.folder), "workspaces with an incomplete meta.ts").toEqual([]);
});
