import { memo, useMemo, type CSSProperties, type Ref } from "react";
import { addDays } from "@/app/periods";
import { cx, DataTable, num, shortDay, shortMonth, type Column, type Token } from "@/ui";
import { inkOn } from "@/ui/colour";
import type { Bar, LimitClass, YearRow } from "./data";
import { limitColour, pressureColour, psi, shortLimit, type Level } from "./limits";
import { countText, daysText, hasOwnLine, isOpenQuestion, textOf, whoHas, type Node } from "./rows";
import { blockOf, placeOf } from "./when";
import s from "./specs.module.css";

/** Widths of the columns in front of the year. The ruler above starts where they end. */
const NAME = 196, LONG_NAME = { areas: 250, grades: 300 }, SHARE = 62, DATE = 74;
/** From this width on there is room for the first and last days as figures. Below the other one, as on a phone, the names give room to the year. */
const WIDE = 980, SLIM = 480;
export const isWide = (width: number) => width >= WIDE;
const nameWidth = (width: number, view: string) => (isWide(width) ? LONG_NAME[view === "grades" ? "grades" : "areas"] : width > 0 && width < SLIM ? Math.round(width * 0.34) : NAME);
export const frontOf = (width: number, view: string) => nameWidth(width, view) + SHARE + (isWide(width) && view === "areas" ? 4 * DATE : 0);

interface YearTableProps {
  view: "areas" | "grades";
  label: string;
  year: number;
  level: Level;
  nodes: Node[];
  childrenOf: (node: Node) => Node[] | undefined;
  classes: ReadonlyMap<string, LimitClass>;
  open: ReadonlySet<string>;
  onOpenChange: (open: Set<string>) => void;
  selected: string | null;
  /** The row that the reader points at on the map. */
  pointed: string | null;
  onSelect: (node: Node) => void;
  onPoint: (node: Node | null) => void;
  /** Width of the whole table and of the axis, in pixels, and a way to measure the axis. */
  width: number;
  axis: number;
  measure: Ref<HTMLSpanElement>;
}

/** The calendar: a line for each region, area or grade, on the axis of the ruler above. The day on screen is not its concern, so a drag along the ruler draws none of it again. */
export const YearTable = memo(function YearTable({ view, label, year, level, nodes, childrenOf, classes, open, onOpenChange, selected, pointed, onSelect, onPoint, width, axis, measure }: YearTableProps) {
  const wide = isWide(width), room = nameWidth(width, view);
  const every = useMemo((): Column<Node>[] => {
    const date = (id: string, header: string, about: string, value: (n: YearRow) => string | null | undefined): Column<Node> => ({
      id, header, about, data_class: "REPORTED", width: DATE, align: "right", value: (n) => (n.kind === "area" ? value(n.row) : undefined),
      text: (n) => { if (n.kind !== "area") return ""; const d = value(n.row); return d ? shortDay(d) : n.row.summer ? "n/a" : ""; },
      tip: (n) => (n.kind === "area" && n.row.summer && !value(n.row) ? "The rule dates filling stations only. Terminals have to change before them, on a day that it does not give." : undefined),
    });
    return [
      { id: "name", header: view === "areas" ? "Area" : "Region and grade", about: view === "areas" ? "The largest markets come first." : undefined, width: room, value: (n) => n.name },
      view === "areas" ? SHARE_OF_US : BASE,
      ...(view === "areas" ? [
        date("refinery", "Refiners", "First day of the strictest season for refiners and importers", (r) => r.summer?.refinery_start), date("terminal", "Terminals", "First day of the strictest season at terminals", (r) => r.summer?.terminal_start),
        date("retail", "Stations", "First day of the strictest season at filling stations", (r) => r.summer?.retail_start), date("end", "Last day", "Last day of the strictest season", (r) => r.summer?.end),
      ] : []),
      { id: "year", header: view === "areas" ? `Rules in ${year}` : `Grades in ${year}`, data_class: view === "areas" ? "REPORTED" : "ESTIMATED", width: 160, grow: 1, align: "left", head: <Months year={year} isTight={axis < 340} measure={measure} />, value: textOf, cell: (n) => <YearCell node={n} year={year} level={level} classes={classes} axis={axis} /> },
    ];
  }, [view, year, level, classes, axis, measure, room]);
  // A narrow table leaves the first and last days to the bars. The file has them at any width.
  const columns = useMemo(() => (wide ? every : every.filter((c) => !DATES.has(c.id))), [every, wide]);
  return (
    <DataTable label={label} columns={columns} fileColumns={every} rows={nodes} rowKey={idOf} childrenOf={childrenOf} open={open} onOpenChange={onOpenChange} selected={selected} pointed={pointed} onSelect={onSelect} follow onHover={onPoint}
      weight={weightOf} rowTip={aboutRow} />
  );
});
/** Always the same function: with a new one the table would take every row for a new one. */
const idOf = (n: Node) => n.id;
const weightOf = (n: Node) => (n.kind === "region" ? undefined : "quiet");
const aboutRow = (n: Node) => (n.kind === "grade" && n.grade ? `${n.name}. ${n.grade.serves}` : undefined);

