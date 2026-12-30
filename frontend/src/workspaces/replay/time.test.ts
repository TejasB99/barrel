import { describe, expect, it } from "vitest";
import { began, canReplay, caseAt, frameAt, isInside, movePeriod, moveWeek, nextNews, openingDate, OWN_WEEKS, ownPeriod, periodOf, sharedDate, within, yearFrom, type EventCard, type Frames } from "./time";

/** Four weeks of August and September 2017, with the days on which EIA published them. The last came out a day late. */
const frames = { dates: ["2017-08-18", "2017-08-25", "2017-09-01", "2017-09-08"], released: ["2017-08-23", "2017-08-30", "2017-09-07", "2017-09-13"] };

describe("the weeks of a replay", () => {
  it("opens in the last week that ended before the event began", () => {
    const harvey = { start: "2017-08-26", replay_start: "2017-06-09", replay_end: "2018-08-31" };
    expect(periodOf(harvey)).toEqual({ start: "2017-06-09", end: "2018-08-31", open: "2017-08-25" });
    expect(periodOf({ ...harvey, start: "2017-08-30" })!.open).toBe("2017-08-25");
  });
  it("never opens outside its own weeks", () => {
    expect(periodOf({ start: "2017-06-01", replay_start: "2017-06-09", replay_end: "2018-08-31" })!.open).toBe("2017-06-09");
    expect(periodOf({ start: null, replay_start: "2017-06-09", replay_end: "2018-08-31" })!.open).toBe("2017-06-09");
  });
  it("has no weeks for an event that has not begun, and none for a plant that was sold", () => {
    const planned = { category: "planned_maintenance", start: "2027-12-31", replay_start: null, replay_end: null }, fire = { category: "fire", start: "2017-08-26", replay_start: "2017-06-09", replay_end: "2018-08-31" };
    expect([periodOf(planned), canReplay(planned), canReplay(fire), canReplay({ ...fire, category: "sale" })]).toEqual([null, false, true, false]);
  });
  it("ends with the newest week that EIA has published", () => {
    const year = { start: "2026-09-18", end: "2027-12-17", open: "2026-12-18" };
    expect(within(year, "2026-12-18")).toEqual({ start: "2026-09-18", end: "2026-12-18", open: "2026-09-18" });
    expect(within({ ...year, open: "2026-10-02" }, "2026-12-18")).toEqual({ start: "2026-09-18", end: "2026-12-18", open: "2026-10-02" });
    expect([within(year, "2026-09-11"), within(year, undefined), within(null, "2026-12-18")]).toEqual([null, year, null]);
  });
  it("adds a quarter before the weeks that the reader chose, and stops at five years", () => {
    expect(ownPeriod("2022-05-13", "2022-12-09")).toEqual({ start: "2022-02-11", end: "2022-12-09", open: "2022-05-13" });
    const long = ownPeriod("2000-01-07", "2020-01-03")!;
    expect(new Date(long.end).getTime() - new Date(long.open).getTime()).toBe(OWN_WEEKS * 7 * 86_400_000);
  });
  it("refuses dates that make no sense", () => {
    expect([ownPeriod("2022-12-09", "2022-05-13"), ownPeriod("soon", "2022-05-13"), ownPeriod("2022-13-45", "2023-01-06"), movePeriod("move:ULSD_NYH_USGC")]).toEqual([null, null, null, null]);
  });
  it("finds the weeks of a large move in its name", () => {
    expect(movePeriod("move:ULSD_NYH_USGC:2022-06-10")).toEqual({ start: "2022-02-11", end: "2022-12-09", open: "2022-05-13" });
    expect(["move:garbage", "move:DISTILLATE.P1.stocks:2022-02-31", "hurricane-harvey-2017", null].map(moveWeek)).toEqual([null, null, null, null]);
  });
});

