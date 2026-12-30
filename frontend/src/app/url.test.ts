import { describe, expect, it, vi } from "vitest";
vi.stubGlobal("location", { pathname: "/", search: "" });
import { DEFAULTS, useApp } from "./store";
import { formatUrl, parseUrl } from "./url";

describe("address bar", () => {
  it("returns to the same view", () => {
    const s = { ...DEFAULTS, workspace: "balance", product: "GASOLINE", region: "P3", freq: "W" as const, at: "2017-09-01", asOf: "2017-09-07", mode: "scenario" as const,
      params: { row: "imports", vs: "P1" } };
    const url = new URL(formatUrl(s), "http://x");
    expect(parseUrl(url.pathname, url.search)).toEqual(s);
  });
  it("keeps the default view short", () => expect(formatUrl(DEFAULTS)).toBe("/overview"));
  it("ignores malformed values", () => {
    const s = parseUrl("/balance", "?p=<script>&at=yesterday&mode=gambling&__proto__=x&ROW=1");
    expect([s.product, s.at, s.mode, s.params]).toEqual([DEFAULTS.product, null, "historical", {}]);
  });
  it("takes only days that exist, and goes no further back than the data allows", () => {
    const dates = (query: string) => { const s = parseUrl("/balance", query); return [s.at, s.asOf]; };
    expect(dates("?at=2026-99-99&asof=2025-02-31")).toEqual([null, null]);
    expect(dates("?at=2024-02-29&asof=1950-01-01")).toEqual(["2024-02-29", null]);
    expect(dates("?at=1984-03-31&asof=2025-03-10")).toEqual(["1984-03-31", "2025-03-10"]);
  });
  it("drops a workspace's own settings when another workspace opens", () => {
    useApp.getState().set({ workspace: "balance", params: { row: "imports" } });
    useApp.getState().open("balance", { region: "P2" });
    expect(useApp.getState().params).toEqual({ row: "imports" });
    useApp.getState().open("flows");
    expect(useApp.getState().params).toEqual({});
  });
});
