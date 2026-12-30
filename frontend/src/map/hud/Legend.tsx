import { useRef, useState, type CSSProperties, type ReactNode, type Ref } from "react";
import { useApp } from "@/app/store";
import { Button, IconButton, Popover, day, inSentence, month, num, period, shortSpan } from "@/ui";
import type { MapData } from "../data";
import type { MapEngine } from "../engine/engine";
import { LAYERS, type LayerId, type LayerInfo } from "../engine/layers";
import type { Evidence, HitKind, Listed, MapMode } from "../engine/types";
import { INK } from "../flat/ink";
import { MEASURES, aboutOf, classOf, edgeTexts, type ShownMeasure } from "../measures";
import { FEWER, legend as widths, type TankerLayer } from "../movement";
import { FLOW } from "../palette";
import type { RefineryLayer } from "../refineries/layer";
import { STATE_MARKS } from "../refineries/marks";
import { ONE_JACK, SAND } from "../sites/basins";
import { liquidOf } from "../storage/liquids";
import { WATER_INK, widthOf } from "../waterways";
import { isOn, type Switches } from "./address";
import { useClock } from "./clock";
import { EVIDENCE, EvidenceLine } from "./facts";
import s from "./hud.module.css";
import { AlertSign, EventSign, HubSign, WeatherSign } from "./signs";

/** The tints of `sites/pipelines.ts`. */
const PIPES = [["productLines", "#6e9aa4"], ["crudeLines", "#a87454"], ["gasLines", "#8c86a8"]] as const satisfies readonly (readonly [LayerId, string])[];
/** Signs of the flat modes, as `engine/symbols.ts` draws them. Hex World has the ring of the refineries alone. */
const SIGNS: { kind: HitKind; name: string; tip?: string; sign: ReactNode }[] = [
  { kind: "refinery", name: "Refinery, sized by capacity", tip: "The area follows the reported crude capacity.", sign: <circle cx={7} cy={7} r={5} fill="#cfd6da" fillOpacity={0.2} stroke="#cfd6da" strokeWidth={1.2} /> },
  { kind: "terminal", name: "Terminal", sign: <rect x={3} y={3} width={8} height={8} fill="#87959c" stroke="#c3ced3" /> },
  { kind: "port", name: "Port or dock", sign: <path d="M7 2.4v8.8M4.4 4.6h5.2M2.6 8.2c.6 2 2.2 3.2 4.4 3.2s3.8-1.2 4.4-3.2" fill="none" stroke="#c3ced3" strokeWidth={1.3} /> },
  { kind: "rail", name: "Rail terminal", sign: <rect x={1.5} y={5.2} width={11} height={3.6} fill="#a89c88" /> },
  { kind: "platform", name: "Offshore platform", sign: <path d="M7 2.2 12 11H2z" fill="#6f858f" stroke="#d3dfe4" strokeWidth={0.8} /> },
  { kind: "plant", name: "Biofuel plant", sign: <path d="M7 2 12 7l-5 5-5-5z" fill="#5f7038" stroke="#c9cfb2" /> },
];
/** The widest ribbon that fits in the line. When the reader is close, a smaller volume stands in for it. */
const TALLEST = 16;

const Sign = ({ children }: { children: ReactNode }) => <svg width={14} height={14} viewBox="0 0 14 14" aria-hidden="true">{children}</svg>;
/** A sign or a line with its name. */
const Pair = ({ sign, name, tip, color }: { sign: ReactNode; name: ReactNode; tip?: string; color?: string }) => <span className={s.pair} data-tip={tip} style={color ? lineOf(color) : undefined}>{sign}{name}</span>;
const lineOf = (color: string) => ({ "--line": color }) as CSSProperties;

/** Colours of a measure with the values where one ends and the next begins. */
function ColourKey({ shown: { title, scale, period: at, id } }: { shown: ShownMeasure }) {
  const step = 27, { colours, unit, ends } = scale, { evidence, freq } = MEASURES[id];
  return (
    <li>
      <b>{title}{unit && `, ${unit}`}</b>
      {evidence && <Pair tip={EVIDENCE[evidence].about} sign={<EvidenceLine of={evidence} />} name={EVIDENCE[evidence].name.toLowerCase()} />}
      <span>{ends[0]}</span>
      <svg width={colours.length * step} height={20} aria-hidden="true">
        {colours.map((c, i) => <rect key={i} x={i * step} y={2} width={step - 1} height={7} fill={c} />)}
        {edgeTexts(scale).map((text, i) => <text key={text} x={(i + 1) * step - 0.5} y={19} textAnchor="middle" fill="var(--ink-3)" fontSize={10}>{text}</text>)}
      </svg>
      <span>{ends[1]}</span>
      <svg width={14} height={9} aria-hidden="true"><rect width={14} height={9} fill={INK.blank} /><path d="M-1 5 5 -1M2 9 11 0M8 10 15 3" stroke={INK.hatch} strokeWidth={1.4} /></svg>
      <span>no data</span>
      {at && <i>{period(at, freq)}</i>}
    </li>
  );
}

