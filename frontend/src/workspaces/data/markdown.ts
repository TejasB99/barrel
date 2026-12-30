/**
 * Reads the Markdown of BARREL's own documents: headings, paragraphs, lists, tables, code, quotes and links.
 * It returns data and never HTML, so a tag in a document is only text on the screen.
 */

export type Inline =
  | { kind: "text"; text: string }
  | { kind: "code"; text: string }
  | { kind: "strong"; children: Inline[] }
  | { kind: "em"; children: Inline[] }
  | { kind: "link"; href: string; children: Inline[] };

export type Align = "left" | "right" | "center" | undefined;

export type Block =
  | { kind: "heading"; level: number; id: string; text: string; children: Inline[] }
  | { kind: "paragraph"; children: Inline[] }
  | { kind: "code"; lang: string; text: string }
  | { kind: "list"; ordered: boolean; start: number; items: Block[][] }
  | { kind: "table"; align: Align[]; head: Inline[][]; rows: Inline[][][] }
  | { kind: "quote"; children: Block[] }
  | { kind: "rule" };

export interface Heading { id: string; level: number; text: string }

const FENCE = /^(\s*)(`{3,}|~{3,})\s*([\w-]*)/;
const HEADING = /^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$/;
const RULE = /^ {0,3}([-*_])(?:\s*\1){2,}\s*$/;
const ITEM = /^(\s*)([*+-]|\d{1,9}[.)])(\s+)(\S.*)$/;
const DIVIDER = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$/;
const QUOTE = /^ {0,3}>\s?/;

const blank = (line: string | undefined) => line === undefined || !line.trim();
const indent = (line: string) => line.length - line.trimStart().length;
const isTable = (lines: string[], i: number) => lines[i]!.includes("|") && !!lines[i + 1]?.includes("-") && lines[i + 1]!.includes("|") && DIVIDER.test(lines[i + 1]!);
/** A line that ends the paragraph in front of it. */
const interrupts = (lines: string[], i: number) => FENCE.test(lines[i]!) || HEADING.test(lines[i]!) || RULE.test(lines[i]!) || QUOTE.test(lines[i]!) || ITEM.test(lines[i]!) || isTable(lines, i);

/** The whole document. Two headings with the same words get different ids, by the rule that GitHub uses. */
export function parse(markdown: string): Block[] {
  const used = new Map<string, number>();
  const name = (text: string) => {
    const base = slug(text), n = used.get(base);
    used.set(base, (n ?? -1) + 1);
    return n === undefined ? base : `${base}-${n + 1}`;
  };
  return blocks(markdown.replace(/\r\n?/g, "\n").split("\n"), name);
}

/** The part of an address after `#` that leads to a heading. */
export const slug = (text: string) => text.toLowerCase().trim().replace(/[^\p{L}\p{N}\s_-]/gu, "").replace(/\s/g, "-");

/** The headings of a document, for its table of contents. */
export const headings = (all: Block[]): Heading[] => all.flatMap((b) => (b.kind === "heading" ? [{ id: b.id, level: b.level, text: b.text }] : []));

export interface Section extends Heading { /** Everything under the heading, up to the next one, in small letters. */ body: string }

/** The document cut at its headings, for searching. */
export function sections(all: Block[]): Section[] {
  const out: Section[] = [];
  for (const b of all) {
    if (b.kind === "heading") out.push({ id: b.id, level: b.level, text: b.text, body: "" });
    else if (out.length) out.at(-1)!.body += ` ${plain(b).toLowerCase()}`;
  }
  return out;
}

function plain(b: Block): string {
  switch (b.kind) {
    case "heading": case "paragraph": return words(b.children);
    case "code": return b.text;
    case "list": return b.items.flat().map(plain).join(" ");
    case "table": return [b.head, ...b.rows].flat().map(words).join(" ");
    case "quote": return b.children.map(plain).join(" ");
    case "rule": return "";
  }
}

/** The words of a passage without its marks. */
export const words = (inlines: Inline[]): string => inlines.map((x) => (x.kind === "text" || x.kind === "code" ? x.text : words(x.children))).join("");

function blocks(lines: string[], name: (text: string) => string): Block[] {
  const out: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i]!;
    if (blank(line)) { i++; continue; }

    const fence = FENCE.exec(line);
    if (fence) {
      const [, pad = "", mark = "", lang = ""] = fence, body: string[] = [];
      for (i++; i < lines.length && !lines[i]!.trimStart().startsWith(mark); i++) body.push(lines[i]!.slice(Math.min(pad.length, indent(lines[i]!))));
      i++;
      out.push({ kind: "code", lang, text: body.join("\n") });
      continue;
    }

    const heading = HEADING.exec(line);
    if (heading) {
      const children = inline(heading[2]!), text = words(children);
      out.push({ kind: "heading", level: heading[1]!.length, id: name(text), text, children });
      i++;
      continue;
    }

    if (RULE.test(line)) { out.push({ kind: "rule" }); i++; continue; }

    if (isTable(lines, i)) {
      const head = cells(line), align = cells(lines[i + 1]!).map((c): Align => (/^:-*:$/.test(c) ? "center" : c.endsWith(":") ? "right" : c.startsWith(":") ? "left" : undefined)), rows: Inline[][][] = [];
      for (i += 2; !blank(lines[i]) && lines[i]!.includes("|"); i++) { const row = cells(lines[i]!); rows.push(head.map((_, c) => inline(row[c] ?? ""))); }
      out.push({ kind: "table", align, head: head.map(inline), rows });
      continue;
    }

    if (QUOTE.test(line)) {
      const body: string[] = [];
      for (; !blank(lines[i]) && QUOTE.test(lines[i]!); i++) body.push(lines[i]!.replace(QUOTE, ""));
      out.push({ kind: "quote", children: blocks(body, name) });
      continue;
    }

    if (ITEM.test(line)) {
      const [list, next] = readList(lines, i, name);
      out.push(list);
      i = next;
      continue;
    }

    const text = [line.trim()];
    for (i++; !blank(lines[i]) && !interrupts(lines, i); i++) text.push(lines[i]!.trim());
    out.push({ kind: "paragraph", children: inline(text.join("\n")) });
  }
  return out;
}

