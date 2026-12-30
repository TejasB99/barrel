import { useMemo } from "react";
import { hasScreen, useFollow } from "@/app/links";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { useWatchlist, watchColumn } from "@/app/watch";
import { Button, DataTable, day, Empty, inSentence, NOT_AVAILABLE, Panel, Segmented, shortDay, useSize, type Column } from "@/ui";
import { productColour } from "@/ui/colour";
import { Dated, File } from "./bits";
import { useBrief } from "./data";
import { backgroundOf, familyOf, linesOf, rarity, shortly, themeName, toneOf, usualOf, watchId, wayOf, type Item } from "./facts";
import s from "./overview.module.css";

type Which = "top" | "product" | "all";
/** A narrow list says only what happened and how rare that is. A wide one adds what the change means for the level. In between, the panel's note has room for more or fewer words. */
const NARROW = 600, WITH_WORDS = 650, WIDE = 900, /** What the switch to the watchlist takes from the note. */ SWITCH = 120;
/** Room for the longest usual sentence behind the name of its theme, so that in a wide list the figures stay near the words. */
const SENTENCE = 462;

/** The figures behind the sentences, for the file. */
const FIGURES: Pick<Column<Item>, "header" | "value">[] = [
  { header: "Theme", value: themeName }, { header: "Product", value: (i) => i.product_name }, { header: "Region", value: (i) => i.region_name }, { header: "Change", value: (i) => i.sentence }, { header: "Date", value: (i) => i.date },
  { header: "Unit", value: (i) => i.value.unit }, { header: "Latest", value: (i) => i.value.value }, { header: "Change in the unit", value: (i) => i.change?.value }, { header: "Usual", value: (i) => usualOf(i)?.value },
  { header: "Percent of earlier weeks as unusual as this", value: (i) => Math.round(i.unusual.percent * 10) / 10 }, { header: "Earlier weeks compared", value: (i) => i.unusual.compared },
];

/** What the latest report changed: the most unusual lines first, the lines of the product on screen, or all of them. */
export function Changes({ switcher }: { switcher?: React.ReactNode }) {
  const query = useBrief(), { data } = query, [which, setWhich] = useParam<Which>("lines", "top"), follow = useFollow(), [list] = useWatchlist(), { hover } = useApp.getState(), vocab = useVocab(), [box, { width }] = useSize<HTMLDivElement>();
  const product = useApp((a) => a.product), family = familyOf(product, (id) => vocab.product(id)?.parent), name = vocab.product(family)?.short ?? "";
  const kinds = useMemo(() => {
    const isOwn = (i: Item) => familyOf(i.product, (id) => vocab.product(id)?.parent) === family, all = (counts: (i: Item) => boolean) => (data ? linesOf(data, counts) : []);
    return { top: all((i) => i.first_view), product: all(isOwn), all: all(() => true) };
  }, [data, vocab, family]);
  const rows = kinds[which] ?? kinds.top, isNarrow = width < NARROW, isWide = width >= WIDE;
  const columns = useMemo((): Column<Item>[] => [
    {
      id: "what", header: "Change", width: isWide ? SENTENCE : 230, grow: isWide ? 0 : 1, value: (i) => i.sentence, canOpen: (i) => hasScreen(i.link.workspace), onOpen: (i) => follow(i.link),
      cell: (i) => <span className={s.said}><i style={{ background: `var(${productColour(i.product)})` }} data-tip={i.product_name} /><span>{shortly(i.sentence)}</span></span>,
    },
    ...(isWide ? [{ id: "background", header: "Background", about: "Since when a change was this large, and where the level stands now", width: 200, grow: 1, align: "left" as const, quiet: true, value: backgroundOf }] : []),
    ...(isNarrow ? [] : [{
      id: "usual", header: "Usual", head: <span className={s.overFigures}>Usual</span>, about: "What the same weeks of the last five years brought: the middle change or, where the line is about a level, the middle level", unit: (i: Item) => usualOf(i)?.unit ?? "", width: 92, value: (i: Item) => usualOf(i)?.value,
      cell: (i: Item) => { const u = usualOf(i); return <span className={s.usual}>{u ? <>{u.text}<small>{u.unit}</small></> : NOT_AVAILABLE}</span>; },
    }]),
    { id: "rare", header: "How rare", about: "How often the same weeks of the last ten years brought a move this large", width: 62, value: (i) => rarity(i.unusual), tip: (i) => [i.unusual.odds, ...i.notes.map((n) => `Check: ${n}`)].join(". ").replace("..", "."), rank: (i) => i.unusual.percent, tone: (i) => toneOf(i.unusual, wayOf(i)), flag: (i) => i.kind === "change" && i.notes.length > 0 },
    watchColumn(list, (i) => watchId(i, list.can)),
  ], [follow, list, isNarrow, isWide]);
  // Without a line, either nothing moved far enough or EIA's weekly report does not have the product at all.
  const isFollowed = [...list.options.values()].some((o) => familyOf(o.product, (id) => vocab.product(id)?.parent) === family), breadth = data?.breadth, count = (of: Which) => kinds[of].length, own = name.length > 14 ? "This product" : name;
  const said = data && [`Week to ${shortDay(data.week)}`, breadth && !isNarrow && `, ${breadth.kind}`, breadth && width >= WITH_WORDS + (switcher ? SWITCH : 0) && `: ${breadth.unusual} of ${breadth.measures} unusual, usually ${Math.round(breadth.typical)}`].filter(Boolean).join("");
  return (
    <Panel title="What changed" file={data && `What changed, week to ${day(data.week)}`} classes={["REPORTED", "DERIVED"]} note={data && <span data-tip={data.headline}>{said}</span>} source="BARREL, calculated from EIA reports" date={data && `Week to ${day(data.week)}`} hideFooter stale={query.isPlaceholderData}
      tools={<>
        {!!data?.items.length && <Segmented small label="Which changes" value={which} onChange={setWhich} options={[{ value: "top", label: `Top ${count("top")}`, tip: "The most unusual changes of all products" }, { value: "product", label: `${own} ${count("product")}`, tip: `Every change in ${inSentence(name)}` }, { value: "all", label: `All ${count("all")}`, tip: "Every change that the brief follows, also the ordinary ones" }]} />}
        {switcher}
      </>}>
      <div ref={box} className={s.fill}>
        <Dated query={query} rows={9} title="There is nothing to compare with yet" empty={(d) => (!d.items.length ? <Empty title="Nothing to compare yet">{d.headline}</Empty> : !rows.length && <Empty title={`No change in ${inSentence(name)}`} action={<Button small onClick={() => setWhich("top")}>Show the top {count("top")}</Button>}>{isFollowed ? "Its weekly figures moved about as much as they usually do at this time of year." : "EIA's weekly report has no figure of it."}</Empty>)}>
          {() => width > 0 && <><File name="What changed" columns={FIGURES} rows={rows} /><DataTable label="What changed" exportable={false} columns={columns} rows={rows} rowKey={(i) => i.id} sectionOf={isNarrow ? undefined : themeName} rowTip={(i) => [i.sentence, ...i.context].join(" ")} onHover={(i) => hover(i && vocab.region(i.region) ? i.region : null)} /></>}
        </Dated>
      </div>
    </Panel>
  );
}
