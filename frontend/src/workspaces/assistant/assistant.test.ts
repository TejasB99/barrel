import { describe, expect, it } from "vitest";
import type { Calculation } from "@/app/store";
import { originOf, piecesOf } from "./Answer";
import { asText, LONGEST, readAsk, referencesOf, writeAsk, type Answer, type Examples } from "./ask";
import { groupsOf } from "./ExampleList";
import { entryOf, firstSentence, idOf, inShort, keep, type Entry } from "./log";
import { arrange, cellText, chartItem, columnsOf, digitsOf, fit, foldBars, isWordy, noteOf, onScale, shared, tableItem, titleOf, type Table } from "./table";
import { trace, traceCell } from "./trace";
import { clock } from "./Transcript";

const STOCKS = "series:W.stocks_end.DISTILLATE.P1@2026-12-18", source = { method: "GET", path: "/api/tightness?product=DISTILLATE", field: "regions[0].deviation_pct" };
const figure = (id: string, more: object) => ({ id, label: id, text: "", value: 1, unit: "MMbbl", digits: null, data_class: "REPORTED", period: null, freq: null, ref: null, source: null, working: null, ...more });
const table: Table = {
  title: "stocks by region", note: null, source: { ...source, field: null },
  columns: [{ id: "region", label: "Region", kind: "text", unit: null }, { id: "week", label: "Week ending", kind: "date", unit: null }, { id: "stocks", label: "Stocks", kind: "number", unit: "MMbbl" }, { id: "change", label: "Change", kind: "change", unit: "MMbbl" }],
  rows: [
    { id: "P1", to: null, source: null, cells: [{ text: "East Coast" }, { text: "2026-12-18" }, { value: 27.488, ref: STOCKS, data_class: "REPORTED" }, { value: -1.2, field: "regions[0].change", data_class: "DERIVED" }] },
    { id: "P1A", to: null, source: null, cells: [{ text: "New England" }, { text: "2026-12-18" }, { ref: "series:W.stocks_end.ETHANOL.P1A@2026-12-18" }, { data_class: "UNAVAILABLE" }] },
    { id: "total", to: null, source: null, cells: [{ text: "Total" }, {}, { value: 0 }, {}] },
  ],
} as unknown as Table;
const answer = {
  status: "answered", question: "How tight is it?", headline: { parts: [{ text: "Stocks are " }, { text: "27.5 MMbbl", figure: "stocks" }, { text: "." }], source: null }, text: "Stocks are 27.5 MMbbl.", caveats: [], evidence: [],
  figures: [
    figure("stocks", { label: "East Coast distillate stocks", value: 27.488, period: "2026-12-18", freq: "W", ref: STOCKS }), figure("gap", { value: -19.06, unit: "%", data_class: "DERIVED", source }),
    figure("sum", { value: 3, data_class: "DERIVED", working: { rule: "sum", text: "The two added", of: ["stocks", "series:W.stocks_end.DISTILLATE.P3@2026-12-18"] } }), figure("same", { working: { rule: "same", text: "", of: [STOCKS] } }),
  ],
  table, charts: [], tool: { id: "tightness", title: "Tightness", about: "", inputs: [{ name: "region", label: "Region", text: "East Coast", value: "P1", origin: "screen" }, { name: "at", label: "Date", text: "", value: null, origin: "default" }] }, chosen_by: "rules",
  choices: [], links: [], references: [{ label: "EIA", ref: STOCKS, url: null, source: null }], assumptions: ["Weekly figures."], limits: [], suggestions: [], spelling: [], previous: null, dataset: { version: "1", as_of: null, week: "2026-12-18", month: "2026-09-30" }, model: { on: false, name: null, text: "" },
} as unknown as Answer;

describe("the question in the address", () => {
  const ask = { question: "and gasoline?", picks: { product: "JET", from_place: "houston" }, after: { tool: "tightness", inputs: { region: "P1" } } };
  it("comes back the same", () => expect(readAsk(writeAsk(ask))).toEqual(ask));
  it("is empty without a question, and ignores a broken earlier answer", () => {
    expect(readAsk({ q: "  " })).toBeNull();
    expect(readAsk({ q: "x", after: "{broken" })).toEqual({ question: "x", picks: {}, after: null });
  });
  it("never writes a value that the address bar would drop", () => {
    const params = writeAsk({ question: "x".repeat(900), picks: {}, after: { tool: "a", inputs: { text: "y".repeat(400) } } });
    expect(params.q).toHaveLength(LONGEST);
    expect(params.after).toBeUndefined();
  });
});

