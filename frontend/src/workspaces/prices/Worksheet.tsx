import { useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useApp } from "@/app/store";
import { ClassTag, cx, day, Delta, num, Segmented, Select, TextButton, usePanelData, type DataClass, type Option } from "@/ui";
import { amountText, convert, money, OWN, shown, unitName, type AmountName, type Cell, type MoneyUnit, type NumberName, type UnitKey } from "./deal";
import type { Answer, AnswerLine, Row } from "./data";
import { charge, filing, tripDays, trips, type Tariff } from "./tariffs";
import type { Sheet } from "./useSheet";
import type { Pipes } from "./useWorked";
import s from "./worksheet.module.css";

export interface Route {
  from: string; to: string; setFrom: (id: string) => void; setTo: (id: string) => void; options: Option[];
  row: (id: string) => Row | undefined; /** The rows belong to the date on screen. */ settled: boolean;
}
interface WorksheetProps {
  sheet: Sheet; route: Route; stale: boolean;
  /** Pipeline tariffs on file, and the unit in which to list them. */
  pipes: Pipes; unit: UnitKey;
  /** Undefined while there is no answer that belongs to these prices. */
  answer: Answer | undefined;
  /** The answer without a sale price: only what does not depend on one is used. */
  partly: Answer | undefined;
}

const PER_UNIT: MoneyUnit[] = ["bbl", "gal", "cents"];
/** Lines that stay the same whatever the barrel is sold for. */
const FIXED = ["origin", "storage", "interest"], NO_LINES: AnswerLine[] = [];

/** Words for two widths. Beside the panel of sources there is room for one word only. The pointer shows the whole text, except inside a button with a tooltip of its own. */
const Words = ({ children, brief, full, bare }: { children: string; brief: string; full?: string; bare?: boolean }) => <><span className={s.long} data-tip={full} data-tip-cut={full || bare ? undefined : children}>{children}</span><span className={s.brief} data-tip={bare ? undefined : (full ?? children)}>{brief}</span></>;
const nothing = <span className={s.none}><Words brief="None">Not entered</Words></span>;

/**
 * The arithmetic of moving a barrel, line by line. Every cost has a cell for each unit: type in the one you were quoted
 * in and the others follow. Sums come from the server.
 */
