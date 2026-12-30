import { useMemo, type ReactNode } from "react";
import { buildUrl } from "@/api/client";
import { useLabel } from "@/api/hooks";
import { FileLink } from "@/app/FileLink";
import { useForecast } from "@/app/forecast";
import { balanceGap, laterDate, usePeriod, useReferenceMark, useVocab, type Vocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { shownPeriod } from "@/app/periods";
import { useApp, type Freq } from "@/app/store";
import { Button, DataTable, Empty, ErrorNote, Panel, PanelGrid, period, Select, Skeleton, SplitPane, Tabs, useSize, Workspace, type Children, type Option } from "@/ui";
import { ChangePanel } from "./ChangePanel";
import { layout, REPORT, SHOW, TintKey, type Side } from "./columns";
import { linesOf, merge, paired, useBalance, useParts, type Balance as Answer, type Line, type Parts, type Question, type Subject } from "./data";
import { useExtraColumns } from "./extensions";
import { inSight, isIdle } from "./facts";
import { nextMonth } from "./forward";
import { InventoryWaterfall } from "./InventoryWaterfall";
import { RowChart } from "./RowChart";
import { StocksOnly } from "./StocksOnly";
import s from "./balance.module.css";

const TOTALS = new Set(["total_supply", "total_disposition", "stocks_end"]);
/** Lines that stand beside the account and are not added up: the two sides of net receipts, and the test of the sum. */
const ASIDE = new Set(["receipts", "shipments", "residual"]);
const NONE: Line[] = [], NO_PERIODS: string[] = [];

/** The supply and demand workbook: every line of the balance over time, against its past, and what moved it. */
export default function Balance() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), freq = useApp((a) => a.freq), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), set = useApp((a) => a.set);
  const vocab = useVocab(), mark = useReferenceMark(), { latest, shown } = usePeriod(), gap = balanceGap(vocab, product, region, freq), ready = !!vocab.product(product) && !!vocab.region(region) && !gap;
  const [versus, setVersus] = useParam("vs", ""), [show, setShow] = useParam("show", "fit"), [picked, setPicked] = useParam("line", "stocks_end"), [opened, setOpened] = useParam("open", ""), [half, setHalf] = useParam<"change" | "stocks">("side", "change");
  const choices = useMemo(() => rivals(vocab, product, region, freq), [vocab, product, region, freq]), rival = choices.find((c) => c.value === versus)?.subject ?? null;

  // Any date after the last report asks for that report. So stepping through the months ahead, in forecast mode, loads nothing again.
  const next: Question = { product, region, freq, at: latest && shown === latest ? null : at }, main = useBalance(next, ready), first = useMemo(() => main.data && paired(main.data), [main.data]);
  const second = useBalance({ ...next, ...rival, at: first?.at ?? at }, ready && !!rival && !!first), beside = useMemo(() => (rival && second.data ? paired(second.data) : undefined), [rival, second.data]);
  // Everything on this screen changes at once, when all of the next answer is here. Until then it shows what was asked before.
  const stale = main.isPlaceholderData || (!!rival && second.isPlaceholderData);
  const { asked, balance, other, alone } = useLabel({ isPlaceholderData: stale }, { asked: next, balance: first, other: beside, alone: main.data?.periods.length === 1 });
  const open = useMemo(() => opened.split(",").filter(Boolean), [opened]), openSet = useMemo(() => new Set(open), [open]);
  const ours = useSide(balance, open), theirs = useSide(other, open);
  const lines = useMemo(() => merge(ours.lines, theirs.lines), [ours.lines, theirs.lines]), nameBeside = (b: Subject) => (other ? (balance?.product !== other.product ? vocab.product(b.product) : vocab.region(b.region))?.short : undefined);
  // Without a second side the second call is about the first, and nobody uses its answer.
  const extra = useExtraColumns({ ...asked, balance, beside: nameBeside(asked) }), extraB = useExtraColumns({ ...asked, ...(other && { product: other.product, region: other.region }), balance: other ?? balance, beside: other && nameBeside(other) });

  // In forecast mode the top bar can name a month after the last report. The panels under the table then follow it.
  const forecast = useForecast(asked), ahead = useMemo(() => (balance ? nextMonth(forecast, balance) : null), [forecast, balance]);

  const sides = useMemo((): Side[] => {
    const products = !!balance && !!other && balance.product !== other.product;
    const name = (b: Subject) => (products ? (vocab.product(b.product)?.short ?? b.product) : (vocab.region(b.region)?.name ?? b.region));
    return [[balance, ours.all] as const, [other, theirs.all] as const].flatMap(([b, all]) => (b ? [{ balance: b, name: name(b), find: (l: Line) => all.get(l.id) }] : []));
  }, [balance, other, ours.all, theirs.all, vocab]);

  const [measure, size] = useSize<HTMLDivElement>(), [measureBelow, below] = useSize<HTMLDivElement>();
  const columns = useMemo(() => (sides.length && size.width ? layout(sides, [...ours.all.values(), ...theirs.all.values()], show, size.width, extra, extraB) : []), [sides, ours.all, theirs.all, show, size.width, extra, extraB]);
  // The periods that have a column. With two sides a letter stands before the name of each.
  const onScreen = useMemo(() => new Set(columns.map((c) => c.id.replace(/^[ab]\./, ""))), [columns]);

  if (gap) {
    const { fix } = gap, p = vocab.product(product), r = vocab.region(region), nearest = fix && <Button small onClick={() => set(fix.patch)}>{fix.label}</Button>;
    if (!latest || !p?.stock_regions.includes(region)) return <Workspace title="Supply and demand"><Empty title="There is no balance for this choice" action={nearest}>{gap.reason} {mark}</Empty></Workspace>;
    return <StocksOnly asked={{ ...next, at: shownPeriod(at, latest, freq) }} names={{ product: p.name, region: r?.name ?? region }} show={show} tools={<Select small label="History shown" prefix="History" value={show} onChange={setShow} options={SHOW[freq]} />} />;
  }

  const later = main.error?.status === 404 && shown ? laterDate(at, asOf, freq) : null;
  if (later) {
    return (
      <Workspace title="Supply and demand">
        <Empty title={`There is no balance for ${period(shown!, freq)}`} action={<Button small onClick={() => set(later.patch)}>{later.label}</Button>}>EIA's figures for {vocab.product(product)?.short} start later.</Empty>
      </Workspace>
    );
  }

  const under = (l: Line): Children<Line> => {
    if (!l.expandable) return undefined;
    const parts = [ours.parts.get(l.id), theirs.parts.get(l.id)].filter((p): p is Parts => p !== undefined), failed = parts.find((p) => p && "error" in p);
    if (!parts.length || parts.includes(null)) return null;
    if (failed) return (failed as { error: string }).error;
    const [a, b] = parts.map((p) => (p as { lines: Line[] }).lines), all = merge(a ?? NONE, b ?? NONE).filter((x) => sides.some((side) => { const mine = side.find(x); return mine && inSight(mine, side.balance.periods, onScreen); }));
    return all.length ? all : "BARREL has no figures for the parts of this line.";
  };
  const silent = other ? [] : [...ours.parts.values()].flatMap((p) => (p && "silent" in p ? p.silent : []));
  const unmatched = rival && second.error && balance && (second.error.status === 404 ? `${choices.find((c) => c.value === versus)!.label} has no figures for ${period(balance.at, balance.freq)}, so there is nothing to compare with.` : `The comparison could not be loaded. ${second.error.message}`);
  const notes: ReactNode[] = [...(unmatched ? [unmatched] : []), `Source: ${REPORT[asked.freq]}.`, <TintKey />, ...(balance?.notes ?? []), ...(silent.length ? [`No figures from EIA for: ${silent.join("; ")}.`] : [])];
  const line = ours.all.get(picked) ?? theirs.all.get(picked) ?? ours.all.get(picked.split("/")[0]!) ?? ours.all.get("stocks_end");
  const name = sides[0]?.name ?? "", monthly = asked.freq === "M", many = monthly ? 120 : 260;
  // Four panels when there is height for them, three side by side, or two with a switch when the space is narrow.
  const wall = below.height >= 620, narrow = !wall && below.width > 0 && below.width < 1040;
  // The title of the screen names the place. Beside a second one, the panels say which of the two they are about.
  const place = !other ? undefined : other.product !== asked.product ? name : (vocab.region(asked.region)?.short ?? name);
  const shared = { asked, next, name, place, ahead, stale, selected: line?.id ?? null, onPick: setPicked };
  const waterfall = <InventoryWaterfall {...shared} />, change = <ChangePanel {...shared} lines={ours.lines} periods={balance?.periods ?? NO_PERIODS} alone={alone} />;
  const reported = balance && period(balance.at, balance.freq), when = ahead ? `${ahead.isForecast ? "forecast" : "estimate"} for ${period(ahead.month.month, "M")}, reported to ${reported}` : reported;
  const weight = (l: Line) => (TOTALS.has(l.id) ? "total" : ASIDE.has(l.id) || sides.every((side) => { const x = side.find(l); return !x || isIdle(x, asked.freq); }) ? "quiet" : undefined);

  return (
    <Workspace title="Supply and demand" subtitle={balance && `${balance.title}, ${when}${mark && `. ${mark}`}`}
      tools={<>
        <Select small label="Compare with" prefix="Compare with" value={rival ? versus : ""} onChange={setVersus} options={choices} />
        <Select small label="History shown" prefix="History" value={show} onChange={setShow} options={SHOW[freq]} />
      </>}>
      {/* The longest balance has 18 lines. With this height below, all of them are in sight in a window of 1440 by 900. */}
      <SplitPane id="balance" direction="column" initial="content" min={[180, 264]}>
        <Panel title={monthly ? "Monthly balance" : "Weekly balance"} stale={stale} hug
          tools={balance && <FileLink quiet small tip={`The last ${many} ${monthly ? "months" : "weeks"}, every line, with units`} url={buildUrl("/api/balance/export.csv", { ...asked, periods: many, as_of: asOf })}>CSV</FileLink>}
          footer={balance && <div className={s.notes}>{notes.map((n, i) => <span key={i}>{n} </span>)}</div>}>
          <div ref={measure} className={s.table}>
            {main.error ? <ErrorNote error={main.error} onRetry={() => void main.refetch()} /> : !balance ? <Skeleton rows={14} />
              : <DataTable label={`${balance.title}, ${balance.freq === "M" ? "monthly" : "weekly"} balance`} columns={columns} rows={lines} rowKey={(l) => l.id} childrenOf={under} open={openSet} onOpenChange={(o) => setOpened([...o].join(",") || null)}
                  selected={line?.id ?? null} onSelect={(l) => setPicked(l.id)} weight={weight} rowTip={(l) => l.about || undefined} startRight exportable={false} />}
          </div>
        </Panel>
        <div ref={measureBelow}>
          {line && balance && (
            <PanelGrid columns={wall || narrow ? "1fr 1fr" : "minmax(0, 1.05fr) minmax(0, 1fr) minmax(0, 1.1fr)"} rows={wall ? "1fr 1fr" : undefined}>
              <RowChart line={line} sides={sides} stale={stale} only={wall ? "season" : undefined} />
              {wall && <RowChart line={line} sides={sides} stale={stale} only="history" />}
              {narrow ? (
                <div className={s.switch}>
                  <Tabs label="Panel" value={half} onChange={setHalf} options={[{ value: "change", label: "Why it changed" }, { value: "stocks", label: "Opening to closing" }]} />
                  {half === "change" ? change : waterfall}
                </div>
              ) : <>{waterfall}{change}</>}
            </PanelGrid>
          )}
        </div>
      </SplitPane>
    </Workspace>
  );
}

/** One balance as lines, with the parts of the open ones, and everything by its id. */
function useSide(balance: Answer | undefined, open: string[]) {
  const lines = useMemo(() => (balance ? linesOf(balance) : NONE), [balance]), parts = useParts(balance, lines, open);
  const all = useMemo(() => new Map([...lines, ...[...parts.values()].flatMap((p) => (p && "lines" in p ? p.lines : NONE))].map((l) => [l.id, l])), [lines, parts]);
  return { lines, parts, all };
}

/** Regions and products that can stand beside the one on screen. */
function rivals(vocab: Vocab, product: string, region: string, freq: Freq): (Option & { subject: Subject | null })[] {
  const has = (p: string, r: string) => !balanceGap(vocab, p, r, freq);
  return [
    { value: "", label: "Nothing", subject: null },
    ...vocab.regions.filter((r) => r.id !== region && has(product, r.id)).map((r) => ({ value: r.id, label: r.name, group: "Regions", subject: { product, region: r.id } })),
    ...vocab.products.filter((p) => p.id !== product && has(p.id, region)).map((p) => ({ value: p.id, label: p.name, group: "Products", subject: { product: p.id, region } })),
  ];
}
