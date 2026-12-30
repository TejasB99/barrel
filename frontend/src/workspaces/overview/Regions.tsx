import { useMemo } from "react";
import { hasScreen } from "@/app/links";
import { titleOf, useVocab } from "@/app/meta";
import { useActiveScenario } from "@/app/scenario";
import { useApp } from "@/app/store";
import { useWatchlist } from "@/app/watch";
import { Button, DataTable, day, Empty, inSentence, month, Panel, TextButton, useSize } from "@/ui";
import { Dated, File } from "./bits";
import { useRegions } from "./data";
import { extrasFor, isExtra, outside, roomBeside, type Extra } from "./facts";
import { isPlace, regionColumns } from "./region-columns";
import s from "./overview.module.css";

/**
 * Every region against normal, from the East Coast to the West Coast. A wider table adds what each one uses, and how much of
 * its supply comes from outside. The figures of one month stand together, after those of the week.
 */
export function Regions({ room }: { /** Lines that fit. If one is free, a sentence explains the gaps. */ room: number }) {
  const { query, rows, shown, isStale, scores, lines, lost } = useRegions(), { data } = query, vocab = useVocab(), region = useApp((a) => a.region), pointed = useApp((a) => a.hoverRegion), [list] = useWatchlist(), { selectRegion, hover, open } = useApp.getState(), [box, { width }] = useSize<HTMLDivElement>();
  const product = vocab.product(shown), name = product?.name ?? shown, week = data?.weekly_period, monthly = data?.monthly_period, isCrude = shown === "CRUDE";
  const score = useMemo(() => new Map(scores?.cells.filter((c) => c.product === shown).map((c) => [c.region, c])), [scores, shown]), stocksWide = rows.some((r) => (r.stocks?.value ?? 0) >= 999.95) ? 60 : 50;
  const overlay = useActiveScenario()?.overlay, scenario = useMemo(() => {
    const cells = overlay?.cells.filter((c) => c.product === shown) ?? [];
    return overlay && cells.length ? { name: overlay.name, day: overlay.end, cells: new Map(cells.map((c) => [c.region, c])) } : null;
  }, [overlay, shown]);
  const offered = useMemo((): Record<Extra, boolean> => ({
    days: rows.some((r) => r.days_supply), utilization: rows.some((r) => r.utilization), year: rows.length > 0, outside: rows.some((r) => outside(r) !== null),
    // EIA books all ethanol as an input of refineries and blenders, so its demand is zero everywhere and says nothing.
    use: rows.some((r) => (isCrude ? r.production : r.product_supplied)?.value),
  }), [rows, isCrude]);
  const extras = useMemo(() => extrasFor(roomBeside(width, stocksWide, score.size > 0, !!scenario), (id) => offered[id]), [width, stocksWide, score, scenario, offered]);
  const columns = useMemo(() => regionColumns({ rows, product: shown, name, monthly, lines, score, scoresAt: scores?.at, offered, stocks: stocksWide, scenario, list }), [rows, shown, name, monthly, lines, score, scores, offered, stocksWide, scenario, list]);
  const fitting = useMemo(() => columns.filter((c) => !isExtra(c.id) || extras.has(c.id)), [columns, extras]), figures = useMemo(() => columns.filter((c) => c.id !== "year" && c.id !== "watch"), [columns]);

  // What the grey columns are, and what the gaps in the table mean.
  const listed = (of: [Extra, string][]) => join(of.flatMap(([id, words]) => (extras.has(id) ? [words] : []))), hasUse = extras.has("use"), hasMonths = extras.has("days") || extras.has("outside") || (hasUse && !isCrude);
  const weekly = week ? `the week to ${day(week)}` : "this week", gaps = listed([["days", "days of supply"], ["use", isCrude ? "refinery runs" : "demand"], ["outside", "outside supply"], ["utilization", "utilization"]]);
  const note = rows.some((r) => /^P1[A-C]$/.test(r.id)) ? gaps && `n/r: EIA publishes ${gaps} for whole PADDs only.`
    : rows.length === 1 && rows[0]!.id === "US" ? `For ${weekly}, EIA has stocks of ${inSentence(name)} for the whole country only.` : `EIA publishes no weekly stocks of ${inSentence(name)} for the parts of the East Coast.`;
  const none = () => {
    const isMonthly = !!product?.monthly_regions.length && hasScreen("balance");
    return <Empty title="There are no weekly stocks" action={isMonthly && <Button small onClick={() => open("balance", { freq: "M" })}>Open supply and demand</Button>}>EIA publishes none of {inSentence(name)}{product?.stock_regions.length ? ` for ${weekly}` : ""}.{isMonthly && " Its stocks and its balance are monthly figures."}</Empty>;
  };
  const title = `${product ? titleOf(product) : "Stocks"} by region`;
  return (
    <Panel title={title} file={week && `${title}, week to ${day(week)}`} unit="MMbbl" classes={["REPORTED", "DERIVED", ...(scenario ? ["SCENARIO" as const] : [])]} source={scenario ? `EIA, and BARREL's scenario "${scenario.name}"` : "EIA"} date={week && `Week to ${day(week)}`} stale={isStale}
      note={week && `EIA, week to ${day(week)}${hasUse && isCrude ? ", runs in kb/d" : ""}${hasMonths && monthly ? `. In grey: ${month(monthly)}${hasUse && !isCrude ? ", demand in kb/d" : ""}` : ""}`} hideFooter={!rows.length || rows.length >= room || !note} footer={note}>
      <div ref={box} className={s.fill}>
        {lost && rows.length > 0 && <p className={s.lost} role="alert">{lost.what} could not be loaded. {lost.message} <TextButton onClick={lost.retry}>Try again</TextButton></p>}
        <Dated query={query} rows={9} title="There are no figures by region for this date" empty={() => !rows.length && none()}>
          {() => width > 0 && <>
            <File name={`${name} by region`} columns={figures} rows={rows} />
            <DataTable label={`${name} by region`} exportable={false} columns={fitting} rows={rows} rowKey={(r) => r.id} selected={region} pointed={pointed} onHover={(r) => hover(r && isPlace(r.id) ? r.id : null)} weight={(r) => (r.id === "US" ? "total" : undefined)}
              onSelect={(r) => { if (isPlace(r.id)) selectRegion(r.id); else if (r.id === "CUSHING") selectRegion("P2"); }} />
          </>}
        </Dated>
      </div>
    </Panel>
  );
}

/** "days, demand and outside supply" */
const join = (words: string[]) => (words.length > 1 ? `${words.slice(0, -1).join(", ")} and ${words.at(-1)}` : (words[0] ?? ""));