/** The month of the movements in a week of history. EIA publishes them later than stocks, so the newest weeks have none. */
function monthOf({ playback }: MapData, week: number): string | undefined {
  const i = playback?.month_of_week[week];
  return typeof i === "number" ? playback!.months[i] : undefined;
}

interface Props {
  engine: MapEngine;
  mode: MapMode;
  data: MapData;
  /** Everything in view. The legend explains that and nothing else. */
  list: readonly Listed[];
  switches: Switches;
  /** Little room: the keys then use fewer words, and what one ship and one pumpjack stand for moves to the notes. */
  isNarrow: boolean;
  ref: Ref<HTMLElement>;
  /** Extra controls at the end, such as the sources. */
  children?: ReactNode;
  onClose: () => void;
}

/** What the colours, lines and signs on the map mean: only those on screen now. */
export function Legend({ engine, mode, data, list, switches, isNarrow, ref, children, onClose }: Props) {
  const product = useApp((a) => a.product), week = useClock((c) => (c.week === null ? null : Math.floor(c.week)));
  const kinds = new Set(list.map((l) => l.hit.kind)), layers = new Set(list.map((l) => l.hit.layer)), isFlat = mode === "terminal" || mode === "flows";
  const can = (id: LayerId) => isOn(switches, id) && LAYERS[id].modes[mode] > 0;
  const color = product === "CRUDE" ? FLOW.crude : FLOW.product;

  const isMoving = layers.has("flows") || layers.has("trade"), perShip = can("tankers") && layers.has("trade") ? engine.get<TankerLayer>("tankers")?.perShip : undefined;
  const ship = perShip ? `One ship: ${num(perShip, "", 0)} kb/d` : undefined, hasJacks = !isFlat && kinds.has("basin"), jack = `One pumpjack: ${ONE_JACK} kb/d`;
  const at = week !== null ? data.playback?.dates[week] : undefined, months = week !== null ? monthOf(data, week) : data.network?.period, weekly = at ?? data.gauges?.period;
  const wide = isMoving ? widths(product, engine.camera.view.scale, mode).filter((w) => w.pixels <= TALLEST) : [];

  // A scenario adds a long key of its own, so the others say it shorter.
  const isShort = isNarrow || (data.impact !== null && can("scenario")), keys: ReactNode[] = [];
  if (data.impact && can("scenario")) {
    keys.push(<li key="scenario"><b className={s.scenarioKey}>Scenario: {data.impact.name}</b><span>model results{data.scenarioDate && ` for ${day(data.scenarioDate)}`}</span></li>);
  }
  if (data.resting && can("scenario")) keys.push(<li key="scenario"><b className={s.scenarioKey}>Scenario: {data.resting}</b><span>not on the map: it starts from the latest data</span></li>);
  if (can("measure") && data.measure) keys.push(<ColourKey key="measure" shown={data.measure} />);
  else if (can("measure") && data.missing) keys.push(<li key="measure"><b>{data.missing.title}</b><span>no data. {data.missing.why}</span></li>);
  // The plates of a scenario tell stocks as well, but they are no tanks.
  if (layers.has("storage")) {
    const years = data.gauges?.range_years, isScenario = data.impact !== null && can("scenario") && Object.keys(data.impact.stocks).length > 0;
    keys.push(
      <li key="storage" data-tip={`The bottom of the glass is the lowest week of the range and the top is the highest. ${isScenario ? "The striped level is the scenario, and the dashed line is the level without it." : "The pale line is the five-year average."}`}>
        <Sign><rect x={3} y={1} width={8} height={12} fill="#11171b" stroke="#8b979e" strokeWidth={0.8} /><rect x={3.5} y={7} width={7} height={5.6} fill={liquidOf(product)} /><path d="M2 5h10" stroke="#eef3f5" strokeWidth={1.2} strokeDasharray={isScenario ? "2.6 1.4" : undefined} /></Sign>
        <span>Stocks in their {years ? `${years === 10 ? "ten" : years}-year ` : ""}range{isScenario ? ", dashed line: without the scenario" : !isShort && ", line: five-year average"}</span>{weekly && <i>{day(weekly)}</i>}
      </li>,
    );
  }
  const signs = SIGNS.filter(({ kind }) => kinds.has(kind) && (isFlat || kind === "refinery"));
  if (signs.length) keys.push(<li key="signs">{signs.map(({ kind, name, tip, sign }) => <Pair key={kind} sign={<Sign>{sign}</Sign>} name={isNarrow ? name.split(",")[0] : name} tip={tip} />)}</li>);
  // Only what is in view. In Fundamentals the plants carry no such marks.
  const plants = kinds.has("refinery") && mode !== "fundamentals" ? engine.get<RefineryLayer>("refineries")?.signs : undefined, mark = (fill: string) => <Sign><circle cx={7} cy={7} r={3.6} fill={fill} /></Sign>;
  if (plants && (plants.isShut || plants.isPartlyShut || (plants.isDark && !isFlat))) {
    keys.push(
      <li key="plants">
        {plants.isShut && <Pair sign={isFlat ? <Sign><path d="m3 3 8 8m0-8-8 8" stroke={STATE_MARKS.shutdown.fill} strokeWidth={2} /></Sign> : mark(STATE_MARKS.shutdown.fill)} name="Shut or closed" tip="A public report of the last 45 days says so, or the plant closed after EIA's yearly list. The state of all other plants is unknown." />}
        {plants.isPartlyShut && <Pair sign={mark(STATE_MARKS.partial.fill)} name="Partly shut" tip="A public report of the last 45 days says so." />}
        {plants.isDark && !isFlat && <Pair sign={<Sign><path d="M1.5 12V8l3-1.6V8l3-1.6V8L10 6.4V2.5h2V12z" fill="#22282c" stroke="#66727a" strokeWidth={0.8} /></Sign>} name="Dark plant: idle or closed" />}
      </li>,
    );
  }
  if (isFlat && kinds.has("basin")) keys.push(<li key="fields"><Pair sign={<Sign><rect x={0.8} y={3} width={12.4} height={8} rx={2.5} fill={SAND} fillOpacity={0.25} stroke={SAND} strokeOpacity={0.7} /></Sign>} name="Oil field" /></li>);
  if (kinds.has("hub")) keys.push(<li key="hubs"><Pair sign={<HubSign />} name="Market hub, with or without a public price" tip="EIA publishes daily spot prices for a few places. The gap beside a price is to the Gulf Coast, or for WTI to Brent." /></li>);
  if (hasJacks && !isNarrow) keys.push(<li key="basins"><span>{jack}</span></li>);
  if (kinds.has("pipeline")) {
    keys.push(
      <li key="pipelines" data-tip="Marks move along a pipeline only where a source states its direction.">
        <b>Pipelines</b>{PIPES.filter(([id]) => can(id)).map(([id, c]) => <Pair key={id} color={c} sign={<EvidenceLine of="observed" width={16} />} name={LAYERS[id].name} />)}
      </li>,
    );
  }
  if (kinds.has("waterway")) {
    const mst = 100, thick = widthOf(mst);
    keys.push(<li key="waterways"><Pair tip="Crude oil and products together, both ways, in 2023. U.S. Army Corps of Engineers" sign={<svg width={20} height={8} aria-hidden="true"><rect y={4 - thick / 2} width={20} height={thick} fill={WATER_INK} /></svg>} name={`Waterway, ${mst} million tons of petroleum a year`} /></li>);
  }
  if (can("storms") && data.storms?.length) keys.push(<li key="storms"><b>Storms</b><span>{isNarrow ? "by wind speed" : "size and colour follow wind speed"}</span></li>);
  // Before the movements, whose key is the longest: on a laptop the rest then fills one line, and the movements the next.
  if (kinds.has("alert") || kinds.has("event") || kinds.has("weather")) {
    keys.push(
      <li key="conditions">
        {kinds.has("alert") && <Pair sign={<AlertSign />} name="Unusually high or low" tip="A figure far outside its usual range for the time of year" />}
        {kinds.has("event") && <Pair sign={<EventSign />} name="Event" tip="A disruption or another event, with a dated source" />}
        {kinds.has("weather") && <Pair sign={<WeatherSign />} name="Weather alert" tip="In effect now" />}
      </li>,
    );
  }
  // Where the map shows nothing but changes, no usual movement is in view, and the width has a scale of its own.
  const changed = data.impact?.alone && can("scenario") && can("flows") ? Object.values(data.impact.movements) : [];
  if (changed.length) {
    const by = changed.map((m) => (m.scenario ?? 0) - (m.base ?? 0)), key = (name: string, c: string) => <Pair key={name} color={c} sign={<EvidenceLine of="estimated" width={16} />} name={name} />;
    keys.push(<li key="changes" data-tip="The largest change always has the same width, and the others follow it. What does not change is not drawn. Flows shows every movement."><b>Changed movements</b>{by.some((x) => x < 0) && key("fewer", FEWER)}{by.some((x) => x > 0) && key("more", color)}<i>kb/d{data.impact?.during && `, average ${shortSpan(...data.impact.during)}`}</i></li>);
  }
  // Marks on pipelines move as well. In a narrow frame the movements need a whole line, so this one goes before them.
  const speed = (isMoving || kinds.has("pipeline")) && <li key="speed"><i>Speed has no meaning</i></li>;
  if (speed && isNarrow) keys.push(speed);
  if (isMoving) {
    keys.push(
      <li key="flows" style={lineOf(color)}>
        <b>Movements</b>
        {(Object.keys(EVIDENCE) as Evidence[]).map((e) => <Pair key={e} tip={EVIDENCE[e].about} sign={<EvidenceLine of={e} />} name={EVIDENCE[e].name.toLowerCase()} />)}
        {wide.map(({ kbd, pixels }) => {
          const thick = Math.max(pixels, 0.8);
          return <Pair key={kbd} sign={<svg width={20} height={TALLEST} aria-hidden="true"><rect y={(TALLEST - thick) / 2} width={20} height={thick} fill={color} opacity={0.85} /></svg>} name={num(kbd, "", 0)} />;
        })}
        <i>kb/d{months && `, ${month(months)}`}</i>
      </li>,
    );
  }
  if (speed && !isNarrow) keys.push(speed);
  if (ship && !isNarrow) keys.push(<li key="ships" data-tip="Barge tows on the rivers stand for the same amount."><Sign><path d="M1.2 7.6h11.6l-1.8 3H3zM3.2 7.4V4.8h2v2.6" fill="#c9d4d8" /></Sign><span>{ship}, not a real vessel</span></li>);

  const shown = (Object.entries(LAYERS) as [LayerId, LayerInfo][]).filter(([id, l]) => l.note && can(id) && (layers.has(id) || (id === "measure" && data.measure) || (id === "scenario" && data.impact) || (id === "tankers" && ship) || (id === "tiles" && mode === "hex")));
  return (
    <footer ref={ref} className={s.legend} aria-label="Legend">
      <ul className={s.keys}>{keys}</ul>
      <div>
        <Notes layers={shown} product={product} measure={data.measure} gaps={data.gaps} remarks={data.remarks} isPlaying={week !== null} counts={isNarrow ? { tankers: ship, basins: hasJacks ? jack : undefined } : {}} />
        {children}
        <IconButton small icon="close" label="Hide the legend" onClick={onClose} />
      </div>
    </footer>
  );
}