describe("the transcript", () => {
  const entry = (question: string, time = "2026-12-29T10:00:00Z"): Entry => entryOf({ question, picks: {}, after: null }, { product: "DISTILLATE", region: "P1", at: null, asOf: null }, answer, time);
  it("puts a new question on top, and leaves one that is opened again in its place", () => {
    const list = keep(keep([], entry("a"), true), entry("b"), true);
    expect(list.map((e) => e.ask.question)).toEqual(["b", "a"]);
    expect(keep(list, entry("A ", "later"), false).map((e) => [e.ask.question, e.time])).toEqual([["b", "2026-12-29T10:00:00Z"], ["A ", "later"]]);
    expect(keep(list, entry("a"), true).map((e) => e.ask.question)).toEqual(["a", "b"]);
  });
  it("tells the same words after another answer apart, and keeps the last fifty", () => {
    expect(idOf({ question: "why?", picks: {}, after: null })).not.toBe(idOf({ question: "why?", picks: {}, after: { tool: "price", inputs: {} } }));
    expect(Array.from({ length: 60 }, (_, i) => entry(`q${i}`)).reduce((l, e) => keep(l, e, true), [] as Entry[])).toHaveLength(50);
  });
  it("shows the first sentence of an answer", () => {
    expect(firstSentence("Stocks near St. Louis rose 2.5 MMbbl. They fell before.")).toBe("Stocks near St. Louis rose 2.5 MMbbl.");
    expect(firstSentence("U.S. Gulf Coast stocks rose")).toBe("U.S. Gulf Coast stocks rose");
  });
  it("shows the reason of a refusal, and more than a bare yes", () => {
    expect(inShort("I cannot answer that from the data here. EIA does not publish New England ethanol stocks.")).toBe("EIA does not publish New England ethanol stocks.");
    expect(inShort("I cannot answer that from the data here.")).toBe("I cannot answer that from the data here.");
    expect(inShort("Yes. Regular gasoline may be delivered to Atlanta. The limit is 9 psi.")).toBe("Yes. Regular gasoline may be delivered to Atlanta.");
    expect(inShort("Stocks near St. Louis rose 2.5 MMbbl. They fell before.")).toBe("Stocks near St. Louis rose 2.5 MMbbl.");
  });
  it("gives the hour today and the day before that", () => {
    const now = new Date(2026, 11, 29, 15, 0);
    expect(clock(new Date(2026, 11, 29, 9, 5).toISOString(), now)).toBe("09:05");
    expect(clock(new Date(2026, 11, 28, 14, 32).toISOString(), now)).toBe("28 Dec, 14:32");
  });
});

describe("where a figure comes from", () => {
  const open = (x: ReturnType<typeof trace>) => (x as () => Calculation)();
  it("opens a published figure directly, also through a rule with one input", () => expect([trace(answer, "stocks"), trace(answer, "same"), trace(answer, "nothing")]).toEqual([STOCKS, STOCKS, null]));
  it("lists the inputs of a calculation, each with its own way back", () => {
    const { inputs, formula, value } = open(trace(answer, "sum"));
    expect([formula, value]).toEqual(["The two added.", 3]);
    expect(inputs.map((i) => [i.label, i.value, i.ref])).toEqual([["East Coast distillate stocks, 18 Dec 2026", 27.488, STOCKS], ["18 Dec 2026", null, "series:W.stocks_end.DISTILLATE.P3@2026-12-18"]]);
  });
  it("says what a comparison means, and where it stands in the data", () => {
    const { formula, note, sources } = open(trace(answer, "gap"));
    expect(formula).toMatch(/as a percentage of that average/);
    expect(note).toContain("/api/tightness?product=DISTILLATE, field regions[0].deviation_pct");
    expect(sources?.[0]?.url).toBe(source.path);
  });
  it("explains a scenario by its own words, with what the question set", () => {
    const run = (field: string) => ({ method: "POST", path: "/api/scenario/run", field });
    const asked = { ...answer, figures: [figure("size", { label: "Size of the shock", value: -100, unit: "kb/d", source: run("scenario.shocks[0].size") }), figure("gap", { value: -1.4, source: run("cells[region=P1,product=DISTILLATE].gap_no_response") }), figure("day", { source: run("paths[0].no_response[14]") }), figure("other", { source: run("sizes[0].text") })] } as unknown as Answer;
    const { formula, inputs, note } = open(trace(asked, "gap"));
    expect(formula).toMatch(/^Stocks in the scenario if nobody responds, minus/);
    expect(inputs).toEqual([{ label: "Size of the shock", value: -100, unit: "kb/d" }]);
    expect(note).toContain("POST /api/scenario/run, field cells");
    expect(open(trace(asked, "day")).formula).toMatch(/if nobody responds\.$/);
    expect(open(trace(asked, "other")).formula).toBeUndefined();
  });
  it("does the same for a cell of a table", () => {
    expect(traceCell(answer, table.rows[0]!.cells[2], table.source, "x", "MMbbl")).toBe(STOCKS);
    expect(traceCell(answer, table.rows[1]!.cells[3], table.source, "x", "")).toBeNull();
    expect(open(traceCell(answer, table.rows[0]!.cells[3], table.source, "East Coast, Change", "MMbbl")).value).toBe(-1.2);
  });
});

