import { describe, expect, it } from "vitest";
import { freshness, helpFor, placeOf, type Problem } from "./freshness";
import type { Meta } from "./meta";

const NOW = Date.parse("2026-12-30T12:00:00-05:00");
const meta = (more: Partial<Meta> = {}) => ({ offline: false, has_key: true, reference_set: null, problems: [], releases: [{ freq: "W", next_release_at: "2026-12-31T10:30:00-05:00" }], ...more }) as unknown as Meta;
const old: Problem = { name: "Degree days", source: "noaa_cpc", since: "2026-12-24", text: "Degree days: the last refresh could not check this source." };

describe("freshness", () => {
  it("never calls the data current while a source is old, and says which one and since when", () => {
    expect(freshness(meta(), NOW)).toMatchObject({ state: "ok", words: "Data is current." });
    expect(freshness(meta({ problems: [old] }), NOW)).toMatchObject({ state: "partial", label: "Not checked since 24 Dec: Degree days" });
    expect(freshness(meta({ problems: [{ ...old, since: null }] }), NOW).label).toBe("Not updated: Degree days");
    expect(freshness(meta({ problems: [old, { ...old, name: "Treasury bill rates" }] }), NOW).label).toBe("2 sources not up to date");
    expect(freshness(meta({ problems: [{ ...old, name: null, source: null, since: null }] }), NOW).label).toBe("Refresh incomplete");
  });
  it("opens the Data screen at the source, or at the checks for a model", () => {
    expect(placeOf(old)).toEqual({ tab: "sources", source: "noaa_cpc" });
    expect(placeOf({ ...old, source: null })).toEqual({ tab: "checks" });
  });
  it("says on release day what helps on this computer", () => {
    const due = { releases: [{ freq: "W", next_release_at: "2026-12-30T10:30:00-05:00" }] as unknown as Meta["releases"] };
    expect(freshness(meta(due), NOW)).toMatchObject({ state: "due", words: "A new report is out. Refresh the data to get it." });
    expect(freshness(meta({ ...due, has_key: false }), NOW).words).toContain("the morning after it comes out");
    expect(helpFor({ offline: true, has_key: true })).toContain("offline");
  });
});
