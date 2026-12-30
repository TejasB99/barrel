import { describe, expect, it } from "vitest";
import { knowsMore } from "./hooks";

/** A reader who goes back in time must not see a later figure, not even while the new answer loads. */
describe("an answer that knows too much", () => {
  it("belongs to a later date or to today", () => {
    expect([knowsMore("2017-09-20", "2017-08-30"), knowsMore(null, "2017-08-30"), knowsMore(undefined, "2017-08-30")]).toEqual([true, true, true]);
  });
  it("does not belong to the same date or an earlier one, and with hindsight there is none", () => {
    expect([knowsMore("2017-08-30", "2017-08-30"), knowsMore("2017-08-23T10:30:00-04:00", "2017-08-30"), knowsMore(null, null), knowsMore("2017-08-30", null)]).toEqual([false, false, false, false]);
  });
});