export function Worksheet({ sheet, route, answer, partly, stale, pipes: { list, trip, settled }, unit }: WorksheetProps) {
  const { deal, draft, bad } = sheet, root = useRef<HTMLDivElement>(null);
  /** The column where Tab stops: the one used last, and before that the unit in which this product trades. */
  const [used, setColumn] = useState<MoneyUnit | null>(null), column = used ?? unit;
  const units: MoneyUnit[] = deal.volume ? [...PER_UNIT, "usd"] : PER_UNIT, lines = answer?.lines ?? partly?.lines.filter((l) => FIXED.includes(l.id)) ?? NO_LINES, line = (id: string) => lines.find((l) => l.id === id);
  const { loading_date: loaded, sale_date: sold, bill_pct: bill, bill_term: term, bill_date: quoted } = answer ?? partly ?? {}, days = typeof trip?.days === "number", share = typeof trip?.loss_pct === "number";
  /** Days from loading to sale. The interest runs for as long as that. */
  const held = (deal.transit ?? (days ? trip.days! : 0)) + (deal.hold ?? 0);

  const focus = (el: Element | null | undefined) => (el as HTMLInputElement | null | undefined)?.focus();
  /** One line up or down, in the same column if that line has it. */
  const go = (from: HTMLInputElement, step: number) => {
    const rows = [...root.current!.querySelectorAll("[data-line]")].filter((l) => l.querySelector("input")), next = rows[rows.indexOf(from.closest("[data-line]")!) + step];
    if (next) focus(next.querySelector(`input[data-col="${column}"]`) ?? next.querySelector("input"));
    else { sheet.commit(); requestAnimationFrame(() => from.select()); }
  };
  const side = (from: HTMLInputElement, step: number) => { const all = [...from.closest("[data-line]")!.querySelectorAll("input")]; focus(all[all.indexOf(from) + step]); };
  const key = (e: KeyboardEvent<HTMLInputElement>) => {
    const box = e.currentTarget, { selectionStart: a, selectionEnd: b, value } = box, whole = a === 0 && b === value.length;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Enter" || e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (!bad) go(box, e.key === "ArrowUp" || (e.key === "Enter" && e.shiftKey) ? -1 : 1); }
    else if (e.key === "ArrowLeft" && (whole || b === 0) && !e.shiftKey) { e.preventDefault(); if (!bad) side(box, -1); }
    else if (e.key === "ArrowRight" && (whole || a === value.length) && !e.shiftKey) { e.preventDefault(); if (!bad) side(box, 1); }
    else if (e.key === "Escape" && draft) { e.preventDefault(); sheet.cancel(); requestAnimationFrame(() => box.select()); }
  };

  /** A cell to type in. In a line with several units, Tab stops once, in the column used last. */
  const box = (cell: Cell, label: string, more: { col?: MoneyUnit; fallback?: string; placeholder?: string; width?: number; tip?: string } = {}) => {
    const typing = draft?.cell === cell, text = typing ? draft.text : shown(deal, cell), amount = more.col && deal[cell.split(".")[0] as AmountName];
    return (
      <input className={cx(s.box, !text && !typing && s.given, amount && amount.unit !== more.col && s.converted)} data-cell={cell} data-col={more.col} data-tip={more.tip} inputMode="decimal" autoComplete="off" spellCheck={false} aria-label={label} aria-invalid={(typing && bad) || undefined}
        style={more.width ? { width: more.width } : undefined} placeholder={more.placeholder} tabIndex={more.col && more.col !== column ? -1 : 0} value={text || (typing ? "" : (more.fallback ?? ""))}
        onFocus={(e) => { if (more.col) setColumn(more.col); e.currentTarget.select(); }} onChange={(e) => sheet.edit(cell, e.target.value)} onBlur={sheet.commit} onKeyDown={key} />
    );
  };
  const inline = (name: NumberName, label: string, width: number, placeholder?: string, tip?: string) => box(name, label, { width, placeholder, tip });

  const mistake = (names: string[]) => bad && names.includes(draft!.cell.split(".")[0]!) && <span className={s.bad} role="alert"><Words brief="Not valid">Enter a number, such as 9.5</Words></span>;
  /** Where a figure comes from, in a few words that fit. The pointer shows the server's whole sentence. A button after it is never cut. */
  const from = (of: DataClass, text: string, brief: string, more: { full?: string; button?: ReactNode } = {}) => <span className={s.from}><ClassTag of={of} /><Words brief={brief} full={more.full}>{text}</Words>{more.button}</span>;
  const typedIn = (name: AmountName, button?: ReactNode) => from("SCENARIO", `You entered ${amountText(deal[name]!)}`, button ? "" : "You", { button });
  const sums = (id: string, blank = false) => units.map((u) => { const l = line(id); return <td key={u} className={s.sum}>{l && !blank ? money(u === "usd" ? l.cargo_usd : l.value[u], u) : ""}</td>; });

  const undo = (name: AmountName) => <TextButton onClick={() => sheet.change({ [name]: undefined })}>Undo</TextButton>;

  /** A cost typed in any unit. A filed tariff stands in the cells until the reader types another amount. */
  const cost = (name: AmountName, sign: string, label: string, more: { tip?: string; under?: boolean; beside?: ReactNode; filed?: Tariff; source?: ReactNode } = {}) => (
    <tr key={`${name} cost`} data-line={name} className={more.under ? s.under : undefined}>
      <td className={s.sign}>{sign}</td>
      <th scope="row" data-tip={more.beside ? undefined : more.tip}>{more.beside ? <span className={s.words}><span data-tip={more.tip}>{label}</span><span className={s.pick}>{more.beside}</span></span> : label}</th>
      {units.map((u) => <td key={u}>{box(`${name}.${u}`, `${label}, ${u === "usd" ? "dollars for the cargo" : unitName(u)}`, { col: u, fallback: more.filed && onFile(more.filed, u) })}</td>)}
      <td className={s.source}>{mistake([name]) || (deal[name] ? typedIn(name, more.filed && undo(name)) : more.source ?? nothing)}</td>
    </tr>
  );
  const onFile = (t: Tariff, u: MoneyUnit) => money(u !== "usd" ? t.cost[u] : t.cost.bbl === null ? null : convert({ value: t.cost.bbl, unit: "bbl" }, "usd", deal.volume), u);
  /** Pipelines publish their tariffs, so this is the one cost that BARREL can offer. Picking one replaces an amount that was typed before. */
  const tariff = () => {
    const offers = list.data?.tariffs ?? [], best = offers.find((t) => t.fits), use = (id: string) => sheet.change(id ? { pipe: id, tariff: undefined } : { pipe: undefined });
    return cost("tariff", "+", "Pipeline tariff", {
      tip: list.data?.note, filed: trip, beside: offers.length > 0 && <Select small label="Filed tariff" value={deal.pipe ?? ""} onChange={use} options={trips(offers, unit)} />,
      source: trip ? <span className={s.from}><ClassTag of={trip.data_class} /><TextButton data-tip={trip.name} onClick={() => useApp.getState().explainCalculation(filing(trip, unit))}><Words bare brief="Filed">{`Filed tariff, ${day(trip.effective)}`}</Words></TextButton></span>
        : list.error ? <span className={s.from}><span className={s.none} data-tip-cut="Filed tariffs did not load.">Filed tariffs did not load.</span><TextButton onClick={() => void list.refetch()}>Try again</TextButton></span>
        : deal.pipe ? settled && <span className={s.none}><Words brief="None">No filed tariff for these prices</Words></span>
        : best && <TextButton data-tip={`${best.name}, in force from ${day(best.effective)}. Fills in the filed tariff and the days of a typical trip.`} onClick={() => use(best.route)}><Words bare brief="Use filed">{`Use ${best.pipeline}, ${charge(best, unit)}`}</Words></TextButton>,
    });
  };
  /**
   * A cost worked out from the numbers beside its name. `filled` means that the pipeline supplies a number, so without an answer
   * nothing can be said about the line.
   */
  const worked = (id: string, sign: string, label: ReactNode, names: NumberName[], says: { text: string; brief: string; none?: ReactNode; filled?: boolean }) => {
    const l = line(id), silent = l || (!says.filled && names.every((n) => deal[n] === undefined));
    return (
      <tr key={id} data-line={id}>
        <td className={s.sign}>{sign}</td><th scope="row"><span className={s.words}>{label}</span></th>{sums(id, !l?.entered)}
        <td className={s.source}>{mistake(names) || (l?.entered ? from(l.data_class, says.text, says.brief, { full: l.source }) : silent && (says.none ?? nothing))}</td>
      </tr>
    );
  };
  /** A price: published unless the reader types another. */
  const price = (name: "origin" | "destination", id: string) => {
    const l = line(name), typed = !!deal[name], row = route.row(id), label = name === "origin" ? "Origin price" : "Destination price", published = id !== OWN && !(name === "destination" && deal.forward);
    // Before the first answer, and when the server refuses an entry, the board still knows the published price.
    const known = !l && published && !typed && route.settled ? row : undefined, value = l?.value ?? known?.all_units, ref = (known || row?.date === loaded) && row?.ref;
    const isMine = row?.kind === "import", who = isMine ? "Your file" : "EIA", when = l ? loaded : known?.date, of = l?.data_class ?? known?.data_class, said = when && of && { of, words: <Words brief={who}>{`${who}, ${day(when)}`}</Words> };
    return (
      <tr key={name} data-line={name} className={name === "destination" ? s.first : undefined}>
        <td className={s.sign} /><th scope="row"><span className={s.words}>{label}<i>{id === OWN ? "yours" : row?.short}</i></span></th>
        {units.map((u) => <td key={u} className={u === "usd" ? s.sum : undefined}>{u === "usd" ? money(l?.cargo_usd, "usd") : box(`${name}.${u}`, `${label}, ${unitName(u)}`, { col: u, fallback: published && !typed ? money(value?.[u], u) : "" })}</td>)}
        <td className={s.source}>
          {mistake([name]) || (typed ? typedIn(name, published && undo(name))
            : !published ? <span className={s.need}><Words brief="Needed">{deal.forward && name === "destination" ? (sold ? `Enter the price for ${day(sold)}` : "Enter the price on the day of sale") : "Enter a price"}</Words></span>
            : said && <span className={s.from}><ClassTag of={isMine ? "YOURS" : said.of} />{ref ? <TextButton onClick={() => useApp.getState().explain(ref)}>{said.words}</TextButton> : said.words}</span>)}
        </td>
      </tr>
    );
  };

  // The file has to say which prices it compares. On screen the two lists above the lines do.
  const buy = route.row(route.from)?.short ?? "your price", sell = route.row(route.to)?.short ?? "your price";
  const table = useMemo(() => answer && ({
    name: "Arbitrage worksheet", columns: [{ label: "Line" }, ...PER_UNIT.map((u) => ({ label: "Amount", unit: unitName(u) })), ...(answer.cargo ? [{ label: "Cargo", unit: "$" }] : []), { label: "Source" }],
    rows: () => answer.lines.map((l) => [l.id === "origin" ? `${l.label}, ${buy}` : l.id === "destination" ? `${l.label}, ${sell}` : l.label, l.value.bbl, l.value.gal, l.value.cents, ...(answer.cargo ? [l.cargo_usd] : []), l.source]),
  }), [answer, buy, sell]);
  usePanelData(table ?? null, "table");

  const forward = (on: boolean) => { sheet.change({ forward: on || undefined, destination: undefined }); if (on) requestAnimationFrame(() => focus(root.current?.querySelector(`[data-line="destination"] input[data-col="${column === "usd" ? "cents" : column}"]`))); };
  const margin = line("margin");
  return (
    <div ref={root} className={s.sheet} data-stale={stale}>
      <div className={s.move} data-line="move">
        <Select small label="Buy" prefix="Buy" value={route.from} onChange={route.setFrom} options={route.options} />
        <Select small label="Sell" prefix="Sell" value={route.to} onChange={route.setTo} options={route.options} />
        <Segmented small label="Price at the destination" value={deal.forward ? "forward" : "spot"} onChange={(v) => forward(v === "forward")} options={[{ value: "spot", label: "Spot", tip: "The published price on the loading day" }, { value: "forward", label: "Forward", tip: "Your own price for the day of sale. EIA stopped publishing futures prices in April 2024, so BARREL has none." }]} />
        <label>Transit {inline("transit", "Transit, days", 40, days ? String(trip.days) : "0", trip && `Leave it empty to use the days in grey. ${tripDays(trip)}`)} days</label>
        <label>Cargo {inline("volume", "Cargo, barrels", 70, "barrels")} bbl</label>
      </div>
      <table aria-label="Arbitrage worksheet">
        <colgroup><col className={s.cSign} /><col className={s.cName} />{units.map((u) => <col key={u} className={u === "usd" ? s.cCargo : s.cUnit} />)}<col /></colgroup>
        <thead><tr><th colSpan={2} scope="col">Line</th>{units.map((u) => <th key={u} scope="col" className={s.unit}>{u === "usd" ? "$, cargo" : unitName(u)}</th>)}<th scope="col" className={s.source}>Source</th></tr></thead>
        <tbody>
          {price("origin", route.from)}
          {cost("freight", "+", "Freight")}
          {tariff()}
          {cost("terminal", "+", "Terminal fees")}
          {worked("storage", "+", <>Storage for {inline("hold", "Storage, days", 40)} days</>, ["hold"], { text: `Monthly rate × ${shown(deal, "hold")} ÷ 30`, brief: "You" })}
          {cost("storage", "", "at a monthly rate of", { tip: "What the tank costs for 30 days", under: true })}
          {worked("interest", "+", <>Interest at {inline("rate", "Interest rate, percent a year", 44, typeof bill === "number" ? num(bill, "", 2) : "rate", "Leave it empty to use the Treasury bill rate of the day, in grey.")}% a year</>, ["rate"],
            { text: deal.rate !== undefined ? "You entered the rate" : term ? `US Treasury ${term} bill` : "No rate on file", brief: deal.rate !== undefined ? "You" : term ? "T-bill" : "No rate", none: <span className={s.none}><Words brief="No days">No days, so no interest</Words></span>, filled: held > 0 })}
          <tr data-line="year" className={s.under}>
            <td /><th scope="row" colSpan={1 + units.length}><span className={s.words}>plus a lender's margin of {inline("lender", "Lender's margin, percent a year", 40, "0")}%, on a year of <Segmented small label="Days in the interest year" value={deal.year360 ? "360" : "365"} onChange={(v) => sheet.change({ year360: v === "360" || undefined })} options={[{ value: "365", label: "365" }, { value: "360", label: "360", tip: "Many dollar loans count a year as 360 days" }]} /> days</span></th>
            <td className={s.source}>{mistake(["lender"]) || (line("interest")?.entered && <span className={s.none}><Words brief={`${num(held, "", held % 1 ? 1 : 0)} days`}>{`${quoted && deal.rate === undefined ? `of ${day(quoted)}, ` : ""}for ${num(held, "", held % 1 ? 1 : 0)} days`}</Words></span>)}</td>
          </tr>
          {worked("losses", "+", <>Losses of {inline("loss", "Losses, percent of the volume", 44, share ? String(trip.loss_pct) : undefined, share ? "Leave it empty to use the share that the pipeline keeps, in grey" : undefined)}% of the volume</>, ["loss"], { text: share && deal.loss === undefined ? "What the pipeline keeps" : "At the destination price", brief: share && deal.loss === undefined ? "Filed" : "You", filled: share })}
          {cost("other", "+", "Other costs", { tip: "Inspection, demurrage, renewable fuel credits. A credit takes a minus sign." })}
          {cost("quality", "\u2212", "Quality premium", { tip: "What your cargo is worth above the quoted grade. A discount takes a minus sign." })}
          <tr className={s.total}><td className={s.sign}>=</td><th scope="row">Landed cost</th>{sums("landed")}<td className={s.source}>{answer && <span className={s.none}><Words brief="Sum">Sum of the lines above</Words></span>}</td></tr>
          {price("destination", route.to)}
          <tr className={cx(s.total, s.margin)}><td className={s.sign}>=</td><th scope="row">Margin</th>{units.map((u) => <td key={u} className={s.sum}>{margin && <Delta value={u === "usd" ? margin.cargo_usd : margin.value[u]} unit={u === "usd" ? "kb" : unitName(u)} />}</td>)}<td className={s.source}>{answer && <span className={s.none}><Words brief="">Destination minus landed cost</Words></span>}</td></tr>
        </tbody>
      </table>
    </div>
  );
}