/** A list with everything that is indented under its items. Returns the list and the first line after it. */
function readList(lines: string[], from: number, name: (text: string) => string): [Block, number] {
  const first = ITEM.exec(lines[from]!)!, base = first[1]!.length, ordered = /\d/.test(first[2]!), items: string[][] = [];
  let i = from, offset = 0;
  while (i < lines.length) {
    const line = lines[i]!, item = ITEM.exec(line);
    if (item && indent(line) <= base && !RULE.test(line)) {
      if (/\d/.test(item[2]!) !== ordered) break;
      offset = item[1]!.length + item[2]!.length + item[3]!.length;
      items.push([item[4]!]);
    } else if (blank(line)) {
      // A blank line stays in the list only if the list goes on after it.
      const after = lines.slice(i).findIndex((x) => !blank(x)), next = after < 0 ? undefined : lines[i + after]!;
      if (next === undefined || !(indent(next) > base || (ITEM.test(next) && /\d/.test(ITEM.exec(next)![2]!) === ordered && !RULE.test(next)))) break;
      items.at(-1)!.push("");
    } else if (indent(line) > base) items.at(-1)!.push(line.slice(Math.min(offset, indent(line))));
    else if (!blank(lines[i - 1]) && !interrupts(lines, i)) items.at(-1)!.push(line.trim());
    else break;
    i++;
  }
  return [{ kind: "list", ordered, start: ordered ? parseInt(first[2]!, 10) : 1, items: items.map((x) => blocks(x, name)) }, i];
}

/** The cells of a table row. `\|` is a bar in the text, and so is a bar inside code. */
function cells(line: string): string[] {
  const text = line.trim().replace(/^\|/, ""), out = [""];
  let code = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i]!;
    if (c === "\\" && text[i + 1] === "|") { out[out.length - 1] += "|"; i++; continue; }
    if (c === "`") code = !code;
    if (c === "|" && !code) out.push(""); else out[out.length - 1] += c;
  }
  if (!out.at(-1)!.trim() && out.length > 1) out.pop();
  return out.map((c) => c.trim());
}

