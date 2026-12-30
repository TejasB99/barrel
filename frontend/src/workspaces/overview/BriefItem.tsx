import { cx, delta, num, withUnit } from "@/ui";
import { signClass } from "@/ui/figures";
import { Go } from "@/app/links";
import { HowRare } from "./bits";
import { causes, isAround, othersOf, type Item } from "./facts";
import s from "./brief.module.css";

/** One change: what happened, how it compares with its own history, the lines behind it, and where to look further. */
export function BriefItem({ item, brief }: { item: Item; /** One line, for the ordinary changes. */ brief?: boolean }) {
  if (brief) return <li className={cx(s.item, s.short)}><p><Go link={item.link}>{item.sentence}</Go></p><HowRare item={item} /></li>;
  const why = causes(item), around = isAround(item), unit = item.effect_unit === "%" ? "points" : item.effect_unit, [, ...context] = item.context;
  return (
    <li className={s.item}>
      <div>
        <p className={s.say}><Go link={item.link}>{item.sentence}</Go></p>
        <p className={s.context}>{[...(context.length ? context : item.context), ...othersOf(item).map((x, i) => (i ? x : `Also: ${x}`))].join(" ")}</p>
        {item.notes.map((n) => <p key={n} className={s.check}>Check: {n}</p>)}
        <p className={s.from}>{item.product_name}, {item.region_name}. {item.period}. Source: {item.source.url ? <a href={item.source.url} target="_blank" rel="noreferrer">{item.source.name}</a> : item.source.name}.</p>
      </div>
      <div className={s.why} data-tip={why.length ? item.lines_note : undefined}>
        {!why.length ? <p>{item.lines_note}</p> : (
          <table data-around={around || undefined}>
            <caption>{around ? "The balance around it" : "Contributing lines"}</caption>
            <tbody>{why.map((l, i) => <tr key={l.label}><td data-tip={`${l.label}: ${withUnit(l.value.value, l.value.unit)}${l.average !== null ? `, five-year average ${num(l.average, l.value.unit)}` : l.change !== null ? `, ${delta(l.change, l.value.unit)} on the week` : ""}`}>{l.label}</td><td className={signClass(l.effect, item.effect_unit)}>{delta(l.effect, item.effect_unit)}</td><td>{i === 0 && unit}</td></tr>)}</tbody>
          </table>
        )}
      </div>
      <HowRare item={item} />
    </li>
  );
}