/** What each drawing claims, and what it does not. */
function Notes({ layers, product, measure, gaps, remarks, isPlaying, counts }: { layers: [LayerId, LayerInfo][]; product: string; measure: ShownMeasure | null; gaps: readonly string[]; remarks: MapData["remarks"]; isPlaying: boolean; /** What one drawing stands for, where the line of keys has no room to say it. */ counts: Partial<Record<LayerId, string>> }) {
  const button = useRef<HTMLButtonElement>(null), [open, setOpen] = useState(false);
  // The box stands on the legend, not on the button inside it, so the keys stay in sight.
  const above = () => (button.current?.getBoundingClientRect().top ?? 0) - (button.current?.closest("footer")?.getBoundingClientRect().top ?? 0) + 6;
  return (
    <>
      <Button ref={button} quiet small aria-expanded={open} onClick={() => setOpen(!open)}>Notes</Button>
      {open && (
        <Popover anchor={button} onClose={() => setOpen(false)} side="top" align="end" gap={above()} label="Notes on what is on the map" className={s.notes}>
          <h3>What is on the map now</h3>
          <dl>
            {isPlaying && <div><dt>History</dt><dd>Stocks and utilization change by week, movements by month. Refineries and oil fields stay the same while time runs, and the pipelines are those of today.</dd></div>}
            {gaps.length > 0 && <div><dt>Not published</dt>{gaps.map((g) => <dd key={g}>{g}</dd>)}</div>}
            {layers.map(([id, { name, note }]) => {
              const evidence = classOf(id, measure?.id);
              return <div key={id}><dt>{name}{evidence && <><EvidenceLine of={evidence} width={18} /><small>{EVIDENCE[evidence].name}</small></>}</dt><dd>{counts[id] && `${counts[id]}. `}{note}{id === "measure" && measure && ` ${measure.title}: ${inSentence(aboutOf(measure.id, product))}`}{remarks[id] && ` ${remarks[id]}`}</dd></div>;
            })}
          </dl>
        </Popover>
      )}
    </>
  );
}
