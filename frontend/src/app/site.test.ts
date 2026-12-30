import { describe, expect, it } from "vitest";
import type { SiteStatus } from "@/api/snapshot";
import { ago, freshnessOf } from "./site";

const NOW = Date.parse("2026-12-30T18:00:00Z");
const status = (more: Partial<SiteStatus> = {}): SiteStatus => ({
  saved: "v20261230T001625Z-3f9c1a2b", dataset: "v20261230T001625Z", refreshed_at: "2026-12-30T16:00:00Z", checked_at: "2026-12-30T16:00:00Z",
  covers: { week: "2026-12-25", month: "2026-10-31" }, failed: null, built_at: "2026-12-30T16:10:00Z", commit: null, ...more,
});
const failed = { at: "2026-12-30T17:00:00Z", step: "Download from EIA", reason: "EIA did not answer." };

describe("the state of the data on the public site", () => {
  it("is quiet when all is well", () => {
    expect(freshnessOf(status(), false, NOW)).toMatchObject({ state: "ok", label: "" });
    expect(freshnessOf(status({ refreshed_at: "2026-12-24T16:00:00Z" }), false, NOW).words).toBe("EIA had nothing newer at the last check.");
  });
  it("says that the last refresh failed, and which figures are on screen", () => {
    const f = freshnessOf(status({ failed }), false, NOW);
    expect(f).toMatchObject({ state: "partial", label: "Last refresh failed" });
    expect(f.words).toContain("30 Dec 2026");
  });
  it("notices by itself that nobody has looked for three days", () => {
    expect(freshnessOf(status({ checked_at: "2026-12-27T18:30:00Z" }), false, NOW).state).toBe("ok");
    const f = freshnessOf(status({ checked_at: "2026-12-27T17:30:00Z", failed }), false, NOW);
    expect(f).toMatchObject({ state: "old", label: "Not checked since 27 Dec" });
    expect(f.words).toContain("for 3 days. The last try failed: EIA did not answer.");
  });
  it("says that a newer report is out, until something worse is to be told", () => {
    const next = ["2026-12-30T17:30:00Z", "2026-12-31T17:00:00Z"];
    expect(freshnessOf(status(), false, NOW, next)).toMatchObject({ state: "due", label: "New report is due" });
    expect(freshnessOf(status(), false, NOW - 3_600_000, next).state).toBe("ok");
    expect(freshnessOf(status({ failed }), false, NOW, next).label).toBe("Last refresh failed");
  });
  it("does not claim anything when it cannot read the status", () => {
    expect(freshnessOf(null, false, NOW).label).toBe("");
    expect(freshnessOf(null, true, NOW).label).toBe("Freshness unknown");
  });
  it("gives a time in the unit that a person would use", () => {
    expect([20_000, 60_000, 59 * 60_000, 3_600_000, 47 * 3_600_000, 48 * 3_600_000].map(ago)).toEqual(["just now", "1 minute ago", "59 minutes ago", "1 hour ago", "47 hours ago", "2 days ago"]);
  });
});