it("tells a file where each figure came from: a reference, an address, or the arithmetic with its figures", () => {
  const many = Array.from({ length: 10 }, (_, i) => `series:${i}`);
  expect(answer.figures.map(originOf)).toEqual([STOCKS, "GET /api/tightness?product=DISTILLATE regions[0].deviation_pct", "The two added: series:W.stocks_end.DISTILLATE.P3@2026-12-18", STOCKS]);
  expect(originOf(figure("long", { working: { rule: "sum", text: "All added", of: many } }) as never)).toBe(`All added: ${many.slice(0, 8).join(", ")} and 2 more`);
  expect(originOf(figure("typed", {}) as never)).toBe("");
});

describe("the table", () => {
  const cell = (row: number, column: number) => cellText(table, column, table.rows[row]!);
  it("tells missing, unavailable, empty and zero apart", () => {
    expect([cell(1, 2), cell(1, 3), cell(2, 3)]).toEqual(["n/r", "n/a", "\u2013"]);
    expect(Number(cell(2, 2))).toBe(0);
  });
  it("writes a change with its sign, and a date in words wherever it stands", () => {
    const text = (kind: string, value: string) => cellText({ ...table, columns: [{ id: "x", label: "X", kind, unit: null }] } as unknown as Table, 0, { id: "r", to: null, source: null, cells: [{ text: value }] } as unknown as Table["rows"][number]);
    expect([cell(0, 3)[0], cell(0, 1), text("text", "2027-09-16"), text("text", "2027-09-16 or later")]).toEqual(["\u2212", "18 Dec 2026", "16 Sep 2027", "2027-09-16 or later"]);
    expect(text("date", "2026-12-30T15:30:00+00:00")).toMatch(/^Wed 30 Dec 2026, /);
  });
  it("gives every row of a column the same decimals where the unit has no rule", () => {
    const numbers = (unit: string | null, values: number[]) => ({ ...table, columns: [table.columns[0]!, { id: "x", label: "X", kind: "number", unit }], rows: values.map((value, i) => ({ id: String(i), to: null, source: null, cells: [{ text: "a" }, { value }] })) } as unknown as Table);
    const shown = (unit: string | null, values: number[]) => { const t = numbers(unit, values); return t.rows.map((r) => cellText(t, 1, r)); };
    expect(shown("percentile", [96, 4, 0])).toEqual(["96", "4", "0"]);
    expect(shown("points", [33.84, 4, 1.6])).toEqual(["33.8", "4.0", "1.6"]);
    expect(shown(null, [90.21, 8.4])).toEqual(["90.2", "8.4"]);
    expect(shown("MMbbl", [15.12, 9.116])).toEqual(["15.1", "9.12"]);           // a rule of its own, on every screen
    expect(digitsOf(numbers(null, [9, 34]), 1)).toBe(0);
  });
  it("knows a table of sentences", () => expect([isWordy(table), isWordy({ ...table, rows: [{ ...table.rows[0]!, cells: [{ text: "word ".repeat(20) } as Table["rows"][number]["cells"][number]] }] })]).toEqual([false, true]));
  it("puts headings on one line if they fit, and otherwise takes the missing width from the names", () => {
    const cells = [{ text: "Colonial Pipeline from Houston to Linden" } as Table["rows"][number]["cells"][number], ...table.rows[0]!.cells.slice(1)], columns = columnsOf(answer, { ...table, rows: [{ ...table.rows[0]!, cells }] }, () => null);
    const all = columns.reduce((n, c) => n + c.width, 0), widths = (x: typeof columns) => x.map((c) => c.width), narrow = fit(columns, all - 60);
    expect(fit(columns, 2000).tall).toBe(false);
    expect(fit(columns, all)).toEqual({ columns, tall: true });
    expect(widths(narrow.columns).reduce((a, b) => a + b, 0)).toBeLessThanOrEqual(all - 60);
    expect(widths(narrow.columns).slice(1)).toEqual(widths(columns).slice(1));
  });
  it("cuts the longest names first, down to one common width", () => {
    const names = ["Houston, TX", "Tanker on a foreign ship under the waiver", "In time"], column = (text: string, i: number) => ({ id: String(i), header: "x", align: "left" as const, width: Math.ceil(text.length * 5.7 + 19), value: () => text });
    const widths = (room: number) => fit(names.map(column), room).columns.map((c) => c.width), whole = names.map((n, i) => column(n, i).width);
    expect(widths(290)).toEqual([whole[0], 290 - whole[0]! - whole[2]!, whole[2]]);
    expect(widths(100)[1]).toBe(Math.floor(16 * 5.7 + 19));             // never shorter than it can be understood
  });
  it("leaves out a unit that the heading already says", () => {
    const [points, weeks, stocks] = columnsOf(answer, { ...table, rows: [], columns: [{ id: "a", label: "Points", kind: "number", unit: "points" }, { id: "b", label: "Weeks open", kind: "number", unit: "weeks" }, { id: "c", label: "Stocks", kind: "number", unit: "MMbbl" }] } as unknown as Table, () => null);
    expect([points!.unit, weeks!.unit, stocks!.unit]).toEqual([undefined, undefined, "MMbbl"]);
  });
  it("keeps the main words of a title apart from its period", () => {
    expect(titleOf("what moved stocks against normal, four weeks to 18 December 2026")).toEqual(["What moved stocks against normal", "four weeks to 18 December 2026"]);
    expect([titleOf("What happened, and the cheapest pattern")[1], titleOf("Ways to bring jet fuel to Boston, MA")[1]]).toEqual([undefined, undefined]);
  });
});

