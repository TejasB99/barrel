import { lazy, memo, Suspense, useCallback, useMemo, useState, type CSSProperties, type KeyboardEvent } from "react";
import type { MapStage as Stage } from "@/map/MapStage";
import { ClassTag, cx, num, Skeleton, type Token } from "@/ui";
import { paint } from "@/ui/colour";
import { areaOfPiece, type KeyRow, type Picture, type Shade } from "./areas";
import { psi } from "./limits";
import s from "./specs.module.css";

/** The map draws with the graphics chip and its code is large, so it loads beside the tables. */
const MapStage = lazy(async () => ({ default: (await import("@/map/MapStage")).MapStage }));

/** The map opens on the states that the federal rule reaches. These are their outermost points. */
const LOWER_48 = [{ lon: -124.7, lat: 48.4 }, { lon: -124.4, lat: 40.4 }, { lon: -95.2, lat: 49.4 }, { lon: -67, lat: 44.8 }, { lon: -80.1, lat: 25.1 }, { lon: -97.3, lat: 25.9 }, { lon: -117.1, lat: 32.5 }];
/** The two states outside it lie in boxes at the lower left. Once the reader chooses one, the frame grows to hold it. */
const FRAMES: Record<string, typeof LOWER_48> = {
  AK: [...LOWER_48, { lon: 172.5, lat: 52.9 }, { lon: -177, lat: 51.3 }, { lon: -156.5, lat: 71.4 }, { lon: -130, lat: 54.8 }],
  HI: [...LOWER_48, { lon: -160.5, lat: 22.3 }, { lon: -154.7, lat: 18.8 }],
};

/** A colour from the key, or the hatch for what is not known. */
export const Swatch = ({ tone, className }: { tone: Token | null; className?: string }) => <i className={cx(s.swatch, !tone && s.hatch, className)} style={tone ? ({ "--tone": `var(${tone})` } as CSSProperties) : undefined} />;

interface LimitMapProps {
  picture: Picture | undefined;
  shade: Shade;
  /** The day of the picture is not the one that the reader asked for yet. */
  stale: boolean;
  chosen: string | undefined;
  /** The area under the pointer in the calendar. */
  pointed: string | null;
  /** Areas that a grade or a date in the calendar is about. They keep their colour while the others step back. */
  light: ReadonlySet<string> | null;
  onPick: (area: string) => void;
  /** The area under the pointer on the map, for the calendar. */
  onPoint: (area: string | null) => void;
}

/** Where which limit holds, and the key with the demand behind each limit. Most days of a drag change no limit, and then it draws nothing. */
export const LimitMap = memo(function LimitMap({ picture, shade, stale, chosen, pointed, light, onPick, onPoint }: LimitMapProps) {
  const [held, setHeld] = useState<string | null>(null), [over, setOver] = useState<string | null>(null), row = over ?? held, isListed = picture?.key.some((k) => k.id === row);
  const areas = useMemo(() => {
    if (!picture) return null;
    const lit = light ? new Set(picture.drawn.filter((d) => light.has(areaOfPiece(d.id))).map((d) => d.id)) : row && isListed ? new Set(picture.drawn.filter((d) => d.group === row).map((d) => d.id)) : null;
    return { areas: picture.drawn.map(({ tone, group: _, ...d }) => ({ ...d, color: tone && paint(tone) })), chosen, lit };
  }, [picture, chosen, row, isListed, light]);
  const highlight = useMemo(() => (pointed ? { kind: "area" as const, id: pointed } : null), [pointed]);
  const point = useCallback<NonNullable<Parameters<typeof Stage>[0]["onPoint"]>>((hit) => onPoint(hit?.kind === "area" ? areaOfPiece(hit.id) : null), [onPoint]);
  const select: Parameters<typeof Stage>[0]["onSelect"] = (hit) => { if (hit.kind === "area") onPick(areaOfPiece(hit.id)); return true; };

  return (
    <div className={cx(s.lead, stale && s.waits)}>
      <Suspense fallback={<div className={s.soon}><Skeleton rows={6} /></div>}><MapStage preset="specs" height="100%" areas={areas} places={FRAMES[chosen ?? ""] ?? LOWER_48} highlight={highlight} onSelect={select} onPoint={point} /></Suspense>
      {picture ? <Key rows={picture.key} shade={shade} held={held} onHold={setHeld} onPoint={setOver} /> : <div className={s.key}><Skeleton rows={8} /></div>}
    </div>
  );
});

/** The arrow keys walk through the key, so that it is one stop for the Tab key and not thirteen. */
function walk(e: KeyboardEvent<HTMLElement>) {
  const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], rows = [...e.currentTarget.querySelectorAll("button")], at = rows.indexOf(document.activeElement as HTMLButtonElement);
  if (!step || at < 0) return;
  e.preventDefault();
  rows[(at + step + rows.length) % rows.length]!.focus();
}

/** Every limit of the year, the tightest first. Its rows are buttons: they light their areas on the map. */
function Key({ rows, shade, held, onHold, onPoint }: { rows: KeyRow[]; shade: Shade; held: string | null; onHold: (id: string | null) => void; onPoint: (id: string | null) => void }) {
  const most = Math.max(1, ...rows.map((r) => r.share ?? 0)), entry = rows.some((r) => r.id === held) ? held : rows[0]?.id;
  return (
    <div className={s.key} role="group" aria-label="Key of the map" onPointerLeave={() => onPoint(null)} onKeyDown={walk}>
      <div className={s.keyHead}>
        {shade === "limit" ? <><span data-tip="Limit for gasoline without ethanol">E0</span><span data-tip="Limit for gasoline with 9 to 10% ethanol, which is nearly all that is sold">E10</span></> : <span className={s.named}>{shade === "blend" ? "This blend" : "Limit"}</span>}
        <span>US demand <ClassTag of="ESTIMATED" /></span>
      </div>
      {rows.map((r) => (
        <button key={r.id} type="button" tabIndex={r.id === entry ? 0 : -1} className={s.keyRow} aria-pressed={held === r.id} data-none={r.areas === 0} data-tip={r.areas ? `${r.name}. ${r.areas === 1 ? "1 area" : `${r.areas} areas`}.` : `${r.name}. No area on this day.`}
          onPointerEnter={() => onPoint(r.id)} onFocus={(e) => { if (e.target.matches(":focus-visible")) onPoint(r.id); }} onBlur={() => onPoint(null)} onClick={() => onHold(held === r.id ? null : r.id)}>
          <Swatch tone={r.tone} />
          {r.figures ? <><span>{psi(r.figures[1])}</span><b>{psi(r.figures[0])}</b></> : <span className={s.named}>{SHORT[r.id] ?? r.name}</span>}
          <span className={s.amount}>{r.areas === 0 ? "none" : r.share === null ? "n/r" : r.share > 0 && r.share < 0.95 ? "<1%" : `${num(r.share, "%", 0)}%`}<i style={{ width: `${((r.share ?? 0) / most) * 100}%` }} /></span>
        </button>
      ))}
    </div>
  );
}
/** Names that fit in the key. The tooltip has the whole one. */
const SHORT: Record<string, string> = { none: "No summer limit", exempt: "Alaska, Hawaii", unclear: "Not known", mixed: "Mixed" };
