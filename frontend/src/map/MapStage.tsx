import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useEscape, useShortcut } from "@/app/keys";
import { useParam } from "@/app/params";
import { WORKSPACES } from "@/app/registry";
import { useApp } from "@/app/store";
import { Button, TextButton, day, inSentence, month, period, useSize } from "@/ui";
import { useConditions } from "./conditions/data";
import type { SignLayer } from "./conditions/layer";
import { isPlaced } from "./conditions/model";
import { useMapData, type OwnHistory, type ScenarioResult } from "./data";
import { attachMap, bringIn, centred, coverFoot, detachMap, frameMap, goHome, openFlat, openMap, showPlaces, useMapHost } from "./engineHost";
import { project } from "./engine/geo";
import { LAYERS, type LayerId } from "./engine/layers";
import type { Card, Hit, HitKind, MapMode } from "./engine/types";
import { REGIONS, isRegion } from "./flat/regions";
import { isOn, type Switches } from "./hud/address";
import { useClock } from "./hud/clock";
import { Conditions } from "./hud/Conditions";
import { useErrand } from "./hud/errand";
import { sumOf } from "./hud/flow";
import { InView, useInView } from "./hud/InView";
import { LayerPanel } from "./hud/LayerPanel";
import { Legend } from "./hud/Legend";
import { MeasureSelect } from "./hud/MeasureSelect";
import { useMapMemory } from "./hud/memory";
import { ModeBar } from "./hud/ModeBar";
import { NoPicture, Notices } from "./hud/Notices";
import { nearest, type Place } from "./hud/places";
import { PlaceSearch } from "./hud/PlaceSearch";
import { around, regionCard } from "./hud/region";
import { Sources } from "./hud/Sources";
import { TimeBar } from "./hud/TimeBar";
import { Pin, Tip } from "./hud/Tip";
import { useAddress } from "./hud/useAddress";
import { usePointed } from "./hud/usePointed";
import { ViewButtons } from "./hud/ViewButtons";
import { WatchPanel } from "./hud/WatchPanel";
import type { AreaMap, RegionMeasure, ScenarioImpact, SourcingRoute } from "./inputs";
import { MEASURES, PLAYS_ALONE, isMeasure, type MeasureId } from "./measures";
import { centreOf, isCentre } from "./refineries";
import s from "./MapStage.module.css";

export type Preset = "overview" | "full" | "flows" | "scenario" | "replay" | "specs" | "sourcing" | "network" | "refineries";

interface Look {
  /** Mode on opening. Null: the one used last on this computer. */
  mode: MapMode | null;
  /** Layers, the list, search, and the legend with its sources. */
  tools: boolean;
  time: boolean;
  /** One line at the foot in place of the tools: what is out of the ordinary, and what the tanks and ribbons mean. */
  line?: boolean;
  /** Layers that open on or off here, where that differs from the usual. */
  layers?: Switches;
  /** The picture alone, in its one mode, for a screen that brings its own key and controls. Nothing on it moves by itself. */
  plain?: boolean;
  /** It opens from straight above. The next screen gets its tilt back. */
  flat?: boolean;
  /** Its picture belongs to one screen: the full map would open without it. So no button leads there, and full screen shows it larger. */
  own?: boolean;
  /** Of the movements, only those that the scenario changes. In Flows the usual ones are the picture, and they stay. */
  changes?: boolean;
}

/** What moves and what stands in the country. A screen about something else leaves it out. */
const NO_MARKET: Switches = { flows: false, trade: false, tankers: false, measure: false, storage: false, basins: false, platforms: false, terminals: false, rail: false, ports: false, refineries: false };

