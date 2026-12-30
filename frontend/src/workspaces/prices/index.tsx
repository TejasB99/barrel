import { useEffect, useRef, useState } from "react";
import { useApi } from "@/api/hooks";
import { laterDate, useIsPublic, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp, type Mode } from "@/app/store";
import { Button, day, Empty, ErrorNote, MethodNotes, Panel, Segmented, Skeleton, Tabs, TextButton, Workspace } from "@/ui";
import { Arbitrage } from "./Arbitrage";
import { Averaged } from "./Averaged";
import { Board } from "./Board";
import { byBarrel, homeAverage, homeRoute, homeRow, OPEN_ROUTE, useBoards, usePriceDay, useRowNames, type UnitChoice } from "./data";
import { formatDeal, parseDeal, reusable, type UnitKey } from "./deal";
import { FairValue } from "./FairValue";
import { ImportDialog } from "./ImportDialog";
import { useSheet } from "./useSheet";
import { useWorked, type Question } from "./useWorked";
import s from "./prices.module.css";

type Tab = "board" | "arbitrage" | "fair";
const TABS: { value: Tab; label: string }[] = [{ value: "board", label: "Board" }, { value: "arbitrage", label: "Arbitrage" }, { value: "fair", label: "Fair value" }];
const EACH: { value: UnitKey; label: string }[] = [{ value: "bbl", label: "$/bbl" }, { value: "gal", label: "$/gal" }, { value: "cents", label: "c/gal" }];
const TITLE = "Prices and arbitrage";
/** The mode in the top bar changes balances. Prices stay as published, so the screen says so and shows nothing old under a new label. */
const BESIDE: Record<Mode, string> = { historical: "", forecast: "BARREL does not forecast prices.", scenario: "A scenario does not change prices." };

