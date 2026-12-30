import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { mapFile } from "@/api/files";
import { cx, month, some, useSize } from "@/ui";
import { placeName, useNames, type Trade } from "./data";
import { percent, tradeOf, type Network } from "./facts";
import { copies, frame, labels, outline, project, type Disc, type Spot } from "./world";
import s from "./flows.module.css";

let pen: CanvasRenderingContext2D | null = null;
const widthOf = (text: string) => { pen ??= document.createElement("canvas").getContext("2d"); if (!pen) return text.length * 6; pen.font = '11px "IBM Plex Sans Condensed"'; return pen.measureText(text).width; };
type Partner = Trade["partners"][number];
const HOME = "home";
const placeOf = (p: Partner) => (p.lon === null || p.lat === null ? null : project(p.lon, p.lat));
/** The map covers the partners that make up this much of the trade of twelve months. That keeps it in place from month to month. */
const COVERED = 97;

/** Where the barrels came from or went to. The area of a circle is the volume of the month. */
export function WorldMap({ of, net, corridor, onPick }: { of: Trade; net: Network | undefined; corridor: string | null; onPick: (corridor: string) => void }) {
  const [measure, { width, height }] = useSize<HTMLDivElement>(), names = useNames();
  const land = useQuery({ queryKey: ["world outline"], staleTime: Infinity, queryFn: async () => { const reply = await mapFile("base/world_land.geojson"); if (!reply.ok) throw new Error("The outline is missing."); return outline(await reply.json()); } });
  const abroad = corridor ? tradeOf(corridor)?.abroad : null, node = net?.nodes.find((n) => n.id === of.region), start = of.region === "US" ? project(-97, 38.5) : node?.lon != null && node.lat != null ? project(node.lon, node.lat) : null;
  const lit = useMemo(() => new Set(!abroad ? [] : of.partners.filter((p) => p.id === corridor || `TR:${p.trade_region}` === abroad).map((p) => p.id)), [of, corridor, abroad]);

  const radius = useMemo(() => {
    const most = Math.max(1, ...of.partners.map((p) => p.volume.value ?? 0)), largest = Math.max(7, Math.min(22, width / 26, height / 10));
    return (p: Partner) => Math.max(1.5, largest * Math.sqrt(Math.max(0, p.volume.value ?? 0) / most));
  }, [of, width, height]);
  const view = useMemo(() => {
    const main: Disc[] = start ? [[...start, 4]] : [];
    let share = 0;
    for (const p of of.partners) { const at = placeOf(p); if (at && (share < COVERED || lit.has(p.id))) main.push([...at, radius(p)]); share += p.share_12 ?? 0; }
    return frame(main, width, height);
  }, [of, lit, radius, start?.[0], start?.[1], width, height]);
  const [spots, outside] = useMemo((): [Spot[], number] => {
    const known = of.partners.filter((p) => placeOf(p) && (p.volume.value ?? 0) > 0);
    const all = known.map((p): Spot => { const [x, y] = placeOf(p)!; return { id: p.id, name: p.name, x: (x - view.x) * view.scale, y: (y - view.y) * view.scale, r: radius(p), value: p.volume.value! }; }).sort((a, b) => b.value - a.value);
    const seen = all.filter((c) => c.x > 0 && c.x < width && c.y > 0 && c.y < height);
    return [seen, all.length - seen.length];
  }, [of, view, radius, width, height]);
  const at = start && [(start[0] - view.x) * view.scale, (start[1] - view.y) * view.scale], home = placeName(of.region, net, names);
  // The region itself is named like the partners, and before them.
  const words = useMemo(() => labels([...(at ? [{ id: HOME, name: home, x: at[0]!, y: at[1]!, r: 3, value: Infinity }] : []), ...spots], width, height, widthOf, spots.find((x) => lit.has(x.id))?.id ?? null, 1 + Math.max(3, Math.round(width / 70))), [spots, width, height, lit, home, at?.[0], at?.[1]]);

  const about = `Map of ${of.direction}, ${month(of.period)}. The table lists the same countries.`;
  return (
    <div ref={measure} className={s.world}>
      {width > 0 && height > 0 && (
        <svg width={width} height={height} role="img" aria-label={about}>
          {land.data && <g className={s.land} transform={`scale(${view.scale}) translate(${-view.x} ${-view.y})`}>{copies(view, width).map((x) => <path key={x} d={land.data} transform={`translate(${x} 0)`} />)}</g>}
          {spots.map((c) => { const p = of.partners.find((x) => x.id === c.id)!; return <circle key={c.id} cx={c.x} cy={c.y} r={c.r} className={cx(s.spot, lit.has(c.id) && s.on)} data-tip={`${c.name}: ${some(c.value)} kb/d${typeof p.share === "number" ? `, ${percent(p.share)} of all ${of.direction}` : ""}. ${p.place ? `The circle stands at ${p.place}.` : ""}`} onClick={() => onPick(c.id)} />; })}
          {at && <rect x={at[0]! - 3} y={at[1]! - 3} width={6} height={6} className={s.home} data-tip={home} />}
          {words.map((w) => <text key={w.id} x={w.x} y={w.y} dy="0.33em" textAnchor={w.end ? "end" : "start"} className={cx(w.id === HOME ? s.here : lit.has(w.id) && s.on)}>{w.text}</text>)}
        </svg>
      )}
      {(land.isError || outside > 0) && <p className={s.lost}>{land.isError ? "The outline of the continents could not be loaded. The circles are in the right places." : `${outside} smaller ${outside === 1 ? "partner is" : "partners are"} off this map.`}</p>}
    </div>
  );
}