const LOOKS: Record<Preset, Look> = {
  overview: { mode: null, tools: false, time: false, line: true, layers: { alerts: true, events: true } },
  full: { mode: null, tools: true, time: true, layers: { alerts: true, events: true } },
  flows: { mode: "flows", tools: true, time: false },
  // Oil fields, platforms and last month's foreign cargoes do not change in a scenario, and their labels would stand over the regions that do.
  scenario: { mode: "hex", tools: true, time: false, changes: true, layers: { basins: false, platforms: false, trade: false } },
  replay: { mode: "hex", tools: true, time: false, layers: { storms: true } },
  // Areas of a few counties count here, and a tilt would press the small ones in the Northeast flat.
  specs: { mode: "terminal", tools: false, time: false, plain: true, flat: true, layers: { ...NO_MARKET, pipelines: false, rivers: false, scenario: false } },
  // The trips are the picture. What moved last month and every other site would only stand in their way.
  sourcing: { mode: "terminal", tools: false, time: false, own: true, layers: { ...NO_MARKET, pipelines: false, scenario: false } },
  // What a model would move, over its value for each region. The lines in the ground say nothing about either.
  network: { mode: "terminal", tools: false, time: false, own: true, layers: { ...NO_MARKET, measure: true, flows: true, trade: true, pipelines: false, rivers: false } },
  // The plants of a list, and nothing else.
  refineries: { mode: "terminal", tools: false, time: false, layers: { ...NO_MARKET, refineries: true, pipelines: false, scenario: false } },
};
/** In a smaller frame than this only the mode selector fits beside the picture. */
const SMALL = { width: 640, height: 380 }, SMALL_PLAIN = { width: 420, height: 240 };
/** On a phone the row above the picture has no room for the way to the map. The list of screens has it too. */
const PHONE = 460;
/** Room for the legend in the home view: two lines. It never changes with the mode, or the map would move. In a frame narrower than `NARROW` the legend uses fewer words. */
const FOOT = { legend: 52, line: 28 }, NARROW = 1080;
/** Pixels per km at which the map stops when it flies to an area. A short stretch of water would fill the picture. */
const NEAREST = 5;

/** Layers that are off at first. Whoever looks for something in them wants to see it. */
const OWN_LAYER: Partial<Record<HitKind, LayerId>> = { hub: "hubs", waterway: "waterways", plant: "biofuels" };

const HAS_SIGNALS = WORKSPACES.some((w) => w.id === "signals");

interface Props {
  preset: Preset;
  height?: CSSProperties["height"];
  /** Colours for the regions: a measure of the map, or a ready one from this screen. Without it the reader chooses. */
  measure?: MeasureId | RegionMeasure | null;
  /** The result of a scenario that this screen runs, or a ready answer of another model. Without it the map shows the scenario that the reader shows everywhere. */
  scenario?: ScenarioResult | ScenarioImpact | null;
  /** Trips to one market that this screen compares, for the preset "sourcing". Keep the list the same object while nothing changes. */
  routes?: SourcingRoute[] | null;
  /** Areas of a law on one day, for the preset "specs". Keep the object the same while nothing changes. */
  areas?: AreaMap | null;
  /** Only these refineries, by id, for a screen with filters of its own. Null shows all of them. Keep the set the same object while nothing changes. */
  plants?: ReadonlySet<string> | null;
  /** Places that the map shows at first, instead of the whole country. The reader can still go anywhere. Keep the list the same object while nothing changes. */
  places?: readonly { lon: number; lat: number }[] | null;
  /** Something that the screen points at, such as the row under the pointer. A text alone is the id of a movement. */
  highlight?: { kind: HitKind; id: string } | string | null;
  /** Called with each thing that the reader clicks. Return true to take over; otherwise the map opens it as usual. */
  onSelect?: (hit: Hit) => boolean | void;
  /** Called with the thing under the pointer, and with null when the pointer leaves it. */
  onPoint?: (hit: Hit | null) => void;
  /**
   * Weeks that this screen plays itself, such as the replay. `useClock` holds the position in them, and every dated figure
   * on the map comes from them. Null while the screen does not know its weeks yet: the map then shows no figures.
   */
  history?: OwnHistory | null;
  /** Controls of the screen, at the end of the time strip. */
  foot?: ReactNode;
  /** Controls of the screen, at the right end of the row above the picture. */
  corner?: ReactNode;
}