describe("bars that only repeat the table", () => {
  const row = (name: string, now: number, average: number | null) => ({ id: name, to: null, source: null, cells: [{ text: name }, { value: now }, { value: average }] });
  const trade = { ...table, note: "By country.", columns: [table.columns[0]!, { id: "now", label: "Volume", kind: "number", unit: "kb/d" }, { id: "avg", label: "Average", kind: "number", unit: "kb/d" }], rows: [row("Canada", 69.1, 118), row("Norway", 62.7, 19.8), row("Peru", 1, null), row("Total", 375, 367)] } as unknown as Table;
  const chart = (more: object) => ({ kind: "bars", title: "By country", unit: "kb/d", categories: ["Canada", "Norway"], series: [{ id: "a", name: "September 2026", values: [69.1, 62.7] }], horizontal: true, stacked: false, diverging: false, freq: null, note: null, source: null, ...more }) as unknown as Answer["charts"][number];
  const line = { kind: "line" } as unknown as Answer["charts"][number], two = [{ id: "a", name: "September 2026", values: [69.1, 62.7] }, { id: "b", name: "12-month average", values: [118, 19.8] }];
  it("go into the table, on one scale that holds zero, and other charts stay", () => {
    const { bars, charts } = foldBars(trade, [line, chart({})]);
    expect([bars!.column, bars!.mark, bars!.low, bars!.high, charts]).toEqual([1, null, 0, 69.1, [line]]);       // the total of 375 is not on it
    expect(foldBars({ ...trade, rows: [...trade.rows, row("Chile", 90, 80)] }, [chart({})]).bars!.high).toBe(90);        // a row that the chart left out is
    expect([onScale(bars!, 0), onScale(bars!, 69.1)]).toEqual([0, 1]);
    expect(noteOf(trade, bars)).toBe("By country.");
  });
  it("show a second column as a mark, and the line under the table says so", () => {
    const { bars } = foldBars(trade, [chart({ series: two })]);
    expect([bars!.column, bars!.mark, bars!.high]).toEqual([1, 2, 118]);
    expect(noteOf(trade, bars)).toBe("By country. Bar: September 2026. Mark: 12-month average.");
    expect(noteOf(trade, foldBars(trade, [chart({ note: "Without re-exports." })]).bars)).toBe("By country. Without re-exports.");
  });
  it("stay a chart if they show more than the table does", () => {
    for (const x of [chart({ categories: ["Canada", "Chile"] }), chart({ stacked: true }), chart({ series: [{ id: "a", name: "x", values: [69.1, 60] }] }), chart({ series: [...two, two[0]] })]) expect(foldBars(trade, [x])).toEqual({ bars: null, charts: [x] });
    expect(foldBars(null, [line])).toEqual({ bars: null, charts: [line] });
  });
});