/** The one figure in front of the year: how large an area is, or how low the base of a grade has to be. */
const SHARE_OF_US: Column<Node> = {
  id: "share", header: "Share", unit: "%", about: "Share of US gasoline demand. EIA's figure for each state, split by county population: our estimate.", data_class: "ESTIMATED", width: SHARE,
  value: (n) => (n.kind === "grade" ? undefined : n.share), text: (n) => (n.kind === "grade" ? "" : n.share !== null && n.share < 0.05 ? "<0.1" : num(n.share, "%")),
};
const BASE: Column<Node> = {
  id: "base", header: "Base", unit: "psi", about: "Highest vapor pressure of the grade before ethanol", data_class: "REPORTED", width: SHARE, value: (n) => (n.kind === "grade" ? n.grade?.neat : undefined), text: (n) => (n.kind === "grade" && n.grade && n.grade.neat !== null ? psi(n.grade.neat) : ""),
  tip: (n) => (n.kind !== "grade" || !n.grade ? undefined : n.grade.neat === null ? "BARREL has no single pressure for it, because winter classes differ by state and month." : `Basis: ${n.grade.basis}`),
};
const DATES = new Set(["refinery", "terminal", "retail", "end"]);
const MONTHS = Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, "0"));
/** Hairlines between the months, as one background for every row. */
export function monthLines(year: number): string {
  const stops = MONTHS.slice(1).flatMap((m) => { const at = `${(placeOf(`${year}-${m}-01`, year) * 100).toFixed(3)}%`; return [`transparent ${at}`, `var(--line-1) ${at} calc(${at} + 1px)`, `transparent calc(${at} + 1px)`]; });
  return `linear-gradient(90deg, ${stops.join(", ")})`;
}
/** Beside an open side panel the names would touch each other. Then the first letters do. */
const Months = ({ year, isTight, measure }: { year: number; isTight: boolean; measure: Ref<HTMLSpanElement> }) => (
  <span ref={measure} className={s.months}>{MONTHS.map((m) => { const name = shortMonth(`2000-${m}-15`); return <i key={m} style={{ left: `${placeOf(`${year}-${m}-01`, year) * 100}%` }}>{isTight ? name[0] : name}</i>; })}</span>
);

