import { useRef, useState, type ReactNode, type Ref } from "react";
import { SNAPSHOT } from "@/api/snapshot";
import { WORKSPACES } from "@/app/registry";
import { useApp } from "@/app/store";
import { titleOf, useVocab } from "@/app/meta";
import { Checkbox, ClassTag, Popover, TextButton, day, inSentence, moment, month, num, period as periodOf } from "@/ui";
import type { Conditions as Now } from "../conditions/data";
import { alertCount, alertName, isPlaced, type MapEvent, type OpenAlert } from "../conditions/model";
import type { MapData } from "../data";
import type { LayerId } from "../engine/layers";
import type { Hit, MapMode } from "../engine/types";
import { REGIONS, isRegion } from "../flat/regions";
import { MEASURES } from "../measures";
import { FLOW } from "../palette";
import { liquidOf } from "../storage/liquids";
import { isOn, type Switches } from "./address";
import s from "./conditions.module.css";
import { AlertSign, EventSign, WeatherSign } from "./signs";

type SignId = Extract<LayerId, "alerts" | "events" | "weather">;

interface Props {
  mode: MapMode;
  now: Now;
  data: MapData;
  switches: Switches;
  onSwitch: (switches: Switches) => void;
  /** The place of one sign on the map, or null when it has none. */
  hitOf: (layer: SignId, id: string) => Hit | null;
  onPoint: (hit: Hit | null) => void;
  /** Turn the layer on, go to the sign and open its card. */
  onPick: (layer: SignId, id: string) => void;
  ref?: Ref<HTMLElement>;
}

const has = (id: string) => WORKSPACES.some((w) => w.id === id);
const many = (n: number, one: string, more = `${one}s`) => `${num(n, "", 0)} ${n === 1 ? one : more}`;

/**
 * One line at the foot of a map that has no room for the layer panel and the legend: what is out of the ordinary, and what
 * the tanks, the colours and the ribbons of the mode mean. Each part opens the full list, with the date and the source of
 * everything in it.
 */
