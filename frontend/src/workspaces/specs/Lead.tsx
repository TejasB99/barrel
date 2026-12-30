import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/api/client";
import { useShortcut } from "@/app/keys";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { cx, day as dayName, ErrorNote, IconButton, Panel, Segmented, Skeleton, SplitPane, Tabs, useSize, type Choice } from "@/ui";
import { blendPicture, changePicture, classesOn, limitPicture, type Picture, type Shade } from "./areas";
import { useChanges, useGrades, useTurns, useYear, type Area, type Delivery, type RuleMap } from "./data";
import { Dates, type Pointed } from "./Dates";
import { Notices } from "./Documents";
import { LimitMap } from "./LimitMap";
import type { Level } from "./limits";
import { areasOf, gradesOf, historyText, regionsOf, type Node } from "./rows";
import { Ruler } from "./Ruler";
import { inYear, middleOf, yearOf } from "./when";
import { frontOf, isWide, monthLines, RowKey, YearTable } from "./YearTable";
import s from "./specs.module.css";

type View = "areas" | "grades" | "dates";
const VIEWS: Choice<View>[] = [
  { value: "areas", label: "Areas", tip: "When each limit holds, for refiners, terminals and stations" }, { value: "grades", label: "Grades", tip: "Into how many grades each region splits, and the demand behind each one" },
  { value: "dates", label: "Dates", tip: "The days that the trade works to, waivers, and what can still change" },
];
const SHADES: Choice<Shade>[] = [
  { value: "limit", label: "Limits", tip: "The vapor pressure limit of every area" }, { value: "blend", label: "This blend", tip: "Where the blend at the lower right may go" }, { value: "change", label: "Year on year", tip: "Where the limit differs from the same day a year earlier" },
];

interface LeadProps {
  rules: UseQueryResult<RuleMap, ApiError>;
  /** The day that every panel is about. While the reader drags the slider, only this panel runs ahead of it. */
  day: string;
  now: string;
  range: { first: string; last: string };
  level: Level;
  area: Area | undefined;
  delivery: UseQueryResult<Delivery, ApiError>;
  /** What the address wants the map to show. */
  shown: string;
  onDay: (day: string) => void;
  onArea: (area: Area) => void;
  onShade: (shade: Shade) => void;
  nameOf: (region: string) => string;
}