/** What prices are, what moving a barrel is worth, and what the ULSD spread usually is in conditions like these. */
export default function Prices() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), at = usePriceDay(), asOf = useApp((a) => a.asOf), mode = useApp((a) => a.mode), set = useApp((a) => a.set), vocab = useVocab();
  // The public edition has no spot prices. Its board holds averages, a side of the worksheet starts empty, and nothing is left for a fair value.
  const isPublic = useIsPublic(), [tab, setTab] = useParam<Tab>("tab", "board"), [choice, setChoice] = useParam<UnitChoice>("unit", ""), [row, setRow] = useParam("row", ""), route = isPublic ? OPEN_ROUTE : homeRoute(vocab, product, region);
  const [from, setFrom] = useParam("from", route.from), [to, setTo] = useParam("to", route.to), [importing, setImporting] = useState(false), sheet = useSheet();
  // The worksheet always shows every unit. The results beside it need one: dollars a barrel for crude, cents a gallon for products.
  const boards = useBoards(choice), { data, error, isPlaceholderData: waiting } = boards.board, names = useRowNames(data, undefined), missing = data?.missing, home = missing ? homeAverage(vocab, product) : homeRow(vocab, product, region, waiting ? undefined : data), crude = [from, to].some((id) => byBarrel(id, names.get(id))), unit: UnitKey = choice || (crude ? "bbl" : "cents");
  const question: Question = { board: data, waiting: at !== null && (waiting || !data), sheet, unit, from, to };
  useFreshSubject(product, region, `${at}/${asOf}`);

  /** A series that is gone cannot stay selected. */
  const forget = (id: string) => { if (row === id) setRow(null); if (from === id) setFrom(null); if (to === id) setTo(null); };

  if (error?.status === 404) {
    const later = laterDate(at, asOf, "W");
    return <Workspace title={TITLE}><Empty title="There are no prices for this date" action={later && <Button small onClick={() => set(later.patch)}>{at ? "Show the latest prices" : later.label}</Button>}>EIA's daily spot prices start in January 1986 with WTI. Products follow from June 1986, and ULSD from June 2006.</Empty></Workspace>;
  }
  const now = data && !missing && <>Prices of {day(data.at)}{at && <>. <TextButton onClick={() => set({ at: null })}>Show the latest</TextButton></>}</>;
  const note = [BESIDE[mode], tab === "fair" ? "Fair value covers one spread: ULSD in New York Harbor against the Gulf Coast." : tab === "board" && !row ? home.note : ""].filter(Boolean).join(" ");
  return (
    <Workspace title={TITLE} subtitle={<>{now}{now && note && ". "}{note}</>}
      tools={<>
        {tab === "board" ? <MethodNotes parts={[{ title: "Method", lines: data?.method }, { title: "Limits", lines: data?.limitations }]} /> : tab === "fair" ? <FairNotes /> : <SheetNotes {...question} />}
        {tab !== "fair" && <Button quiet onClick={() => setImporting(true)}>Import prices</Button>}
        {tab === "board" && <Segmented label="Unit" value={choice} onChange={setChoice} options={[{ value: "", label: "As quoted", tip: missing ? "Wholesale averages in $/bbl, pump prices in $/gal" : "Crude and cracks in $/bbl, products in $/gal, other spreads in c/gal" }, ...EACH]} />}
        {tab === "arbitrage" && <Segmented label="Unit of the results" value={unit} onChange={setChoice} options={EACH} />}
      </>}>
      <div className={s.page}>
        <Tabs label="View" value={tab} onChange={setTab} options={isPublic && tab !== "fair" ? TABS.filter((t) => t.value !== "fair") : TABS} />
        <div className={s.view}>
          {tab === "arbitrage" ? <Arbitrage {...question} list={boards.board} setFrom={setFrom} setTo={setTo} />
            : tab === "fair" ? <FairValue /> : missing ? <Averaged boards={boards} missing={missing} choice={choice} picked={row || home.id} home={home.id} onPick={setRow} onType={() => setTab("arbitrage")} onImport={() => setImporting(true)} />
            : isPublic ? <Panel title="US wholesale averages">{error ? <ErrorNote error={error} onRetry={() => void boards.board.refetch()} /> : <Skeleton rows={11} />}</Panel> : <Board boards={boards} choice={choice} picked={row || home.id} home={home.id} onPick={setRow} />}
        </div>
      </div>
      {importing && <ImportDialog onClose={() => setImporting(false)} onSaved={(id) => { setImporting(false); if (id && tab === "board") setRow(id); }} onRemoved={forget} />}
    </Workspace>
  );
}

function SheetNotes(question: Question) {
  const { answer, partly } = useWorked(question);
  return <MethodNotes parts={[{ title: "How the margin is worked out, and what it leaves out", lines: (answer ?? partly)?.limitations }]} />;
}

function FairNotes() {
  const at = usePriceDay(), { data } = useApi("/api/prices/fair-value", { at });
  return <MethodNotes parts={[{ title: "The question", lines: data && [data.question] }, { title: "Method", lines: data?.method }, { title: "Limits", lines: data?.limitations }]} />;
}

/**
 * A new product or region opens its own price and its own route, so what was picked for the old one goes. A price that
 * was typed belongs to one route and one day, so it goes with either. A pipeline goes with the route. Costs stay.
 */
function useFreshSubject(product: string, region: string, when: string) {
  const before = useRef([`${product}/${region}`, when]);
  useEffect(() => {
    const [what, day] = before.current, now = `${product}/${region}`, moved = what !== now;
    before.current = [now, when];
    if (!moved && day === when) return;
    const { params, set } = useApp.getState(), { row, from, to, deal, ...rest } = params, old = parseDeal(deal ?? ""), costs = formatDeal({ ...reusable(old), pipe: moved ? undefined : old.pipe });
    set({ params: { ...rest, ...(costs && { deal: costs }), ...(!moved && { ...(row && { row }), ...(from && { from }), ...(to && { to }) }) } });
  }, [product, region, when]);
}
