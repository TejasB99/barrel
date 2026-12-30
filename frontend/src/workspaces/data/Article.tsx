import { memo, type ReactNode } from "react";
import { cx } from "@/ui";
import { words as plain, type Block, type Inline } from "./markdown";
import { target, type Target } from "./documents";
import { Out } from "./parts";
import s from "./article.module.css";

interface Props {
  blocks: Block[];
  /** The document these blocks are from: links such as "#notes" stay inside it. */
  doc: string;
  onOpen: (to: Extract<Target, { kind: "section" }>) => void;
  /** The title of a document. The documents call each other by their file names, which say nothing to a reader. */
  titleOf: (doc: string) => string | undefined;
}

/** A document as React elements. Nothing here can turn text into HTML, whatever a document holds. */
export const Article = memo(function Article({ blocks, doc, onOpen, titleOf }: Props) {
  const words = (all: Inline[]): ReactNode => all.map((x, i) => {
    switch (x.kind) {
      case "text": return x.text;
      case "code": return <code key={i}>{x.text}</code>;
      case "strong": return <strong key={i}>{words(x.children)}</strong>;
      case "em": return <em key={i}>{words(x.children)}</em>;
      case "link": {
        const to = target(x.href, doc);
        if (!to) return <span key={i}>{words(x.children)}</span>;
        if (to.kind === "page") return <Out key={i} href={to.url}>{words(x.children)}</Out>;
        const [, file, rest = ""] = /^([\w./-]+\.md)(.*)$/.exec(plain(x.children)) ?? [], title = file && titleOf(to.doc);
        return <button key={i} type="button" className={s.link} onClick={() => onOpen(to)}>{title ? `${title}${rest}` : words(x.children)}</button>;
      }
    }
  });
  const draw = (all: Block[]): ReactNode => all.map((b, i) => {
    switch (b.kind) {
      case "heading": { const H = (`h${Math.min(6, b.level + 1)}`) as "h2"; return <H key={i} data-heading={b.id} tabIndex={-1} className={cx(b.level === 1 ? s.first : b.level === 2 ? s.second : s.third)}>{words(b.children)}</H>; }
      case "paragraph": return <p key={i}>{words(b.children)}</p>;
      case "code": return <pre key={i} tabIndex={0}><code>{b.text}</code></pre>;
      case "quote": return <blockquote key={i}>{draw(b.children)}</blockquote>;
      case "rule": return <hr key={i} />;
      case "list": { const items = b.items.map((x, k) => <li key={k}>{draw(x)}</li>); return b.ordered ? <ol key={i} start={b.start}>{items}</ol> : <ul key={i}>{items}</ul>; }
      case "table": return (
        <div key={i} className={s.wide}>
          <table>
            <thead><tr>{b.head.map((c, k) => <th key={k} data-align={b.align[k]}>{words(c)}</th>)}</tr></thead>
            <tbody>{b.rows.map((r, n) => <tr key={n}>{r.map((c, k) => <td key={k} data-align={b.align[k]}>{words(c)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      );
    }
  });
  return <div className={s.text}>{draw(blocks)}</div>;
});