describe("a sentence with figures", () => {
  const figures = new Map(answer.figures.map((f) => [f.id, f])), pieces = (parts: { text: string; figure?: string }[]) => piecesOf({ parts, source: null } as unknown as Answer["headline"], figures).map((p) => [p.before, p.text, p.after]);
  it("keeps brackets and commas with their figure", () => {
    expect(pieces([{ text: "They rose (" }, { text: "+1.49 MMbbl", figure: "stocks" }, { text: "), by " }, { text: "6%", figure: "gap" }, { text: "." }])).toEqual([["", "They rose ", ""], ["(", "+1.49 MMbbl", "),"], ["", " by ", ""], ["", "6%", "."]]);
  });
  it("loses no character", () => {
    const parts = [{ text: "a (" }, { text: "1", figure: "stocks" }, { text: "2", figure: "gap" }, { text: "): b." }];
    expect(pieces(parts).flat().join("")).toBe(parts.map((p) => p.text).join(""));
  });
});

describe("the place of the table and the charts", () => {
  const list = { width: 520, height: 190 }, bars = chartItem({ kind: "bars", horizontal: true, categories: ["a", "b", "c"], series: [{}], note: null } as never), line = { width: 380, height: null };
  it("puts a short table and its bars next to each other, and the line below them over the full width", () => {
    const { places, rows, height, rest } = arrange({ width: 1000, height: 640 }, [list, bars, line]);
    expect(places.map((p) => p.gridRow)).toEqual([1, 1, 2]);
    expect(places[2]!.gridColumn).toBe("1 / span 24");
    expect([rest, /1fr\)$/.test(rows), Number.parseInt(height) < 640]).toEqual([null, true, true]);
  });
  it("puts a chart beside a table when there is no height for two rows", () => expect(arrange({ width: 1000, height: 330 }, [list, line]).places.map((p) => p.gridRow)).toEqual([1, 1]));
  it("gives everything its natural height when the screen has to scroll", () => {
    const { places, rows, height } = arrange({ width: 400, height: 300 }, [{ width: 390, height: 900 }, bars, line]);
    expect(places.map((p) => p.gridRow)).toEqual([1, 2, 3]);
    expect([rows.startsWith("900px 149px 250px"), height]).toEqual([true, "max-content"]);
  });
  it("does not stretch three bars over the whole height, and leaves the rest empty", () => {
    const { rows, rest } = arrange({ width: 700, height: 900 }, [bars]);
    expect([rows, rest]).toEqual(["minmax(149px, 253px) minmax(0, 1fr)", 2]);
  });
  it("never cuts a few sentences, and lets a long table of them scroll", () => {
    const words = (rows: number) => ({ width: 620, height: 60 + 34 * rows, wraps: true });
    expect(arrange({ width: 700, height: 900 }, [words(4), line]).rows).toBe("max-content minmax(176px, 1fr)");
    expect(arrange({ width: 700, height: 900 }, [words(40), line]).rows).toBe("minmax(250px, max-content) minmax(176px, 1fr)");
  });
  it("makes room for headings on two lines where a table shares its row", () => {
    const narrow = { width: 300, height: 190, beside: 14 };
    expect(arrange({ width: 1000, height: 900 }, [narrow]).rows).toBe("minmax(190px, 190px) minmax(0, 1fr)");
    expect(arrange({ width: 1000, height: 900 }, [narrow, bars]).rows).toBe("minmax(204px, 204px) minmax(0, 1fr)");
  });
  it("lays bars down if their names do not fit side by side", () => {
    const upright = (names: string[], freq: string | null = null) => chartItem({ kind: "bars", horizontal: false, stacked: false, categories: names, series: [{}], note: null, freq } as never).height;
    expect([upright(["East Coast", "Rocky Mountain"]), upright(["Simple plant (hydroskimming)", "Coking plant"]), upright(["2026-09-30 and 2026-12-18"], "M")]).toEqual([null, 124, null]);
  });
  it("shows the last rows of a table before anything beside it grows, if there are only a few", () => {
    const table = (height: number) => ({ width: 900, height });
    expect(arrange({ width: 1000, height: 600 }, [table(300), line]).rows).toBe("minmax(300px, 300px) minmax(176px, 1fr)");
    expect(arrange({ width: 1000, height: 440 }, [table(300), line]).rows).toBe("minmax(250px, 300px) minmax(176px, 1fr)");          // no room for that
    expect(arrange({ width: 1000, height: 900 }, [table(700), line]).rows).toBe("minmax(250px, 700px) minmax(176px, 1fr)");          // a long one shares the room
  });
  it("ends a table below its last row", () => expect(arrange({ width: 700, height: 900 }, [list]).rows).toBe("minmax(190px, 190px) minmax(0, 1fr)"));
  it("lends spare height to what the answer rests on, and never cuts the words", () => {
    const room = { width: 1000, height: 740 };
    expect(shared(room, 130, 150, [line])).toBe(150);                   // short: exactly what it needs
    expect(shared(room, 130, 400, [line])).toBe(400);                   // the chart has plenty left
    expect(shared(room, 370, 480, [list, line])).toBe(370);             // nothing to spare
    expect(shared(room, 300, 0, [line])).toBe(300);
    expect(shared(room, 200, 400, [{ width: 900, height: 900 }, { width: 900, height: 900 }, { width: 900, height: 900 }])).toBe(266);     // the screen scrolls anyway
  });
  it("counts the rows of a table", () => expect(tableItem(columnsOf(answer, table, () => null), table, undefined, 900).height).toBeGreaterThan(3 * 24 + 48));
});