const WORD = /[\p{L}\p{N}]/u;

/** Code, bold, italics and links. Whatever does not form a pair stays as it was typed. */
export function inline(text: string): Inline[] {
  const out: Inline[] = [];
  let plain = "";
  const flush = () => { if (plain) out.push({ kind: "text", text: plain }); plain = ""; };
  const add = (node: Inline) => { flush(); out.push(node); };
  for (let i = 0; i < text.length;) {
    const c = text[i]!, rest = text.slice(i);
    if (c === "\\" && /[!-/:-@[-`{-~]/.test(text[i + 1] ?? "")) { plain += text[i + 1]; i += 2; continue; }
    if (c === "`") {
      const mark = /^`+/.exec(rest)![0], end = text.indexOf(mark, i + mark.length);
      if (end > 0) { add({ kind: "code", text: text.slice(i + mark.length, end).replace(/\n/g, " ").replace(/^ (.*\S.*) $/, "$1") }); i = end + mark.length; continue; }
      plain += mark; i += mark.length; continue;
    }
    if (c === "[") {
      const close = partner(text, i, "[", "]"), end = close > 0 && text[close + 1] === "(" ? partner(text, close + 1, "(", ")") : -1;
      if (end > 0) {
        add({ kind: "link", href: text.slice(close + 2, end).trim().replace(/\s+"[^"]*"$/, "").replace(/^<(.*)>$/, "$1"), children: inline(text.slice(i + 1, close)) });
        i = end + 1;
        continue;
      }
    }
    const address = c === "<" ? /^<(https?:\/\/[^\s>]+)>/.exec(rest) : c === "h" && !WORD.test(text[i - 1] ?? "") ? /^(https?:\/\/[^\s<>)\]]*[^\s<>)\].,;:!?'"])/.exec(rest) : null;
    if (address) { add({ kind: "link", href: address[1]!, children: [{ kind: "text", text: address[1]! }] }); i += address[0].length; continue; }
    if (c === "*") {
      const mark = rest.startsWith("**") ? "**" : "*", end = closing(text, i, mark);
      if (end > 0) { add({ kind: mark === "**" ? "strong" : "em", children: inline(text.slice(i + mark.length, end)) }); i = end + mark.length; continue; }
      plain += mark; i += mark.length; continue;
    }
    plain += c === "\n" ? " " : c;
    i++;
  }
  flush();
  return out;
}

/** Where the bracket that opens at `from` closes, or -1. Code in between does not count. */
function partner(text: string, from: number, open: string, close: string): number {
  let depth = 0;
  for (let i = from; i < text.length; i++) {
    const c = text[i];
    if (c === "\\") { i++; continue; }
    if (c === "`") { const end = text.indexOf("`", i + 1); if (end > 0) { i = end; continue; } }
    if (c === open) depth++;
    else if (c === close && --depth === 0) return i;
  }
  return -1;
}

/** Where the emphasis that opens at `from` ends, or -1. A star between spaces or digits is a multiplication sign. */
function closing(text: string, from: number, mark: string): number {
  if (/\s/.test(text[from + mark.length] ?? " ") || (mark === "*" && WORD.test(text[from - 1] ?? ""))) return -1;
  for (let i = from + mark.length; i < text.length; i++) {
    const c = text[i];
    if (c === "\\") { i++; continue; }
    if (c === "`") { const end = text.indexOf("`", i + 1); if (end > 0) { i = end; continue; } }
    if (!text.startsWith(mark, i)) continue;
    if (mark === "*" && text[i + 1] === "*") { i++; continue; }            // the start or the end of bold text inside italics
    if (!/\s/.test(text[i - 1]!) && (mark === "**" || !WORD.test(text[i + 1] ?? ""))) return i;
  }
  return -1;
}