/** Where which limit holds, and the year in which it does: one sentence, the map, the slider, and the calendar on the same months. */
export function Lead({ rules, day: settled, now, range, level, area, delivery, shown, onDay, onArea, onShade, nameOf }: LeadProps) {
  const region = useApp((a) => a.region), hoverRegion = useApp((a) => a.hoverRegion), home = region === "US" ? "US" : region.slice(0, 2);
  const [opened, setView] = useParam<View>("view", "areas"), view = VIEWS.find((v) => v.value === opened)?.value ?? "areas";
  const { dragged, setDragged, pick } = useDrag(onDay), asked = dragged ?? settled;

  // An answer holds a whole year. While another year is on its way, the old one stays with its own day.
  const map = rules.data, year = yearOf(map?.date ?? settled), day = map && year !== yearOf(asked) ? map.date : asked, isOther = !!map && (map.level !== level || year !== yearOf(settled));
  const calendar = useYear(yearOf(settled)), grades = useGrades(yearOf(settled), level), classes = useMemo(() => new Map([...(calendar.data?.classes ?? []), ...(map?.classes ?? [])].map((c) => [c.id, c])), [calendar.data, map]);
  const turn = useTurns(map, day, pick, range);
  useShortcut("[", "Back to the last change of a gasoline limit", () => turn(-1));
  useShortcut("]", "On to the next change of a gasoline limit", () => turn(1));

  // The map. The first year on file has no year before it to compare with.
  const hasBefore = yearOf(settled) > yearOf(range.first), shades = useMemo(() => SHADES.map((x) => (x.value === "change" && !hasBefore ? { ...x, disabled: true, tip: "The first year on file has no year before it." } : x)), [hasBefore]);
  const shade = shades.find((x) => x.value === shown && !x.disabled)?.value ?? "limit", changes = useChanges(settled, level, shade === "change"), other = shade === "blend" ? delivery : shade === "change" ? changes : null;
  const picture = usePicture({ map, day, isDragging: dragged !== null, shade, classes, delivery: delivery.data, changes: changes.data });
  const isBehind = other ? !picture.isFresh || dragged !== null || other.isPlaceholderData : isOther;
  const say = shade === "limit" ? map?.headline : shade === "blend" ? delivery.data?.elsewhere.text : changes.data?.headline;
  // The age of the rules stands in the footer. For a day after the last check it matters, because a waiver can still come.
  const notices = map?.notices.filter((n) => n.kind !== "age") ?? [], isOpenEnded = !!map && map.notices.length > notices.length;

  // The calendar. Its axis is as wide as the table leaves it. The list of dates has no axis, and there the slider takes the same place.
  const [measure, below] = useSize<HTMLDivElement>(), [measureAxis, inTable] = useSize<HTMLSpanElement>(), front = frontOf(below.width, view), axis = view !== "dates" && inTable.width ? inTable.width : Math.max(0, below.width - front - 24);
  // The year above the calendar is that of the map. The two answers can arrive one after the other, and until both are here the older one is dim.
  const isLate = calendar.isPlaceholderData || calendar.data?.year !== year || (view === "grades" && (grades.isPlaceholderData || grades.data?.year !== year));
  // The grades have an answer of their own. Without it their view has nothing to show, and the calendar of the areas lacks the numbers beside the regions.
  const failed = calendar.error ? calendar : view === "grades" && grades.error ? grades : null;
  // Beside the tabs: how far the country is split, or the next day that matters. A narrow panel has room for the first sentence.
  const split = grades.data?.headline, aside = view !== "grades" ? map?.next_change?.text : isWide(below.width) ? split : split?.split(/(?<=\.) /)[0];
  const nodes = useMemo(() => {
    const all = calendar.data ? regionsOf(calendar.data, grades.data, nameOf) : [], own = view === "areas" && home !== "US" ? all.filter((n) => n.id === home) : [];
    // Areas make long lists. The region on screen comes first, or its own would start below the edge.
    return own.length ? [all[0]!, ...own, ...all.slice(1).filter((n) => n.id !== home)] : all;
  }, [calendar.data, grades.data, nameOf, view, home]);
  const childrenOf = useCallback((n: Node): Node[] | undefined => {
    if (n.kind !== "region") return undefined;
    if (view === "areas") return n.id === "US" || !calendar.data ? undefined : areasOf(calendar.data, n.id);
    const own = grades.data?.regions.find((r) => r.id === n.id);
    return own && gradesOf(own, grades.data!.grades);
  }, [view, calendar.data, grades.data]);
  const [openAreas, setOpenAreas] = useOpen(area?.padd), [openGrades, setOpenGrades] = useOpen(home), open = view === "areas" ? openAreas : openGrades;

  // What the pointer is on lights up on both sides: a row, a grade or a date on the map, and an area of the map in the calendar.
  const [onRow, setOnRow] = useState<Node | null>(null), [onDate, setOnDate] = useState<Pointed | null>(null), [onMap, setOnMap] = useState<string | null>(null), [held, setHeld] = useState<string | null>(null);
  const grade = onRow?.kind === "grade" ? onRow.id : view === "grades" ? held : null, light = useMemo(() => lit(map, onDate, grade), [map, onDate, grade]), over = map?.areas.find((a) => a.id === onMap);
  useEffect(() => { useApp.getState().hover(onRow?.kind === "region" && onRow.id !== "US" ? onRow.id : null); }, [onRow]);
  useEffect(() => { setOnRow(null); setOnDate(null); }, [view]);

  const pickArea = useCallback((id: string) => { const own = map?.areas.find((a) => a.id === id); if (own) onArea(own); }, [map, onArea]);
  const select = useCallback((n: Node) => {
    if (n.kind === "area") pickArea(n.id);
    else if (n.kind === "region") useApp.getState().set({ region: n.id });
    else setHeld((old) => (old === n.id ? null : n.id));
  }, [pickArea]);

  const title = { limit: "Vapor pressure limits", blend: "Where this blend may go", change: `Limits against ${dayName(inYear(settled, yearOf(settled) - 1))}` }[shade], file = { areas: "limits by area", grades: "grades by region", dates: "dates" }[view];
  return (
    <Panel title={title} unit="psi" classes={shade === "limit" ? ["REPORTED", "ESTIMATED"] : ["REPORTED", "DERIVED", "ESTIMATED"]} file={`Gasoline ${file}, ${year}`} source="federal and state fuel rules, EPA waivers; demand from EIA" date={map && `Rules checked ${dayName(map.checked_on)}${isOpenEnded ? ". A new waiver can change them." : ""}`}
      tools={<Segmented small label="What the map shows" value={shade} onChange={onShade} options={shades} />}>
      <div className={s.say} aria-busy={dragged !== null || rules.isPlaceholderData || isBehind || undefined}>
        {other?.error ? <ErrorNote inline error={other.error} onRetry={() => void other.refetch()} /> : <p>{say ?? "Loading the rules"}</p>}
        {map && <Notices list={notices} sources={map.sources} />}
      </div>
      <div className={s.grow}>
        <SplitPane id="specs-year" direction="column" initial={0.54} min={[170, 190]}>
          <LimitMap picture={picture.last} shade={shade} stale={isBehind} chosen={area?.id} pointed={onRow?.kind === "area" ? onRow.id : null} light={light} onPick={pickArea} onPoint={setOnMap} />
          <div ref={measure} className={s.year} style={{ "--front": `${front + 8}px`, "--axis": `${axis}px`, "--months": monthLines(year) } as CSSProperties}>
            <div className={s.views}>
              <Tabs label="Calendar" value={view} onChange={setView} options={VIEWS} />
              <span className={s.years}>
                {/* A second press counts from the year that the first one asked for, whether its answer is here or not. */}
                <IconButton small icon="left" label="The same day a year earlier" disabled={yearOf(asked) <= yearOf(range.first)} onClick={() => pick(inYear(asked, yearOf(asked) - 1))} /><b aria-busy={year !== yearOf(asked) || undefined}>{year}</b>
                <IconButton small icon="right" label="The same day a year later" disabled={yearOf(asked) >= yearOf(range.last)} onClick={() => pick(inYear(asked, yearOf(asked) + 1))} />
              </span>
              <span className={s.next} data-tip-cut={aside} data-tip={view === "grades" && aside !== split ? split : undefined}>{aside}</span>
            </div>
            {map && <Ruler map={map} classes={classes} year={year} day={day} now={now} range={range} mark={onDate} width={axis} onDrag={setDragged} onPick={pick} onTurn={turn} />}
            {failed?.error ? <ErrorNote error={failed.error} onRetry={() => void failed.refetch()} /> : !calendar.data || !area || (view === "grades" && !grades.data) ? <Skeleton rows={6} /> : view === "dates"
              ? <Dates year={calendar.data} day={day} isLate={isLate} onGo={pick} onPoint={setOnDate} />
              : <div className={cx(s.table, isLate && s.late)}>
                <YearTable view={view} label={`${view === "areas" ? "Limits by area" : "Grades by region"} in ${calendar.data.year}`} year={calendar.data.year} level={level} nodes={nodes} childrenOf={childrenOf} classes={classes} open={open} onOpenChange={view === "areas" ? setOpenAreas : setOpenGrades}
                  selected={view === "areas" ? area.id : held ?? home} pointed={over ? (view === "areas" && open.has(over.padd) ? over.id : over.padd) : hoverRegion} onSelect={select} onPoint={setOnRow} width={below.width} axis={axis} measure={measureAxis} />
                <i className={s.dayLine} style={{ left: `calc(var(--front) + var(--axis) * ${middleOf(day, year).toFixed(5)})` }} />
              </div>}
            {view !== "dates" && <div className={s.under}>{view === "areas" && grades.error ? <ErrorNote inline error={grades.error} onRetry={() => void grades.refetch()} /> : <RowKey view={view} />}{view === "grades" && grades.data && <span>{historyText(grades.data.history, home, nameOf(home))}</span>}</div>}
          </div>
        </SplitPane>
      </div>
    </Panel>
  );
}