describe("the shared date", () => {
  it("is the day of the report in blind mode, and the week itself with hindsight", () => {
    expect(sharedDate(frames, 2, true)).toEqual({ asOf: "2017-09-07", at: null });
    expect(sharedDate(frames, 2, false)).toEqual({ asOf: null, at: "2017-09-01" });
  });
  it("leads back to the same frame", () => {
    for (const isBlind of [true, false]) for (let i = 0; i < 4; i++) expect(frameAt(frames, sharedDate(frames, i, isBlind))).toBe(i);
  });
  it("never shows a week before its report was out", () => {
    expect(frameAt(frames, { asOf: "2017-09-06", at: null })).toBe(1);
    expect(frameAt(frames, { asOf: "2017-09-06", at: "2017-09-01" })).toBe(1);
    expect(frameAt(frames, { asOf: "2017-01-01", at: null })).toBe(0);
  });
  it("opens no later than the report of that week", () => {
    const { asOf } = openingDate("2017-09-01", true);
    expect(asOf! <= frames.released[2]!).toBe(true);
    expect(frameAt(frames, { asOf, at: null })).toBeLessThanOrEqual(2);
  });
  it("belongs to the replay from its first week to a week after its last report", () => {
    const period = { start: "2017-08-18", end: "2017-09-08", open: "2017-08-25" };
    expect(["2017-08-17", "2017-08-18", "2017-09-13", "2017-09-22"].map((asOf) => isInside(period, { asOf, at: null }))).toEqual([false, true, true, false]);
    expect(isInside(period, { asOf: null, at: null })).toBe(false);
  });
  it("starts a year from a date that was chosen elsewhere", () => {
    expect(yearFrom("2019-03-01", "2026-12-18")).toEqual({ from: "2019-03-01", to: "2020-02-28" });
  });
  it("shows the last year for a date near the end of the data, so that there is something to play", () => {
    expect(["2026-12-18", "2026-12-30", "2026-03-06"].map((d) => yearFrom(d, "2026-12-18"))).toEqual(Array.from({ length: 3 }, () => ({ from: "2025-12-19", to: "2026-12-18" })));
    expect(isInside(ownPeriod("2025-12-19", "2026-12-18")!, { asOf: "2026-12-30", at: null })).toBe(true);
  });
});

describe("a date from another screen", () => {
  const card = (id: string, start: string, replay_start: string, replay_end: string, more: object = {}) => ({ id, case: true, products: ["DISTILLATE"], start, replay_start, replay_end, ...more }) as unknown as EventCard;
  const cases = [card("harvey", "2017-08-26", "2017-06-09", "2018-08-31"), card("leak", "2016-09-09", "2016-06-17", "2017-09-08", { products: ["GASOLINE"] }), card("early", "2017-07-10", "2017-05-05", "2018-05-04"), card("fire", "2017-09-01", "2017-06-09", "2018-08-31", { case: false })];
  const at = (asOf: string, product = "DISTILLATE") => caseAt(cases, product, { asOf, at: null })?.id;
  it("leads to the newest case of the product that had begun by then", () => {
    expect([at("2017-08-30"), at("2017-08-02"), at("2017-08-02", "GASOLINE")]).toEqual(["harvey", "early", "leak"]);
  });
  it("names no case that was still to come, and none far away", () => expect([at("2017-06-14"), at("2022-06-15"), at("2017-08-30", "CRUDE")]).toEqual([undefined, undefined, undefined]));
});

describe("words and news", () => {
  it("says when an event began, no more exactly than its source", () => {
    const on = (start_precision: string) => began({ start: "2022-02-15", start_precision });
    expect([on("day"), on("by"), on("week"), on("month"), on("quarter"), on("year"), began({ start: null, start_precision: "day" })])
      .toEqual(["15 Feb 2022", "by 15 Feb 2022", "week to 15 Feb 2022", "Feb 2022", "Q1 2022", "2022", ""]);
  });
  it("finds the next week with news, whether a new event or an update", () => {
    const events = [{ from_frame: 1, updates: [{ frame: 1 }, { frame: 3 }] }, { from_frame: 0, updates: [] }] as unknown as Frames["events"];
    expect([0, 1, 2, 3].map((i) => nextNews(events, i))).toEqual([1, 3, 3, null]);
  });
});