export function Conditions({ mode, now, data, switches, onSwitch, hitOf, onPoint, onPick, ref }: Props) {
  const product = useApp((a) => a.product), vocab = useVocab(), made = vocab.product(product), name = made ? inSentence(titleOf(made)) : "this product";
  const { alerts, events, weather } = now, here = alerts?.filter((a) => a.product === product), others = alerts?.filter((a) => a.product !== product) ?? [], states = new Set(weather?.marks.map((m) => m.state)).size;
  const switchOf = (id: SignId, words: ReactNode) => <Checkbox checked={isOn(switches, id)} onChange={(on) => onSwitch({ ...switches, [id]: on })}>{words}</Checkbox>;
  const stocks = mode === "hex" && data.gauges?.gauges.some((g) => typeof g.stock?.value === "number") ? data.gauges.period : undefined, moved = mode === "fundamentals" ? undefined : data.network?.period, shade = mode === "terminal" || mode === "fundamentals" ? data.measure : null;
  return (
    <footer ref={ref} className={s.line} role="group" aria-label="What is out of the ordinary, and what the map shows">
      {here && (
        <Part sign={<AlertSign />} text={alertCount(here, name)} isOn={isOn(switches, "alerts")} label="Unusual figures">
          {(close) => (
            <>
              <header><h3>Unusual figures</h3>{here.some((a) => isRegion(a.region)) && switchOf("alerts", "Show on the map")}</header>
              {here.length ? <ul>{here.map((a) => <AlertLine key={a.id} alert={a} hit={hitOf("alerts", a.id)} onPoint={onPoint} />)}</ul> : <p>Every weekly {name} figure is inside its usual range for the time of year.</p>}
              {others.length > 0 && <><h4>Other products</h4><ul>{others.map((a) => <AlertLine key={a.id} alert={a} hit={null} onPoint={onPoint} />)}</ul></>}
              <p className={s.foot}>An alert starts when a weekly figure is far outside its usual range, and fades when it is back inside. Source: EIA{alerts![0] && `, week to ${day(alerts![0].at)}`}. {has("signals") && <TextButton onClick={() => { close(); useApp.getState().open("signals", { params: { tab: "anomalies" } }); }}>Open all alerts</TextButton>}</p>
            </>
          )}
        </Part>
      )}
      {events && (
        <Part sign={<EventSign />} text={events.events.length ? many(events.events.length, "event") : "No events"} isOn={isOn(switches, "events")} label="Disruptions and events">
          {(close) => (
            <>
              <header><h3>Disruptions and events</h3>{events.events.some(isPlaced) && switchOf("events", "Show on the map")}</header>
              {events.events.length ? <ul>{events.events.map((e) => <EventLine key={e.id} event={e} hit={hitOf("events", e.id)} onPoint={onPoint} onPick={() => { close(); onPick("events", e.id); }} />)}</ul> : <p>The library has no event for these days.</p>}
              <p className={s.foot}>{period(events.start, events.end)}. {events.note}</p>
            </>
          )}
        </Part>
      )}
      {weather && (
        <Part sign={<WeatherSign />} text={!weather.available ? (SNAPSHOT ? "Weather alerts not on this site" : "Weather alerts unknown") : states ? `Weather alerts in ${many(states, "state")}` : "No weather alerts"} isOn={isOn(switches, "weather")} label="Weather alerts">
          {(close) => (
            <>
              <header><h3>Weather alerts</h3>{weather.marks.length > 0 && switchOf("weather", "Show on the map")}</header>
              {!weather.available ? <p>{weather.reason} That does not mean that there are no alerts.</p> : !weather.marks.length ? <p>No alert is in effect that could disturb supply, demand or shipping.</p> : (
                <table>
                  <thead><tr><th>State</th><th>Most serious</th><th>Alerts</th><th>Last one ends</th></tr></thead>
                  <tbody>
                    {weather.marks.map((w) => (
                      <tr key={w.id} onPointerEnter={() => onPoint(hitOf("weather", w.id))} onPointerLeave={() => onPoint(null)}>
                        <td>{w.state_name}</td><td><TextButton onClick={() => { close(); onPick("weather", w.id); }}>{w.name}</TextButton></td><td>{w.count}</td><td>{w.ends_at ? moment(w.ends_at) : "open"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {weather.at_sea.length > 0 && <p className={s.foot}>At sea: {weather.at_sea.map((x) => `${x.name}, ${x.waters} (${x.count})`).join("; ")}.</p>}
              <p className={s.foot}>{weather.note} Source: <a href={weather.source_url} target="_blank" rel="noreferrer">{weather.source}</a>{weather.retrieved_at && `, read ${moment(weather.retrieved_at)}`}{weather.stale && ". The service does not answer now, so this is the last copy"}.</p>
            </>
          )}
        </Part>
      )}
      <span className={s.space} />
      {data.impact && <span className={s.scenario} data-tip="The map writes the figures of the scenario beside the reported ones. Everything else on it is as reported."><ClassTag of="SCENARIO" />{data.impact.name}{data.scenarioDate && `, stocks on ${day(data.scenarioDate)}`}</span>}
      {stocks && (
        <span className={s.key} data-tip={`The bottom of the glass is the lowest week of ten years and the top is the highest. The pale line is the five-year average. ${day(stocks)}`}>
          <svg width={12} height={14} viewBox="0 0 12 14" aria-hidden="true"><rect x={2} y={1} width={8} height={12} fill="#11171b" stroke="#8b979e" strokeWidth={0.8} /><rect x={2.5} y={7} width={7} height={5.6} fill={liquidOf(product)} /><path d="M1 5h10" stroke="#eef3f5" strokeWidth={1.2} /></svg>
          <span>Stocks in their ten-year range<span className={s.more}>, line: five-year average, {day(stocks)}</span></span>
        </span>
      )}
      {shade && (
        <span className={s.key} data-tip={`${shade.scale.ends[0]} at the left, ${shade.scale.ends[1]} at the right. A region without a figure is hatched.`}>
          <svg width={shade.scale.colours.length * 9} height={8} aria-hidden="true">{shade.scale.colours.map((c, i) => <rect key={i} x={i * 9} width={8} height={8} fill={c} />)}</svg>
          {shade.title}{shade.period && `, ${periodOf(shade.period, MEASURES[shade.id].freq)}`}
        </span>
      )}
      {moved && <span className={s.key}><svg width={20} height={6} aria-hidden="true"><rect width={20} height={6} fill={product === "CRUDE" ? FLOW.crude : FLOW.product} opacity={0.85} /></svg>Movements, {month(moved)}</span>}
    </footer>
  );
}

const period = (start: string, end: string) => (start.slice(0, 7) === end.slice(0, 7) ? `${Number(start.slice(8))} to ${day(end)}` : `${day(start)} to ${day(end)}`);

/** One part of the line. It opens its list above it. */
function Part({ sign, text, isOn: on, label, children }: { sign: ReactNode; text: string; /** Its signs are on the map. */ isOn: boolean; label: string; children: (close: () => void) => ReactNode }) {
  const button = useRef<HTMLButtonElement>(null), [open, setOpen] = useState(false), close = () => setOpen(false);
  return (
    <>
      <button ref={button} type="button" className={s.part} data-off={!on || undefined} aria-expanded={open} aria-haspopup="dialog" data-tip={open ? undefined : `${label}: see the list${on ? "" : ", or show them on the map"}`} onClick={() => setOpen(!open)}>{sign}{text}</button>
      {open && <Popover anchor={button} onClose={close} side="top" align="start" gap={8} label={label} className={s.list}>{children(close)}</Popover>}
    </>
  );
}

function EventLine({ event: e, hit, onPoint, onPick }: { event: MapEvent; hit: Hit | null; onPoint: (hit: Hit | null) => void; onPick: () => void }) {
  return (
    <li onPointerEnter={() => onPoint(hit)} onPointerLeave={() => onPoint(null)}>
      <strong>{e.title}</strong>
      <small>{e.category_name}{e.place && `, ${e.place}`}. {e.when}.</small>
      {e.fact && <p>{day(e.fact.date)}: {e.fact.text} <a href={e.fact.url} target="_blank" rel="noreferrer">{e.fact.source}</a></p>}
      {e.note && <p>{e.note}</p>}
      <div>{isPlaced(e) && <TextButton onClick={onPick}>Find it on the map</TextButton>}{has("replay") && <TextButton onClick={() => useApp.getState().open("replay", { params: { event: e.id } })}>Replay these weeks</TextButton>}</div>
    </li>
  );
}

function AlertLine({ alert: a, hit, onPoint }: { alert: OpenAlert; hit: Hit | null; onPoint: (hit: Hit | null) => void }) {
  const vocab = useVocab(), where = isRegion(a.region) ? REGIONS[a.region].name : "United States";
  const name = `${where} ${inSentence(vocab.product(a.product)?.short ?? a.product)}: ${alertName(a).toLowerCase()}`, open = () => useApp.getState().open("signals", { product: a.product, region: a.region, params: { tab: "anomalies", alert: a.id } });
  return (
    <li onPointerEnter={() => onPoint(hit)} onPointerLeave={() => onPoint(null)}>
      <strong>{has("signals") ? <TextButton onClick={open}>{name}</TextButton> : name}</strong>
      <p>{a.headline}</p>
    </li>
  );
}