/** While the reader drags, the map and the calendar follow from what is on file. The server hears only of the day at the end. */
function useDrag(onDay: (day: string) => void) {
  const [dragged, setDragged] = useState<string | null>(null), timer = useRef(0);
  const pick = useCallback((day: string, soon = false) => {
    clearTimeout(timer.current);
    if (!soon) { onDay(day); return setDragged(null); }
    setDragged(day);
    timer.current = window.setTimeout(() => { onDay(day); setDragged(null); }, 280);
  }, [onDay]);
  useEffect(() => () => clearTimeout(timer.current), []);
  return { dragged, setDragged, pick };
}

interface PictureParts { map: RuleMap | undefined; day: string; isDragging: boolean; shade: Shade; classes: Parameters<typeof limitPicture>[2]; delivery: Delivery | undefined; changes: Parameters<typeof changePicture>[1] | undefined }

/** What the map draws. Until the answer for a new question is here, the last picture stays. */
function usePicture({ map, day, isDragging, shade, classes, delivery, changes }: PictureParts): { last: Picture | undefined; isFresh: boolean } {
  // Most days of a drag change no limit at all, and then the map has nothing to do.
  const stamp = map && isDragging ? classesOn(map, day).join() : day, held = useRef<Picture>(undefined);
  const fresh = useMemo(() => {
    const year = map && yearOf(map.date);
    if (!map) return undefined;
    if (shade === "limit") return limitPicture(map, day, classes);
    if (shade === "blend") return delivery && yearOf(delivery.date) === year ? blendPicture(map, delivery) : undefined;
    return changes && yearOf(changes.last) === year ? changePicture(map, changes) : undefined;
  }, [map, shade, stamp, classes, delivery, changes]);
  if (fresh) held.current = fresh;
  return { last: held.current, isFresh: !!fresh };
}

/** The areas that a date or a grade in the calendar is about. Null where it is about the whole country, or about no area on this day. */
function lit(map: RuleMap | undefined, date: Pointed | null, grade: string | null): ReadonlySet<string> | null {
  if (date?.areas.length) return new Set(date.areas);
  if (!grade || !map) return null;
  const [region, id] = grade.split("/"), some = map.areas.filter((a) => a.grade?.id === id && (region === "US" || a.padd === region));
  return some.length ? new Set(some.map((a) => a.id)) : null;
}

/** Which regions are open in the calendar. The region on screen opens by itself and closes when the reader leaves it. One that the reader opened stays, to compare the two. */
function useOpen(region: string | undefined): [ReadonlySet<string>, (open: Set<string>) => void] {
  const [open, setOpen] = useState<ReadonlySet<string>>(() => new Set(region ? [region] : [])), last = useRef(region);
  useEffect(() => {
    const left = last.current;
    last.current = region;
    if (region && region !== left) setOpen((old) => new Set([...old].filter((id) => id !== left)).add(region));
  }, [region]);
  return [open, setOpen];
}
