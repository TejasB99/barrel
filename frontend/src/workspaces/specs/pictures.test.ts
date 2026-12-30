import { describe, expect, it } from "vitest";
import { areaOfPiece, blendPicture, changePicture, limitPicture } from "./areas";
import type { Changes, Delivery, Grades, LimitClass, RuleMap, Year, YearRow } from "./data";
import { areasOf, gradesOf, historyText, hasOwnLine, regionsOf, textOf, whoHas, yearText } from "./rows";

const share = (value: number | null) => ({ value, unit: "%", data_class: "ESTIMATED" }), span = (start: string, end: string, more: object) => ({ start: `2027-${start}`, end: `2027-${end}`, ...more });
const cls = (id: string, label: string, base: number | null, e10: number | null, order: number) => ({ id, label, base, e10, order, areas: 0, share: share(0) }) as unknown as LimitClass;
const CLASSES = [cls("7.4/7.4", "7.4 psi, with or without ethanol", 7.4, 7.4, 0), cls("9/10", "9.0 psi, or 10.0 psi with 10% ethanol", 9, 10, 1), cls("unknown", "Not known", null, null, 2), cls("none", "No pressure limit on this date", null, null, 3)], TABLE = new Map(CLASSES.map((c) => [c.id, c]));
const area = (id: string, padd: string, counties: string[], value: number, summer: string) => ({
  id, name: id, label: `${id}, ${padd}`, state: id.slice(0, 2), padd, counties, split: [], class_id: summer, share: share(value), reason: "Because.", grade: { id: "RBOB_74", name: "Summer RBOB" }, next: { text: "From 16 September 2027: no pressure limit." },
  periods: [span("01-01", "04-30", { class_id: "none" }), span("05-01", "09-15", { class_id: summer }), span("09-16", "12-31", { class_id: "none" })],
});
const map = {
  date: "2027-07-15", level: "terminal", classes: CLASSES, areas: [area("NY-city", "P1", ["1", "2"], 40, "7.4/7.4"), area("NY-rest", "P1", ["3"], 35, "9/10"), area("MI-detroit", "P2", ["4"], 25, "unknown")],
  spans: [span("01-01", "04-30", { classes: [{ id: "none", areas: 3, share: share(100) }] }), span("05-01", "09-15", { classes: [{ id: "7.4/7.4", areas: 1, share: share(40) }, { id: "9/10", areas: 1, share: share(35) }, { id: "unknown", areas: 1, share: share(25) }] }), span("09-16", "12-31", { classes: [{ id: "none", areas: 3, share: share(100) }] })],
} as unknown as RuleMap;

describe("the map of limits", () => {
  it("follows the slider through the year, and gives the reason only for the day that the server answered", () => {
    const july = limitPicture(map, "2027-07-15", TABLE), april = limitPicture(map, "2027-04-30", TABLE);
    expect(july.drawn.map((d) => [d.id, d.tone, d.text])).toEqual([["NY-city", "--mag-5", "7.4"], ["NY-rest", "--mag-2", undefined], ["MI-detroit", null, "?"]]);
    expect(july.drawn[0]!.card.note).toBe("Because.");
    expect(april.drawn.every((d) => d.group === "none" && d.card.note === undefined && !d.text)).toBe(true);
  });

  it("asks its question mark of a few places only, and leaves half a country to the hatch", () => {
    const many = { ...map, areas: Array.from({ length: 13 }, (_, i) => area(`MI-${i}`, "P2", [String(i)], 1, "unknown")) } as unknown as RuleMap, { drawn } = limitPicture(many, "2027-07-15", TABLE);
    expect(drawn.every((d) => d.tone === null && d.text === undefined)).toBe(true);
  });

  it("keeps every limit of the year in its key, with the demand of the day", () => {
    const rows = (day: string) => limitPicture(map, day, TABLE).key.map((k) => [k.id, k.areas, k.share]);
    expect(rows("2027-07-15")).toEqual([["7.4/7.4", 1, 40], ["9/10", 1, 35], ["unknown", 1, 25], ["none", 0, 0]]);
    expect(rows("2027-12-31")).toEqual([["7.4/7.4", 0, 0], ["9/10", 0, 0], ["unknown", 0, 0], ["none", 3, 100]]);
  });
});

it("shows where a blend may go, and an area without an answer as not known", () => {
  const answer = { date: "2027-07-15", level: "terminal", elsewhere: { answers: { "NY-city": "no", "NY-rest": "yes" }, regions: [{ id: "US", yes: 35, no: 40, unknown: 25 }] } } as unknown as Delivery;
  const { drawn, key } = blendPicture(map, answer);
  expect(drawn.map((d) => [d.group, d.tone])).toEqual([["no", "--dev-3"], ["yes", "--mag-4"], ["unknown", null]]);
  expect(key.map((k) => [k.id, k.areas, k.share])).toEqual([["yes", 1, 35], ["no", 1, 40], ["unknown", 1, 25]]);
});

it("draws a change by county, also where only a part of an area changed", () => {
  const side = (id: string) => ({ class_id: id, limits: null, reason: "", rule: null });
  const moved = { id: "NY-city", label: "NY-city: 1 county", counties: ["2"], direction: "looser", e15_direction: "looser", share: share(15), before: side("7.4/7.4"), after: side("9/10") }, high = { ...moved, id: "NY-rest", label: "NY-rest", counties: ["3"], direction: "same", share: share(35) };
  const changes = { first: "2026-07-15", last: "2027-07-15", level: "terminal", areas: [moved, high], shares: { tighter: share(0), looser: share(15), mixed: share(0), unclear: share(0) }, unchanged: share(50) } as unknown as Changes;
  const { drawn, key } = changePicture(map, changes);
  expect(drawn.map((d) => [d.id, d.counties, d.group])).toEqual([["NY-city|2", ["2"], "looser"], ["NY-rest", ["3"], "same"], ["NY-city", ["1"], "same"], ["MI-detroit", ["4"], "same"]]);
  expect(drawn.map((d) => areaOfPiece(d.id))).toEqual(["NY-city", "NY-rest", "NY-city", "MI-detroit"]);
  expect(key.map((k) => [k.id, k.share])).toEqual([["tighter", 0], ["looser", 15], ["same", 85]]);
  expect(drawn[1]!.card.rows.at(-2)).toEqual({ name: "10 to 15% ethanol", value: "Looser" });
});

