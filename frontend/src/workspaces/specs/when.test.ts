import { describe, expect, it } from "vitest";
import { blockOf, dayAt, inYear, onDay, openingDay, placeOf, stepMonth, stepTurn } from "./when";

describe("the axis of a year", () => {
  it("finds every day where it was drawn, in a leap year too", () => {
    for (const [year, days] of [[2027, 365], [2028, 366]] as const) {
      for (let i = 0; i < days; i++) {
        const day = dayAt((i + 0.5) / days, year);
        expect(dayAt(placeOf(day, year) + 1e-9, year)).toBe(day);
      }
      expect([dayAt(0, year), dayAt(1, year), dayAt(-3, year)]).toEqual([`${year}-01-01`, `${year}-12-31`, `${year}-01-01`]);
    }
  });

  it("counts the last day of a rule, and cuts one that starts or ends in another year", () => {
    expect(blockOf({ start: "2027-01-01", end: "2027-12-31" }, 2027)).toEqual({ left: "0.000%", width: "100.000%" });
    expect(blockOf({ start: "2027-09-16", end: "2027-09-16" }, 2027).width).toBe(`${(100 / 365).toFixed(3)}%`);
    expect(blockOf({ start: "2026-12-01", end: "2027-01-15" }, 2027)).toEqual({ left: "0.000%", width: `${(1500 / 365).toFixed(3)}%` });
  });
});

describe("steps", () => {
  it("keeps the day of the month where the month has it", () => {
    expect(["2027-07-15", "2027-03-31", "2027-12-05", "2028-01-31"].map((d) => stepMonth(d, 1))).toEqual(["2027-08-15", "2027-04-30", "2028-01-05", "2028-02-29"]);
    expect(stepMonth("2027-01-31", -1)).toBe("2026-12-31");
    expect([inYear("2028-02-29", 2027), inYear("2028-02-29", 2032), inYear("2027-07-15", 2016)]).toEqual(["2027-02-28", "2032-02-29", "2016-07-15"]);
  });

  it("goes from one change of a limit to the next, and over the turn of the year", () => {
    const turns = [{ date: "2027-01-16" }, { date: "2027-05-01" }, { date: "2027-09-16" }];
    expect([stepTurn(turns, "2027-05-01", 1), stepTurn(turns, "2027-07-15", -1), stepTurn(turns, "2027-05-01", -1)]).toEqual(["2027-09-16", "2027-05-01", "2027-01-16"]);
    expect([stepTurn(turns, "2027-11-01", 1), stepTurn(turns, "2027-01-10", -1), stepTurn(turns, "2027-01-01", -1)]).toEqual(["2028-01-01", "2027-01-01", "2026-12-31"]);
  });
});

it("opens on today in the season and on the coming summer outside it", () => {
  expect(["2026-04-01", "2026-07-20", "2026-10-31"].map(openingDay)).toEqual(["2026-04-01", "2026-07-20", "2026-10-31"]);
  expect(["2026-11-01", "2026-12-29", "2027-01-02", "2027-03-31"].map(openingDay)).toEqual(["2027-07-15", "2027-07-15", "2027-07-15", "2027-07-15"]);
});

it("knows what holds on the first and the last day of a season", () => {
  const spans = [{ start: "2027-01-01", end: "2027-04-30", id: "none" }, { start: "2027-05-01", end: "2027-09-15", id: "7.4/7.4" }, { start: "2027-09-16", end: "2027-12-31", id: "none" }];
  expect(["2027-04-30", "2027-05-01", "2027-09-15", "2027-09-16"].map((d) => onDay(spans, d)?.id)).toEqual(["none", "7.4/7.4", "7.4/7.4", "none"]);
  expect(onDay(spans, "2026-07-15")).toBeUndefined();
});