const YearCell = memo(function YearCell({ node, year, level, classes, axis }: { node: Node; year: number; level: Level; classes: ReadonlyMap<string, LimitClass>; axis: number }) {
  return (
    <span className={s.lanes} role="img" aria-label={textOf(node)}>
      {node.kind === "region" ? node.periods.map((p) => {
        const at = blockOf(p, year), room = (parseFloat(at.width) / 100) * axis;
        return <span key={p.start} className={s.count} style={at} data-tip={`${daysText(p)}: ${node.name} needs ${countText(p.count, p.atLeast)}.${p.atLeast ? " The limit of some areas is not known, so it can be more." : ""}`}><i style={{ height: 1.7 * p.count }} />{room > 14 && <b>{p.count}{p.atLeast && "+"}</b>}</span>;
      }) : node.kind === "area" ? <AreaBars row={node.row} year={year} level={level} classes={classes} axis={axis} />
        : node.parts.map((p) => {
          const tone: Token | null = isOpenQuestion(node) ? null : node.grade && node.grade.finished !== null ? pressureColour(node.grade.finished) : "--line-1";
          return <Block key={p.start} style={blockOf(p, year)} tone={tone} top={5} height={13} axis={axis} text={p.share === null ? "" : `${num(p.share, "%", p.share < 1 ? 1 : 0)}%`} tip={`${daysText(p)}: ${node.name}${p.share === null ? "" : `, for ${num(p.share, "%")}% of the region's demand`}.`} />;
        })}
    </span>
  );
});

/** Where each lane lies in a row. The chosen level is the thick bar with the figure. The others are thin lines above and below it. */
function lanesOf(row: YearRow, level: Level): Record<Level, { top: number; height: number } | null> {
  const own = hasOwnLine(row), main: Level = level === "refinery" && !own ? "terminal" : level, height = (l: Level) => (l === main ? 11 : 3);
  let top = own || main !== "terminal" ? 2 : 6;
  const next = (l: Level) => { const at = { top, height: height(l) }; top += at.height + 1; return at; };
  return { refinery: own ? next("refinery") : null, terminal: next("terminal"), retail: next("retail") };
}

function AreaBars({ row, year, level, classes, axis }: { row: YearRow; year: number; level: Level; classes: ReadonlyMap<string, LimitClass>; axis: number }) {
  const lanes = lanesOf(row, level);
  return row.bars.map((b, i) => {
    const lane = lanes[b.level], c = classes.get(b.class_id), before = row.bars[i - 1];
    if (!lane || !c) return null;
    // Another rule can take over with the same limit. The figure stands once, where the limit begins.
    const goesOn = before?.level === b.level && before.class_id === b.class_id && addDays(before.end, 1) === b.start;
    return <Block key={`${b.level} ${b.start}`} style={blockOf(b, year)} tone={limitColour(c)} {...lane} axis={axis} text={lane.height > 5 && !goesOn ? (c.id === "unknown" ? "?" : shortLimit(c)) : ""} tip={tipOf(b, row)} />;
  });
}
const STOOD: Partial<Record<Bar["action"], string>> = { lifted: " It is set aside, and this is what holds instead.", kept: " EPA waived it, and the state kept it.", unknown: "" };
const tipOf = (b: Bar, row: YearRow) => `${whoHas(b, row)}, ${daysText(b)}\n${b.text}\n${b.rule}.${STOOD[b.action] ?? ""}`;

function Block({ style, tone, top, height, axis, text, tip }: { style: { left: string; width: string }; tone: Token | null; top: number; height: number; axis: number; text: string; tip: string }) {
  const room = (parseFloat(style.width) / 100) * axis;
  return (
    <span className={cx(s.block, !tone && s.hatch)} style={{ ...style, top, height, ...(tone && { "--tone": `var(${tone})`, "--ink": `var(${inkOn(tone)})` }) } as CSSProperties} data-tip={tip}>
      {text && room > text.length * 5.6 + (tone ? 8 : 14) && <b>{text}</b>}
    </span>
  );
}

/** What the marks of the calendar mean. */
export const RowKey = ({ view }: { view: "areas" | "grades" }) => (
  <span className={s.rowKey}>
    {view === "areas" ? <>
      <span><i className={s.sample} data-part="top" />Refiners, where they differ</span><span><i className={s.sample} />Terminals</span><span><i className={s.sample} data-part="bottom" />Stations</span>
    </> : <span>Percent: share of the region's demand</span>}
    <span><i className={s.stairs} />Grades that a region needs</span>
  </span>
);