describe("the calendar", () => {
  const bar = (level: string, start: string, end: string, text = "7.2 psi, with or without ethanol") => span(start, end, { level, text, class_id: "7.2/7.2", rule: "Rule", rule_id: "R", layer: "state", action: "applies" });
  const california = { id: "CA-south", label: "South, CA", padd: "P5", share: share(5), bars: [bar("refinery", "03-01", "10-31", "6.9 psi"), bar("terminal", "04-01", "10-31"), bar("retail", "04-01", "10-31")] } as unknown as YearRow;
  const ohio = { id: "OH", label: "Ohio", padd: "P2", share: share(3), bars: [bar("terminal", "05-01", "09-15"), bar("retail", "06-01", "09-15")] } as unknown as YearRow;

  it("tells refiners apart only where they have dates of their own", () => {
    expect([hasOwnLine(california), hasOwnLine(ohio)]).toEqual([true, false]);
    expect([whoHas(california.bars[1]!, california), whoHas(ohio.bars[0]!, ohio)]).toEqual(["Terminals", "Refineries, importers and terminals"]);
    expect(yearText(ohio)).toBe("Refineries, importers and terminals: 1 May to 15 Sep, 7.2 psi, with or without ethanol. Filling stations: 1 Jun to 15 Sep, 7.2 psi, with or without ethanol");
    expect(yearText({ ...ohio, bars: [] })).toBe("No summer limit in this year");
  });

  it("adds up the demand of a region, and says nothing where a part of it is missing", () => {
    const year = { year: 2027, areas: [california, ohio, { ...ohio, id: "IN", share: share(2) }] } as unknown as Year, rows = regionsOf(year, undefined, (id) => id);
    expect(rows.map((r) => [r.id, r.share])).toEqual([["US", 10], ["P2", 5], ["P5", 5]]);
    expect(regionsOf({ ...year, areas: [california, { ...ohio, share: share(null) }] } as unknown as Year, undefined, (id) => id).map((r) => r.share)).toEqual([null, null, 5]);
    expect(areasOf(year, "P2").map((n) => n.id)).toEqual(["OH", "IN"]);
  });

  it("joins the days on which a region needs the same share of a grade", () => {
    const use = (id: string, value: number) => ({ id, share: share(value) }), period = (start: string, end: string, grades: object[], unknown = 0) => span(start, end, { count: grades.length, at_least: unknown > 0, grades, unknown: share(unknown), outside: share(0) });
    const region = { id: "P2", name: "Midwest", periods: [period("01-01", "04-30", [use("WINTER", 100)]), period("05-01", "05-31", [use("RBOB", 20), use("CBOB", 74)], 6), period("06-01", "09-15", [use("RBOB", 20), use("CBOB", 80)]), period("09-16", "12-31", [use("WINTER", 100)])] };
    const lines = gradesOf(region as unknown as Grades["regions"][number], [{ id: "CBOB", name: "CBOB" }, { id: "RBOB", name: "RBOB" }, { id: "WINTER", name: "Winter" }, { id: "CARBOB", name: "CARBOB" }] as unknown as Grades["grades"]);
    expect(lines.map((l) => [l.name, l.parts.map((p) => [p.start.slice(5), p.end.slice(5), p.share])])).toEqual([
      ["CBOB", [["05-01", "05-31", 74], ["06-01", "09-15", 80]]], ["RBOB", [["05-01", "09-15", 20]]], ["Winter", [["01-01", "04-30", 100], ["09-16", "12-31", 100]]], ["Not known", [["05-01", "05-31", 6]]],
    ]);
    expect(textOf(lines[1]!)).toBe("1 May to 15 Sep: 20.0%");
  });

  it("counts the grades of a region once for days that need the same number", () => {
    const period = (start: string, end: string, count: number, at_least = false) => span(start, end, { count, at_least, grades: [], unknown: share(0), outside: share(0) });
    const grades = { regions: [{ id: "P2", periods: [period("01-01", "04-30", 1), period("05-01", "05-05", 3, true), period("05-06", "05-31", 3, true), period("06-01", "12-31", 3)] }], grades: [] } as unknown as Grades;
    const midwest = regionsOf({ year: 2027, areas: [ohio] } as unknown as Year, grades, (id) => id)[1]!;
    expect(textOf(midwest)).toBe("1 Jan to 30 Apr: 1 grade; 1 May to 31 May: at least 3 grades; 1 Jun to 31 Dec: 3 grades");
  });

  it("tells the history of a region in one sentence", () => {
    const rows = [2023, 2024, 2025, 2026, 2027].map((year) => ({ year, region: "P1", count: year === 2026 ? 2 : 3, at_least: year === 2026 }));
    expect(historyText([...rows, { year: 2027, region: "P2", count: 9, at_least: false }], "P1", "East Coast")).toBe("East Coast on 15 July: 3 grades from 2023 to 2025, at least 2 in 2026 and 3 in 2027.");
    expect(historyText([], "P1", "East Coast")).toBe("");
  });
});
