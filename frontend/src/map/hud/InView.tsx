import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { cx } from "@/ui/cx";
import type { MapCamera } from "../engine/camera";
import type { MapEngine } from "../engine/engine";
import type { Hit, HitKind, Listed } from "../engine/types";
import { FINEST, REGIONS, isRegion } from "../flat/regions";
import type { ShownMeasure } from "../measures";
import s from "./hud.module.css";

const KINDS: [HitKind, string][] = [
  ["region", "Reporting regions"], ["storage", "Regional stocks"], ["alert", "Unusual figures"], ["event", "Disruptions and events"], ["weather", "Weather alerts"], ["hub", "Market hubs"], ["refinery", "Refineries"], ["flow", "Movements"], ["pipeline", "Pipelines"], ["waterway", "Waterways"], ["port", "Ports and docks"],
  ["terminal", "Terminals"], ["rail", "Rail terminals"], ["platform", "Offshore platforms"], ["basin", "Oil fields"], ["plant", "Ethanol and biofuel plants"], ["storm", "Storms"],
];
/** More than this and nobody reads on. Zooming in shows the rest. */
const MOST = 30;

/**
 * When to read the list again after a change, in ms. Layers fade in for half a second after a change of mode, and a layer
 * that comes into view for the first time has to load its file.
 */
const MOMENTS = [120, 800, 2500, 6000];

/** Under the heading "Regional stocks", the place and the level say enough. The rest is in the facts beside the map. */
const short = (l: Listed): Listed => (l.hit.kind === "storage" ? { ...l, name: isRegion(l.hit.id) ? REGIONS[l.hit.id].name : l.name.replace(/^Stocks, /, ""), size: l.size.split(", ")[0]! } : l);

const isSame = (a: readonly Listed[], b: readonly Listed[]) => a.length === b.length && a.every((l, i) => l.hit.id === b[i]!.hit.id && l.hit.layer === b[i]!.hit.layer && l.size === b[i]!.size && l.hit.x === b[i]!.hit.x);

/** These stand at one place. Lines and areas reach into the picture from outside, so their middle says nothing about them. */
const AT_ONE_PLACE = new Set<HitKind>(["refinery", "storage", "terminal", "port", "rail", "platform", "plant", "hub", "event", "weather", "alert"]);
/** Pixels that a sign reaches beyond its place. */
const REACH = 10;

/** The layers also list what waits just outside the picture. The reader does not see that, nor what lies under a list or the legend. */
export function isOnScreen({ hit: { kind, x, y } }: Listed, camera: Pick<MapCamera, "screenOf" | "padding" | "width" | "height">): boolean {
  if (!AT_ONE_PLACE.has(kind)) return true;
  const p = camera.screenOf(x, y, 0), { left, bottom } = camera.padding;
  return p.depth > 0 && p.x > left - REACH && p.x < camera.width + REACH && p.y > -REACH && p.y < camera.height - bottom + REACH;
}

/** Everything in view, read again each time the map comes to rest. */
export function useInView(engine: MapEngine | null, enabled: boolean, ...again: unknown[]): Listed[] {
  const [list, setList] = useState<Listed[]>([]);
  useEffect(() => {
    if (!engine || !enabled) return;
    let timers: number[] = [];
    const read = () => { const now = engine.list().filter((l) => isOnScreen(l, engine.camera)); setList((old) => (isSame(old, now) ? old : now)); };
    const plan = () => { timers.forEach(clearTimeout); timers = MOMENTS.map((ms) => window.setTimeout(read, ms)); };
    plan();
    const stops = [engine.on("view", plan), engine.on("mode", plan), engine.on("ready", plan)];
    return () => { timers.forEach(clearTimeout); stops.forEach((stop) => stop()); };
  }, [engine, enabled, ...again]);
  return list;
}

interface Props {
  engine: MapEngine;
  list: Listed[];
  measure: ShownMeasure | null;
  /** The thing that the list points at. The map lights it and shows its facts. */
  onPoint: (hit: Hit | null) => void;
  onPick: (hit: Hit) => void;
}

/** The assets in view as a list, for the keyboard and for screen readers. It does everything that the pointer does. */
export function InView({ engine, list, measure, onPoint, onPick }: Props) {
  const box = useRef<HTMLDivElement>(null), [active, setActive] = useState("");
  const groups = useMemo(() => {
    const [x0, y0, x1, y1] = engine.camera.bounds();
    const regions = FINEST.filter((code) => { const [x, y] = REGIONS[code].at; return x > x0 && x < x1 && y > y0 && y < y1; }).map((code): Listed => {
      const [x, y] = REGIONS[code].at, reading = measure?.regions[code] ?? measure?.regions[code.slice(0, 2)];
      return { hit: { kind: "region", layer: "regions", id: code, x, y, distance: 0 }, name: REGIONS[code].name, size: reading?.text ?? "", weight: 0 };
    });
    // Where every region has its tank, the tank stands for the region. One of them in the list is enough.
    const hasTanks = !measure && list.some((l) => l.hit.kind === "storage");
    return KINDS.map(([kind, name]) => ({ kind, name, all: kind !== "region" ? list.filter((l) => l.hit.kind === kind).map(short) : hasTanks ? [] : regions })).filter((g) => g.all.length);
  }, [engine, list, measure]);
  const shown = groups.flatMap((g) => g.all.slice(0, MOST)), idOf = ({ hit }: Listed) => `${hit.layer}/${hit.id}`, current = shown.some((l) => idOf(l) === active) ? active : shown[0] && idOf(shown[0]);

  const move = (e: KeyboardEvent) => {
    const all = [...(box.current?.querySelectorAll<HTMLButtonElement>("button") ?? [])], i = all.indexOf(document.activeElement as HTMLButtonElement);
    const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: all.length - 1 }[e.key];
    if (next === undefined || i < 0) return;
    e.preventDefault();
    all[Math.max(0, Math.min(all.length - 1, next))]?.focus();
  };
  return (
    <div ref={box} className={s.inView} onKeyDown={move}>
      {groups.map(({ kind, name, all }) => (
        <section key={kind} aria-label={name}>
          <h3>{name}<span>{all.length}</span></h3>
          <ul>
            {all.slice(0, MOST).map((l) => (
              <li key={idOf(l)}>
                <button type="button" className={cx(kind === "event" && s.tall)} tabIndex={idOf(l) === current ? 0 : -1} onFocus={() => { setActive(idOf(l)); onPoint(l.hit); }} onBlur={() => onPoint(null)}
                  onPointerEnter={() => onPoint(l.hit)} onPointerLeave={() => onPoint(null)} onClick={() => onPick(l.hit)}>
                  <span data-tip-cut={l.name}>{l.name}</span><small>{l.size}</small>
                </button>
              </li>
            ))}
          </ul>
          {all.length > MOST && <p>{all.length - MOST} more. Zoom in to list them.</p>}
        </section>
      ))}
      {!groups.length && <p>Nothing in view has facts. Move or zoom the map.</p>}
    </div>
  );
}
