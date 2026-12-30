import { describe, expect, it } from "vitest";
import { patchOf } from "./links";
import type { Meta } from "./meta";

const meta = { releases: [{ freq: "W", period: "2026-12-18" }, { freq: "M", period: "2026-09-30" }] } as unknown as Meta;
const link = { workspace: "flows", label: "Open flows", product: "CRUDE", region: "P3", freq: "M" as const, at: "2026-09-30", params: { corridor: "P3>THA" } as Record<string, string> };

describe("a link from the server", () => {
  it("stays on the latest period instead of naming its date", () => {
    expect(patchOf(link, meta)).toEqual({ product: "CRUDE", region: "P3", freq: "M", at: null, refinery: null, params: { corridor: "P3>THA" } });
    expect(patchOf({ ...link, at: "2017-08-31" }, meta).at).toBe("2017-08-31");
  });

  it("gives a refinery its own place in the shared state", () => {
    expect(patchOf({ ...link, workspace: "refineries", params: { refinery: "corpus-christi-citgo-tx" } }, meta)).toMatchObject({ refinery: "corpus-christi-citgo-tx", params: {} });
  });
});
