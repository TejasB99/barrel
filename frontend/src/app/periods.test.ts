import { describe, expect, it } from "vitest";
import { daysBetween, periodAt, shownPeriod, stepPeriod, today } from "./periods";

describe("reporting periods", () => {
  it("finds the last month that had ended", () => {
    expect(periodAt("2026-09-30", "M")).toBe("2026-09-30");
    expect(periodAt("2026-09-29", "M")).toBe("2026-08-31");
    expect(periodAt("2024-03-01", "M")).toBe("2024-02-29");
  });
  it("finds the last Friday", () => {
    expect(periodAt("2026-12-18", "W")).toBe("2026-12-18");
    expect(periodAt("2026-12-24", "W")).toBe("2026-12-18");
    expect(periodAt("2026-09-30", "W")).toBe("2026-09-25");
  });
  it("steps across years, short months and leap days", () => {
    expect(stepPeriod("2026-01-31", "M", -1)).toBe("2025-12-31");
    expect(stepPeriod("2026-01-31", "M", 1)).toBe("2026-02-28");
    expect(stepPeriod("2024-01-31", "M", 1)).toBe("2024-02-29");
    expect(stepPeriod("2027-01-01", "W", -1)).toBe("2026-12-25");
  });
  it("never goes past the latest published period", () => {
    expect(shownPeriod(null, "2026-09-30", "M")).toBe("2026-09-30");
    expect(shownPeriod("2030-01-31", "2026-09-30", "M")).toBe("2026-09-30");
    expect(shownPeriod("2017-09-01", "2026-12-18", "W")).toBe("2017-09-01");
  });
  it("counts days", () => expect(daysBetween("2026-02-28", "2026-03-31")).toBe(31));
  it("takes today from the reader's own calendar, early and late in the day", () => {
    expect([today(new Date(2026, 11, 29, 0, 1)), today(new Date(2026, 11, 29, 23, 59))]).toEqual(["2026-12-29", "2026-12-29"]);
  });
});
