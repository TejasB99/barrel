import { describe, expect, it } from "vitest";
import { flatten, HEADER, headings, layoutColumns, locate, mark, sortRows, startsOf, type Column } from "./table";

interface Row { id: string; v: number | null }
const rows: Row[] = [{ id: "a", v: 2 }, { id: "b", v: null }, { id: "c", v: -5 }, { id: "d", v: 2 }];
const col = (id: string, width: number, more: Partial<Column<Row>> = {}): Column<Row> => ({ id, header: id, width, value: (r) => (id === "id" ? r.id : r.v), ...more });
const ids = (list: Row[]) => list.map((r) => r.id).join("");

describe("table", () => {
  it("keeps missing values last in both directions and ties in order", () => {
    const columns = [col("id", 100), col("v", 50)];
    expect(ids(sortRows(rows, { column: "v", descending: false }, columns))).toBe("cadb");
    expect(ids(sortRows(rows, { column: "v", descending: true }, columns))).toBe("adcb");
    expect(sortRows(rows, null, columns)).toBe(rows);
  });
  it("sorts by the rank of a value when it has one", () => {
    const columns = [col("id", 100), col("v", 50, { rank: (r) => (r.v === null ? null : Math.abs(r.v)) })];
    expect(ids(sortRows(rows, { column: "v", descending: true }, columns))).toBe("cadb");
  });
  it("puts what is under an open row right after it", () => {
    const under = (r: Row) => (r.id === "a" ? [{ id: "a1", v: 1 }] : r.id === "b" ? null : r.id === "c" ? "Nothing here" : undefined);
    const lines = flatten(rows, (r) => r.id, new Set(["a", "b", "c", "d"]), under);
    expect(lines.map((l) => (l.kind === "row" ? `${l.key}${l.depth}` : l.text))).toEqual(["a0", "a11", "b0", null, "c0", "Nothing here", "d0"]);
    expect(lines.at(-1)).toMatchObject({ expandable: false, open: false });
  });
  it("names a section once for each run, and again when sorting splits it", () => {
    const section = (r: Row) => (r.id === "a" || r.id === "b" ? "first" : "second"), lines = (list: Row[]) => flatten(list, (r) => r.id, new Set(["a"]), (r) => (r.id === "a" ? [{ id: "a1", v: 1 }] : undefined));
    expect(startsOf(lines(rows), section)).toEqual(["first", undefined, undefined, "second", undefined]);
    expect(startsOf(lines(sortRows(rows, { column: "v", descending: true }, [col("id", 100), col("v", 50)])), section)).toEqual(["first", undefined, "second", undefined, "first"]);
  });
  it("fills the width exactly", () => {
    const l = layoutColumns([col("id", 100), col("x", 50, { grow: 1 }), col("y", 50, { grow: 2 })], 301);
    expect(l.widths.reduce((a, b) => a + b, 0)).toBe(301);
    expect(l.widths[0]).toBe(100);
    expect(layoutColumns([col("id", 100), col("x", 50)], 600).widths).toEqual([550, 50]);
    // In the window of a phone the names give way, so that a figure stands beside them.
    expect(layoutColumns([col("id", 330), col("x", 90), col("y", 90)], 390).widths).toEqual([210, 90, 90]);
    expect(layoutColumns([col("id", 330), col("x", 90), col("y", 90), col("z", 90)], 390).widths[0]).toBe(187);
  });
  it("cuts no column in half when a table that starts at its right end has to scroll", () => {
    const columns = [col("id", 200), ...[54, 54, 54, 62, 62, 68, 76].map((w, i) => col(`c${i}`, w, { grow: 1 }))], sum = 630;
    for (const width of [300, 401, 455, 500, 563, 600, 629, 630, 700]) {
      const l = layoutColumns(columns, width, true), hidden = l.total - width;
      let under = 0;
      for (const w of l.widths.slice(1)) if (under < hidden) under += w;
      expect([width, under]).toEqual([width, hidden]);                                          // the hidden part is made of whole columns
      expect(l.widths.slice(1).every((w, i) => w >= columns[i + 1]!.width)).toBe(true);
    }
    expect(layoutColumns(columns, 500).total).toBe(sum);                                        // one that starts at the left keeps its widths
    expect(layoutColumns(columns, 230, true).widths).toEqual([154, 54, 54, 54, 62, 62, 68, 76]);   // on a phone the names give way, and the last column fits
    expect(layoutColumns(columns, 130, true).widths[0]).toBe(62);                                // no column fits at all
  });
  it("pins trailing columns, but not when they would cover the table", () => {
    const columns = [col("id", 200), ...Array.from({ length: 10 }, (_, i) => col(`h${i}`, 50)), col("p", 60, { pin: "right" }), col("q", 60, { pin: "right" })];
    expect(layoutColumns(columns, 600).right.slice(-2)).toEqual([60, 0]);
    expect(layoutColumns(columns, 350).right.every((r) => r === null)).toBe(true);
  });
  it("finds the same cell again after months drop out and rows open above it", () => {
    const table = (lines: string, columns: string) => ({ lines: [...lines].map((key) => ({ key })), columns: columns.split(" ").map((id) => ({ id })) });
    const wide = table("abcd", "name jan feb mar change"), narrow = table("abxcd", "name mar change");
    expect(locate(mark({ row: 2, col: 3 }, wide), wide)).toEqual({ row: 2, col: 3 });
    expect(locate(mark({ row: 2, col: 3 }, wide), narrow)).toEqual({ row: 3, col: 1 });
    expect(locate(mark({ row: 2, col: 1 }, wide), narrow)).toEqual({ row: 3, col: 1 });         // January is gone, and March is the first month left
    expect(locate(mark({ row: HEADER, col: 4 }, wide), narrow)).toEqual({ row: HEADER, col: 2 });
    expect(locate(mark({ row: 3, col: 4 }, wide), table("xy", "name price"))).toEqual({ row: 1, col: 1 });   // another table: the last cell that exists
  });
  it("joins neighbouring columns under one heading, but never the frozen column", () => {
    const g = headings([col("id", 1, { group: "2026" }), col("a", 1, { group: "2026" }), col("b", 1, { group: "2026" }), col("c", 1)]);
    expect(g.map((h) => [h.label, h.start, h.span])).toEqual([["2026", 0, 1], ["2026", 1, 2], ["", 3, 1]]);
  });
});