it("copies the answer with its sources and the state of the data", () => {
  const text = asText({ ...answer, caveats: ["It leaves out the Gulf Coast."] }, "http://127.0.0.1:5173");
  expect(referencesOf(answer).map((r) => r.label)).toEqual(["EIA", "Stocks by region (BARREL)"]);
  for (const part of ["How tight is it?", "Stocks are 27.5 MMbbl.", "It leaves out the Gulf Coast.", "Region: East Coast", "- Weekly figures.", "2. Stocks by region (BARREL) http://127.0.0.1:5173/api/tightness?product=DISTILLATE", "Latest data: week ending 18 Dec 2026, month Sep 2026"]) expect(text).toContain(part);
  expect(text).not.toContain("Date:");
});

it("lists every example question once, under the subject of the tool that answers it", () => {
  const tool = (id: string, subject: string, examples: string[], available = true) => ({ id, kind: "query", subject, title: id, about: "", examples, available, reason: available ? null : "Not installed." });
  const examples = { title: "", examples: ["a", "b"], more: ["c", "z"], tools: [tool("t1", "Stocks", ["a", "c"]), tool("t2", "Prices", ["d"]), tool("t3", "Refineries", ["e"], false), tool("t4", "Stocks", ["f", "d"])], model: { on: false, name: null, text: "" } } as unknown as Examples;
  expect(groupsOf(examples, ["b", "c"]).flatMap((g) => g.questions)).toEqual(["a", "f", "d", "z"]);
  expect(groupsOf(examples)).toEqual([
    { title: "Questions to start with", questions: ["a", "b"], further: new Map() }, { title: "Stocks", questions: ["c", "f", "d"], further: new Map([["d", 2]]) }, { title: "More", questions: ["z"], further: new Map([["z", 3]]) },
  ]);
});