/**
 * The map as a part of a screen. All screens share one map, so its camera and its loaded world survive a change of
 * screen; only one stage can be on screen at a time.
 */
export function MapStage({ preset, height, measure: given, scenario, routes = null, areas = null, plants = null, places = null, highlight = null, onSelect, onPoint, history, foot, corner }: Props) {
  const lit = useMemo(() => (typeof highlight === "string" ? { kind: "flow" as const, id: highlight } : highlight), [highlight]);
  const look = LOOKS[preset], { status, engine, inputs, complete, slow } = useMapHost();
  const product = useApp((a) => a.product), region = useApp((a) => a.region), refinery = useApp((a) => a.refinery), context = useApp((a) => a.context), hoverRegion = useApp((a) => a.hoverRegion);
  const { moving, legend, panel } = useMapMemory(), { mode, setMode, first, switches, isChanged, setSwitches } = useAddress(engine, look.mode, look.layers, look.plain);

  const isOwn = history !== undefined, measures = isOwn ? PLAYS_ALONE : undefined;
  const [measureText, setMeasure] = useParam("measure", "normal"), chosen: MeasureId = isMeasure(measureText) && (!measures || measures.includes(measureText)) ? measureText : "normal";
  const canMeasure = (mode === "terminal" || mode === "fundamentals") && isOn(switches, "measure");
  const data = useMapData(inputs, { measure: given === undefined ? chosen : given, storms: look.tools && isOn(switches, "storms"), hubs: isOn(switches, "hubs") && LAYERS.hubs.modes[mode] > 0, scenario, alone: !!look.changes && mode !== "flows", plants, history: isOwn ? history : look.time });
  // A screen with weeks of its own tells its own events. Here they would give away what is still to come.
  const now = useConditions(inputs, { events: !isOwn && (!!look.line || isOn(switches, "events")), weather: !isOwn && (!!look.line || isOn(switches, "weather")), alerts: !isOwn && (!!look.line || isOn(switches, "alerts")) });

  useEffect(openMap, []);
  useEffect(() => { inputs?.set({ routes }); }, [inputs, routes]);
  useEffect(() => { inputs?.set({ areas }); }, [inputs, areas]);
  useEffect(() => () => inputs?.set({ routes: null, areas: null }), [inputs]);
  useEffect(() => { engine?.play(moving); }, [engine, moving]);

  // The picture and its frame

  const box = useRef<HTMLDivElement | null>(null), picture = useRef<HTMLDivElement>(null), [measureBox, size] = useSize<HTMLDivElement>();
  const frame = useCallback((el: HTMLDivElement | null) => { box.current = el; return measureBox(el); }, [measureBox]);
  const least = look.plain ? SMALL_PLAIN : SMALL, isSmall = size.width < least.width || size.height < least.height, hasBar = !look.plain || corner !== undefined, tools = look.tools && !isSmall, open = tools ? panel : null, hasLine = !!look.line && !isSmall, room = tools && legend ? FOOT.legend : hasLine ? FOOT.line : 0;
  const padding = useMemo(() => ({ left: open ? 272 : 8, right: isSmall ? 8 : 52, top: hasBar ? 42 : 8, bottom: Math.max(room, 8) }), [open, isSmall, hasBar, room]);

  const framed = useRef(size);
  useLayoutEffect(() => {
    if (!engine || !size.width || !size.height) return;
    // A panel that opens moves the map gently. A window that changes its size does not.
    frameMap(engine, size.width, size.height, padding, framed.current === size ? 0.35 : 0);
    framed.current = size;
  }, [engine, size, padding]);
  const [legendBox, { height: legendHeight }] = useSize<HTMLElement>(), covered = room ? legendHeight : 0;
  useLayoutEffect(() => { if (engine) coverFoot(engine, Math.max(covered, 8)); }, [engine, size, padding, covered]);
  const asked = useRef(first);
  asked.current = first;
  useLayoutEffect(() => {
    const el = picture.current;
    if (!engine || !el) return;
    attachMap(engine, el, asked.current);
    return () => detachMap(engine, el);
  }, [engine]);
  useLayoutEffect(() => (engine && look.flat ? openFlat(engine) : undefined), [engine, look.flat]);
  const home = useCallback(() => { if (engine) goHome(engine); }, [engine]);
  const isNew = useRef(true);
  useLayoutEffect(() => { if (engine) showPlaces(engine, places?.map(({ lon, lat }) => project(lon, lat)) ?? null, isNew.current ? 0 : 0.6); isNew.current = !engine; }, [engine, places]);
  useEffect(() => (engine ? () => showPlaces(engine, null, 0) : undefined), [engine]);

  // What the reader points at

  const { shown, pointer, point } = usePointed(engine, box, canMeasure);
  const listed = shown?.byList ? shown.hit : null;
  useEffect(() => engine?.on("hover", (hit) => useApp.getState().hover(hit && (hit.kind === "region" || (hit.kind === "storage" && isRegion(hit.id))) ? hit.id : null)), [engine]);
  useEffect(() => () => useApp.getState().hover(null), []);
  useEffect(() => (onPoint ? engine?.on("hover", onPoint) : undefined), [engine, onPoint]);
  useEffect(() => { inputs?.set({ pointed: listed ?? lit ?? (hoverRegion ? { kind: "region", id: hoverRegion } : null) }); }, [inputs, listed, lit, hoverRegion]);

  // What the reader chose. A pinned thing keeps its card open; for others the panel at the right has the facts.

  const [picked, setPicked] = useState<{ hit: Hit; isPinned: boolean } | null>(null), pin = picked?.isPinned ? picked.hit : null;
  useEffect(() => { inputs?.set({ selected: refinery ? { kind: "refinery", id: refinery } : picked && { kind: picked.hit.kind, id: picked.hit.id } }); }, [inputs, refinery, picked]);
  useEffect(() => { if (!context) setPicked((old) => (old && !old.isPinned ? null : old)); }, [context]);
  useEffect(() => setPicked(null), [product]);
  useEscape(!!pin, () => setPicked(null));

  /** Until this moment the map flies to a place that the reader searched for, and nothing else may steer it. */
  const landing = useRef(0), drawn = inputs?.get("refineries")?.refineries;
  useEffect(() => {
    const plant = refinery && drawn?.find((r) => r.id === refinery);
    if (!engine || !plant || !size.width || performance.now() < landing.current) return;
    // The panel at the right takes its room first.
    const timer = window.setTimeout(() => bringIn(engine, project(plant.lon, plant.lat)), 90);
    return () => clearTimeout(timer);
  }, [engine, refinery, drawn, size]);

  const act = useCallback((hit: Hit | null) => {
    if (!engine || !inputs) return;
    point(null);
    if (!hit) return setPicked(null);
    if (onSelect?.(hit) === true) return;
    const { kind, id } = hit, app = useApp.getState();
    if (kind === "refinery" && isCentre(id)) {
      const centre = centreOf(inputs.get("refineries")?.refineries ?? [], id), { bearing, pitch } = engine.camera.view;
      setPicked(null);
      return centre ? engine.flyTo(engine.camera.fit(centre.box, { bearing, pitch })) : undefined;
    }
    if (kind === "refinery") { setPicked(null); return app.selectRefinery(id); }
    if (kind === "region" || (kind === "storage" && isRegion(id))) {
      const shown = inputs.get("measure")?.regions, wide = around(id), isWide = kind === "region" && canMeasure && shown && wide && !shown[id] && shown[wide];
      setPicked(null);
      return app.selectRegion(isWide ? wide : id);
    }
    if (kind === "alert" && HAS_SIGNALS) return app.open("signals", { region: inputs.get("alerts")?.find((a) => a.id === id)?.region, params: { tab: "anomalies", alert: id } });
    if (kind === "flow") {
      const ref = engine.card(hit)?.ref, edge = inputs.get("network")?.edges.find((e) => e.id === id), sum = edge && !ref ? sumOf(edge) : null;
      if (ref || sum) {
        if (ref) app.explain(ref); else app.explainCalculation(sum!);
        return setPicked({ hit, isPinned: false });
      }
    }
    setPicked({ hit, isPinned: true });
    bringIn(engine, [hit.x, hit.y]);
  }, [engine, inputs, onSelect, point, canMeasure]);
  const latest = useRef(act);
  useEffect(() => { latest.current = act; });
  useEffect(() => engine?.on("click", (hit) => latest.current(hit)), [engine]);

  /** Show one sign from a list: turn its layer on, bring it into the picture and open its card. */
  const signOf = (layer: "alerts" | "events" | "weather", id: string) => engine?.get<SignLayer>(layer)?.hit(id) ?? null;
  const showSign = (layer: "alerts" | "events" | "weather", id: string) => {
    const hit = signOf(layer, id);
    if (!isOn(switches, layer)) setSwitches({ ...switches, [layer]: true });
    if (!engine || !hit) return;
    point(null);
    setPicked({ hit, isPinned: true });
    bringIn(engine, [hit.x, hit.y]);
  };

  const arrival = useRef(0);
  useEffect(() => () => clearInterval(arrival.current), []);
  const go = ({ at, scale = 4, box: area, region: code, kind, id }: Place) => {
    if (!engine) return;
    clearInterval(arrival.current);
    const { bearing, pitch } = engine.camera.view, whole = area && engine.camera.fit(area, { bearing, pitch }), middle = whole && whole.scale > NEAREST && ([(area[0] + area[2]) / 2, (area[1] + area[3]) / 2] as const);
    const target = middle ? centred(engine, [...middle], NEAREST) : whole ?? (at && centred(engine, at, scale));
    if (!target) return;
    engine.flyTo(target);
    if (code) return useApp.getState().selectRegion(code);
    if (!kind) return;
    const layer = OWN_LAYER[kind];
    if (layer && !isOn(switches, layer)) setSwitches({ ...switches, [layer]: true });
    landing.current = performance.now() + 2600;
    if (kind === "refinery" && id) return useApp.getState().selectRefinery(id);
    // The files of ports and terminals load when the map first comes near them, so look a few times after the landing.
    let tries = 40;
    arrival.current = window.setInterval(() => {
      const { view } = engine.camera, isThere = Math.abs(view.scale / target.scale! - 1) < 0.02 && Math.hypot(view.x - target.x!, view.y - target.y!) * target.scale! < 6;
      const found = isThere ? nearest(engine.list(), kind, at ?? [view.x, view.y], id) : null;
      if (found) latest.current(found);
      if (found || --tries <= 0) clearInterval(arrival.current);
    }, 400);
  };
  // Somebody chose a place in the search box at the top. The map leaves for it once there is land to see.
  const errand = useErrand((e) => e.place), travel = useRef(go);
  useEffect(() => { travel.current = go; });
  useEffect(() => {
    if (!errand || preset !== "full" || status !== "ready" || !size.width) return;
    useErrand.setState({ place: null });
    travel.current(errand);
  }, [errand, preset, status, size]);

  // Lists and words

  const isPlaying = useClock((c) => c.playing), week = useClock((c) => (c.week === null ? null : Math.floor(c.week)));
  const list = useInView(engine, tools && status === "ready", mode, complete, switches, data.network, data.gauges, data.playback, isPlaying ? null : data.measure, padding);
  const cardFor = (hit: Hit): Card | null => (hit.kind === "region" ? regionCard(hit.id, data, week, canMeasure, typeof given === "object" ? given : null) : (engine?.card(hit) ?? null));
  const tip = shown && (!pin || shown.hit.id !== pin.id) ? cardFor(shown.hit) : null, pinned = pin && cardFor(pin);
  const hint = (hit: Hit, { action, ref }: Card): string | undefined => {
    // A screen that takes the clicks over says itself what one does.
    if (onSelect) return hit.kind === "area" && action ? `Click: ${inSentence(action)}` : undefined;
    if (isRegion(hit.id)) return hit.id === region && context?.kind === "region" ? undefined : `Click: figures for ${REGIONS[hit.id].name}`;
    if (hit.kind === "flow") return ref ? "Click: where this figure comes from" : "Click: the parts of this figure";
    return action ? `Click: ${inSentence(action)}` : "Click: keep these facts open";
  };

  const empty = useMemo(() => {
    const out: Partial<Record<LayerId, string>> = {}, here = new Set(list.map((l) => l.hit.layer)), gap = data.gaps[0];
    if (!data.impact) out.scenario = data.resting || isOwn ? "It starts from the latest data, so the past has none." : "None is active.";
    if (data.storms && !data.storms.length) out.storms = "None in this season up to the date on screen.";
    if (data.missing) out.measure = data.missing.why;
    if (data.hubs && !data.hubs.hubs.length) out.hubs = "No hub is known for this product.";
    else if (data.hubs && !data.hubs.period) out.hubs = data.hubs.missing?.text ?? "EIA publishes no spot price for this product.";
    if (!data.network && gap) out.flows = out.trade = out.tankers = gap;
    if (!data.gauges && gap) out.storage = gap;
    if (isOwn) out.events = out.alerts = out.weather = "This screen tells its own events.";
    else {
      if (!now.isLive) out.weather = "Alerts are live, so a past date has none.";
      else if (now.weather && !now.weather.marks.length) out.weather = now.weather.available ? "No alert is in effect." : now.weather.reason ?? "The service does not answer.";
      if (now.events && !now.events.events.some(isPlaced)) out.events = now.events.events.length ? "None of them has a place on this map." : "The library has none for these days.";
      if (now.alerts && !now.alerts.some((a) => a.product === product && isRegion(a.region))) out.alerts = "No region has one for this product.";
    }
    const isFar = !!engine && engine.camera.view.scale < 1;
    if (list.length) for (const id of ["waterways", "pipelines", "basins", "platforms", "ports", "terminals", "rail", "biofuels", "refineries"] as const) if (!here.has(id)) out[id] = isFar ? "zoom in" : "none here";
    return out;
  }, [engine, list, data.impact, data.resting, data.storms, data.hubs, data.missing?.why, data.network, data.gauges, data.gaps, now.isLive, now.events, now.weather, now.alerts, product, isOwn]);
  const dates = useMemo(() => {
    const { playback } = data, turned = isOwn && playback && week !== null ? { flows: playback.months[playback.month_of_week[week] ?? -1], stocks: playback.dates[week] } : null;
    const moved = isOwn ? turned?.flows : data.network?.period, stored = isOwn ? turned?.stocks : data.gauges?.period, flows = moved && month(moved), stocks = stored && day(stored), out: Partial<Record<LayerId, string>> = {};
    if (flows) out.flows = out.trade = flows;
    if (stocks) out.storage = stocks;
    if (data.measure?.period) out.measure = period(data.measure.period, MEASURES[data.measure.id].freq);
    if (data.hubs?.period) out.hubs = day(data.hubs.period);
    if (now.events) out.events = day(now.events.end);
    if (now.weather) out.weather = "live";
    if (now.alerts?.[0]) out.alerts = day(now.alerts[0].at);
    return out;
  }, [isOwn, week, data.playback, data.network, data.gauges, data.measure, data.hubs, now.events, now.weather, now.alerts]);

  const show = (next: "layers" | "list" | "watch") => useMapMemory.setState({ panel: panel === next ? null : next });
  useShortcut("l", panel === "layers" ? "Close the layers of the map" : "Choose the layers of the map", () => show("layers"), tools);
  const hasMap = !tools && !look.own && WORKSPACES.some((w) => w.id === "map");

  if (status === "none" || status === "lost" || status === "failed") {
    return <section className={s.stage} style={{ height }} aria-label="Map"><NoPicture status={status} hasFigures={!look.plain && look.layers?.storage !== false}>{corner}{foot}</NoPicture></section>;
  }
  return (
    <section className={s.stage} style={{ height, "--foot": `${covered}px` } as CSSProperties} aria-label="Map" aria-busy={status === "loading" || !complete || undefined}>
      <div ref={frame} className={s.frame}>
        <div className={s.top}>
          {!look.plain && <ModeBar mode={mode} onChange={setMode} compact={isSmall || size.width < 900} />}
          {tools && (
            <div className={s.toggles}>
              <button type="button" aria-expanded={panel === "layers"} data-tip="Choose what the map shows (L)" onClick={() => show("layers")}>Layers</button>
              <button type="button" aria-expanded={panel === "list"} data-tip="Everything in view, as a list" onClick={() => show("list")}>In view</button>
              <button type="button" aria-expanded={panel === "watch"} data-tip="The figures you follow" onClick={() => show("watch")}>Watchlist</button>
            </div>
          )}
          {/* It hangs below the buttons, and stands here so that the Tab key goes from a button into its list. */}
          {engine && open && (
            <aside className={s.panel} aria-label={open === "layers" ? "Layers" : open === "watch" ? "Watchlist" : "In view"}>
              {open === "watch" ? <WatchPanel /> : open === "layers" ? <LayerPanel mode={mode} measure={data.measure?.id ?? null} switches={switches} isChanged={isChanged} onSwitch={setSwitches} empty={empty} dates={dates} /> : <InView engine={engine} list={list} measure={canMeasure ? data.measure : null} onPoint={point} onPick={act} />}
            </aside>
          )}
          {tools && canMeasure && given === undefined && <div className={s.measure}><MeasureSelect value={chosen} product={product} regions={data.regions} more={data.more} only={measures} onChange={setMeasure} /></div>}
          <span className={s.space} />
          {tools && <PlaceSearch plants={inputs?.get("refineries") ?? null} onGo={go} />}
          {hasMap && !look.tools && !look.plain && (!size.width || size.width >= PHONE) && <div className={s.toggles}><button type="button" onClick={() => useApp.getState().open("map")}>Open the map</button></div>}
          {corner}
        </div>
        <div ref={picture} className={s.picture} />
        {status === "loading" && <p className={s.loading} role="status">Loading the map</p>}
        {engine && !isSmall && <div className={s.right} style={hasBar ? undefined : { top: 8 }}><ViewButtons engine={engine} onHome={home} keys isStatic={look.plain} /></div>}
        <div className={s.bottom}>
          <Notices troubles={[...data.troubles, ...now.troubles]} isSlow={slow && mode === "hex"} onTerminal={() => setMode("terminal")} />
          {engine && tools && (legend
            ? <Legend ref={legendBox} engine={engine} mode={mode} data={data} list={list} switches={switches} isNarrow={size.width < NARROW} onClose={() => useMapMemory.setState({ legend: false })}><Sources /></Legend>
            : <div className={s.corner}><Button quiet small onClick={() => useMapMemory.setState({ legend: true })}>Legend</Button><Sources /></div>)}
          {engine && hasLine && <Conditions ref={legendBox} mode={mode} now={now} data={data} switches={switches} onSwitch={setSwitches} hitOf={signOf} onPoint={point} onPick={showSign} />}
        </div>
        {engine && pin && pinned && (
          <Pin engine={engine} hit={pin} isSolid={mode === "hex"} card={pinned} onClose={() => setPicked(null)}>
            {(pinned.ref || pinned.link) && (
              <div>
                {pinned.ref && <TextButton onClick={() => useApp.getState().explain(pinned.ref!)}>Where this figure comes from</TextButton>}
                {pinned.link && <a href={pinned.link.url} target="_blank" rel="noreferrer">{pinned.link.name}</a>}
              </div>
            )}
          </Pin>
        )}
        {engine && shown && tip && <Tip engine={engine} hit={shown.hit} isSolid={mode === "hex"} card={tip} hint={shown.byList ? undefined : hint(shown.hit, tip)} pointer={shown.byList ? null : pointer} />}
      </div>
      {look.time && !isSmall && <TimeBar data={data.playback} regions={data.regions} gap={data.playback ? undefined : data.gaps[0]}>{foot}</TimeBar>}
    </section>
  );
}
