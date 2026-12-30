import { expect, it } from "vitest";
import { headings, inline, parse, sections, slug, words, type Block } from "./markdown";

const list = (b: Block | undefined) => { if (b?.kind !== "list") throw new Error("not a list"); return b; };
const table = (b: Block | undefined) => { if (b?.kind !== "table") throw new Error("not a table"); return b; };
const text = (b: Block | undefined) => (b && "children" in b && b.kind !== "quote" ? words(b.children) : "");

it("gives headings the ids that links between the documents use", () => {
  const all = headings(parse("# Methodology\n\n## 7. Seasonal comparison\n\n### 2.1 Weather\n\n## What \"n/r\" means\n\n## Notes\n\n## Notes\n"));
  expect(all.map((h) => h.id)).toEqual(["methodology", "7-seasonal-comparison", "21-weather", "what-nr-means", "notes", "notes-1"]);
  expect(all.map((h) => h.level)).toEqual([1, 2, 3, 2, 2, 2]);
  expect(slug("Days of supply, `W` and `M`")).toBe("days-of-supply-w-and-m");
});

it("reads a table with its alignment, and keeps a bar that is part of the text", () => {
  const t = table(parse("| Line | Gap, kb/d | Note |\n|---|---:|:-:|\n| `a|b` | −17.0 | x \\| y |\n| **Crude** | 3 |\n\nAfter")[0]);
  expect(t.align).toEqual([undefined, "right", "center"]);
  expect(t.rows.map((r) => r.map(words))).toEqual([["a|b", "−17.0", "x | y"], ["Crude", "3", ""]]);
  expect(t.rows[0]![0]).toEqual([{ kind: "code", text: "a|b" }]);
});

it("keeps code exactly as it is, stars and tags included", () => {
  const [code, after] = parse("```text\nchange = a * b * c\n\n# not a heading <b>\n```\nAfter");
  expect(code).toEqual({ kind: "code", lang: "text", text: "change = a * b * c\n\n# not a heading <b>" });
  expect(text(after)).toBe("After");
});

it("reads lists inside lists, and lines that belong to an item", () => {
  const steps = list(parse("1. Download\n   and check.\n  * No figure appears twice\n  * A missing figure\n    stays missing\n2. Publish\n\nAfter")[0]);
  expect([steps.ordered, steps.start, steps.items.length]).toEqual([true, 1, 2]);
  expect(text(steps.items[0]![0])).toBe("Download and check.");
  expect(list(steps.items[0]![1]).items.map((i) => text(i[0]))).toEqual(["No figure appears twice", "A missing figure stays missing"]);
});

it("ends a list where the text goes on, and starts another one for another kind", () => {
  expect(parse("* a\n* b\n\nText\n\n* c").map((b) => b.kind)).toEqual(["list", "paragraph", "list"]);
  expect(parse("* a\n\n* b\n\n    more of b\n").map((b) => b.kind)).toEqual(["list"]);
  expect(parse("* a\n1. b").map((b) => b.kind)).toEqual(["list", "list"]);
  expect(parse("Text\n\n---\n\n* * *\n").map((b) => b.kind)).toEqual(["paragraph", "rule", "rule"]);
});

it("reads bold, italics, code and links, one inside the other", () => {
  expect(inline("**Seen `x*y` before.** See [Section *7*](METHODOLOGY.md#7-seasonal-comparison).")).toEqual([
    { kind: "strong", children: [{ kind: "text", text: "Seen " }, { kind: "code", text: "x*y" }, { kind: "text", text: " before." }] },
    { kind: "text", text: " See " },
    { kind: "link", href: "METHODOLOGY.md#7-seasonal-comparison", children: [{ kind: "text", text: "Section " }, { kind: "em", children: [{ kind: "text", text: "7" }] }] },
    { kind: "text", text: "." },
  ]);
  expect(inline("(see https://www.eia.gov/a_(b).)")[1]).toMatchObject({ kind: "link", href: "https://www.eia.gov/a_(b" });
  expect(inline("[doi](https://doi.org/10.1007/s12182(016)y)")[0]).toMatchObject({ kind: "link", href: "https://doi.org/10.1007/s12182(016)y" });
});

it("cuts a document into sections that can be searched by every word in them", () => {
  const [first, second] = sections(parse("Before\n\n# Stocks\n\nDays of **Supply**\n\n* `W.stocks`\n\n| Line | Unit |\n|---|---|\n| Imports | kb/d |\n\n## Notes\n\n```\nA = B\n```\n"));
  expect(first).toEqual({ id: "stocks", level: 1, text: "Stocks", body: " days of supply w.stocks line unit imports kb/d" });
  expect(second!.body).toBe(" a = b");
});

it("leaves stars, brackets and tags alone that mark nothing", () => {
  for (const plain of ["5 * 3 * 2", "a*b*c", "[not a link]", "<version>", "**open", "`open"]) expect(words(inline(plain)), plain).toBe(plain);
  expect(inline("<img src=x onerror=alert(1)>")).toEqual([{ kind: "text", text: "<img src=x onerror=alert(1)>" }]);
  expect(words(inline("1\\. not a list, 2 \\* 3"))).toBe("1. not a list, 2 * 3");
});

it("reads BARREL's own documents without losing a table or leaving a mark in the text", async () => {
  const files = import.meta.glob<string>("../../../../{METHODOLOGY,DATA_SOURCES,DATA_COVERAGE,DATA_DICTIONARY,MODEL_VALIDATION,LIMITATIONS}.md", { query: "?raw", import: "default" });
  const all = await Promise.all(Object.entries(files).map(async ([path, load]) => [path, await load()] as const));
  expect(all.length).toBeGreaterThanOrEqual(6);
  for (const [path, source] of all) {
    const doc = parse(source), rows = source.split("\n").filter((l, i, lines) => /^\s*\|?\s*:?-{3,}/.test(l) && l.includes("|") && lines[i - 1]?.includes("|")).length;
    expect(doc.filter((b) => b.kind === "table").length, `tables of ${path}`).toBe(rows);
    const seen = JSON.stringify(doc, (key, value: unknown) => (key === "text" && typeof value === "string" ? value : value));
    expect(/"kind":"text","text":"[^"]*(\*\*|\]\()/.exec(seen)?.[0], `marks left in ${path}`).toBeUndefined();
  }
});
