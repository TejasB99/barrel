import { describe, expect, it } from "vitest";
import { monthOf, type Forward, type ForwardMonth } from "@/app/forecast";
import { forecastColumns } from "./balance-columns";
import { asChanges, focusOn, mean, percent, placeOn, scaleOf, share, splitByRange, stepsBetween, trainedAt, versionOf } from "./facts";

describe("the scale of a column of bars", () => {
  it("covers every value, keeps zero in view and marks round steps", () => {
    const s = scaleOf([-6.1, 5.1, null, 6.5]);
    expect(s.min).toBeLessThan(-6.1);
    expect(s.max).toBeGreaterThan(6.5);
    expect(s.ticks).toContain(0);
    expect(placeOn(s, s.min)).toBe(0);
    expect(placeOn(s, s.max)).toBe(100);
    expect(scaleOf([3, 4]).min).toBeLessThanOrEqual(0);
  });
  it("still has a width when there is nothing to show", () => expect(scaleOf([null, undefined])).toEqual({ min: -1, max: 1, ticks: [-1, 0, 1] }));
});

describe("the scale of the outlook", () => {
  it("follows the lines, and says how far a usual range goes that lies beyond them", () => {
    const { scale, beyond } = focusOn([[100, 133, null], [94, 118]], [104, 110], [128, 163]);
    expect(scale).toEqual([90, 140]);
    expect(beyond).toEqual({ low: null, high: 163 });
  });
  it("shows a usual range in full when it is near the lines or missing", () => {
    expect(focusOn([[20, 30]], [19.5], [30.8])).toEqual({ scale: [18, 32], beyond: { low: null, high: null } });
    expect(focusOn([[20, 30]], [], [null])).toEqual({ scale: [20, 30], beyond: { low: null, high: null } });
  });
});

describe("from the last report to the estimate", () => {
  it("lets every cause start where the one before ended", () => {
    const steps = stepsBetween({ name: "Reported", value: 115 }, [{ id: "a", name: "Season", effect: 2.5 }, { id: "b", name: "Imports", effect: -0.5 }], { name: "Estimate", value: 117 });
    expect(steps.map((x) => [x.from, x.to])).toEqual([[115, 115], [115, 117.5], [117.5, 117], [117, 117]]);
    expect(steps.filter((x) => x.level).map((x) => x.id)).toEqual(["start", "end"]);
  });
});

it("names a version by the time of its training, on the reader's clock", () => {
  expect([trainedAt("nowcast/stocks/stocks-20261229T190529Z"), trainedAt("Fixed method")]).toEqual(["2026-12-29T19:05:29Z", null]);
  // An estimate recorded at 3:27 PM must not seem to come from models of 19:05.
  expect([versionOf("nowcast/stocks/stocks-20261229T190529Z", "America/New_York"), versionOf("Fixed method")]).toEqual(["29 Dec, 2:05 PM", "Fixed method"]);
});

describe("past estimates", () => {
  const t = { dates: ["2026-12-04", "2026-12-11", "2026-12-25"], actual: [100, 103, 110], estimate: [99, 101, 108], low: [97, 99, 106], high: [101, 102, 111] };
  it("measures a change from the report of the week before, and none after a missing week", () => {
    const c = asChanges(t);
    expect(c.actual).toEqual([null, 3, null]);
    expect(c.estimate).toEqual([null, 1, null]);
    expect([c.low[1], c.high[1]]).toEqual([-1, 2]);
  });
  it("puts each published figure on one side of the range, and says nothing of one without a range", () => {
    expect(splitByRange(t)).toEqual({ others: [100, null, 110], outside: [null, 103, null] });
    expect(splitByRange({ ...t, low: [null, null, null] })).toEqual({ others: [100, 103, 110], outside: [null, null, null] });
  });
  it("counts only what is known", () => {
    expect(share([true, false, null, undefined, true])).toEqual({ yes: 2, of: 3 });
    expect(mean([1, null, 3])).toBe(2);
    expect(mean([null])).toBeNull();
    expect([percent(0.784), percent(null)]).toEqual(["78%", "n/r"]);
  });
});

describe("forecast mode", () => {
  const kinds = [["2026-09-30", "reported", null], ["2026-10-31", "estimated", -2], ["2026-11-30", "estimated", -1], ["2026-12-31", "forecast", 0], ["2027-01-31", "forecast", 1], ["2027-02-28", "forecast", 2], ["2027-03-31", "forecast", 3], ["2027-04-30", "forecast", 4], ["2027-05-31", "forecast", 5], ["2027-06-30", "forecast", 6]] as const;
  const all = kinds.map(([month, kind, lead]) => ({ month, kind, lead, covered: null })) as ForwardMonth[], months = all.slice(1);
  it("starts at the running month, stops at the last one, and leaves earlier dates to the published figures", () => {
    expect(monthOf(months, null)?.month).toBe("2026-12-31");
    expect(monthOf(months, "2027-03-31")?.month).toBe("2027-03-31");
    expect(monthOf(months, "2027-03-15")?.month).toBe("2027-02-28");
    expect(monthOf(months, "2030-01-31")?.month).toBe("2027-06-30");
    expect(monthOf(months, "2026-09-30")).toBeNull();
    expect(monthOf([], null)).toBeNull();
  });
  const cells = all.map((_, i) => ({ value: 100 + i, ref: `forecast:M.DISTILLATE.US.stocks_end@${all[i]!.month}~20261218`, low80: i ? 90 : null, high80: i ? 120 : null }));
  const data = { months: all, rows: [{ id: "stocks_end", unit: "MMbbl", cells }] } as unknown as Forward, at = (month: string) => months.find((m) => m.month === month)!;
  it("gives the workbook six months, and moves them on so that the month on screen is one of them", () => {
    const first = forecastColumns(data, months, at("2026-12-31"));
    expect(first.map((g) => [g.group, g.columns.length])).toEqual([["Estimated", 2], ["Forecast", 4]]);
    expect(first[1]!.columns.map((c) => c.header)).toEqual(["Dec", "Jan 2027", "Feb", "Mar"]);
    expect(first.flatMap((g) => g.columns).filter((c) => c.strong).map((c) => c.id)).toEqual(["forecast.2026-12-31"]);
    const last = forecastColumns(data, months, at("2027-06-30"));
    expect(last.map((g) => g.columns.map((c) => c.id.slice(9)))).toEqual([["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30", "2027-05-31", "2027-06-30"]]);
  });
  it("prints the figure with its range and reference, and says why a line has none", () => {
    const [column] = forecastColumns(data, months, at("2026-12-31"))[1]!.columns;
    expect(column!.value("stocks_end")).toBe(103);
    expect(column!.lineage!("stocks_end")).toContain("@2026-12-31~20261218");
    expect(column!.tip!("stocks_end")).toBe("80% range: 90.0 to 120.0 MMbbl");
    expect(column!.covers!("receipts")).toBe(false);
    expect(column!.tip!("receipts")).toContain("does not split");
  });
  it("gives each side one column when two stand side by side", () => expect(forecastColumns(data, months, at("2027-01-31"), "Gulf Coast")).toMatchObject([{ group: "Gulf Coast, forecast", columns: [{ id: "forecast", header: "Jan 2027" }] }]));
});
