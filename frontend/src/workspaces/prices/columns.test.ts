import { describe, expect, it } from "vitest";
import { columnsFor } from "./columns";

const ids = (width: number) => columnsFor("price", "", width).map((c) => c.id);
const total = (width: number, choice: "" | "bbl" = "") => columnsFor("price", choice, width).reduce((sum, c) => sum + c.width, 0);

describe("the columns of the board", () => {
  it("fit every width that the panel can have, so that none is cut in half", () => {
    // The panel is never narrower than 480 px, and 12 px of it are for the scroll bar.
    for (let width = 480; width <= 2600; width += 7) for (const choice of ["", "bbl"] as const) expect(total(width, choice), `${width} px, ${choice || "as quoted"}`).toBeLessThanOrEqual(width - 10);
  });
  it("are the same in both tables, so that they stay in line", () => {
    for (const width of [480, 556, 780, 1076, 1400]) expect(columnsFor("spread", "", width).map((c) => c.width)).toEqual(columnsFor("price", "", width).map((c) => c.width));
  });
  it("give up the line first, then the dots, then the change on the year, and names get shorter last", () => {
    expect(ids(780)).toEqual(["name", "value", "day", "week", "year", "rank", "line"]);
    expect(ids(660)).toEqual(["name", "value", "day", "week", "year", "rank"]);
    // Beside the panel of sources, at 1440 px. The names are still whole.
    const beside = columnsFor("price", "", 556);
    expect(beside.map((c) => c.id)).toEqual(["name", "value", "day", "week", "rank"]);
    expect([beside[0]!.width, beside.at(-1)!.header]).toEqual([232, "Percentile"]);
    expect(columnsFor("price", "", 480)[0]!.width).toBe(166);
  });
  it("are all in the file, whatever the width", () => {
    expect(ids(Infinity)).toEqual(["name", "value", "day", "week", "year", "season", "rank", "low", "average", "high", "moves", "line"]);
  });
});
