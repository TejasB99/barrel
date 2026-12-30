import { EVENT_INK, HIGH_INK, LOW_INK, WEATHER_INK } from "../conditions/model";
import { HUB_INK, QUIET_INK } from "../hubs/model";

/** The signs of `conditions/` and `hubs/` as they look on the map, for the legend and for the line at the foot of a small map. */
export const AlertSign = () => <svg width={22} height={12} viewBox="0 0 22 12" aria-hidden="true"><path d="M5.5 1 10.4 10H.6z" fill={HIGH_INK} /><path d="M16.5 11 11.6 2h9.8z" fill={LOW_INK} /></svg>;
export const EventSign = () => <svg width={12} height={12} viewBox="0 0 12 12" aria-hidden="true"><path d="M6 .6 11.4 6 6 11.4.6 6z" fill={EVENT_INK} /></svg>;
export const WeatherSign = () => <svg width={11} height={12} viewBox="0 0 11 12" aria-hidden="true"><circle cx={5.5} cy={6} r={4.6} fill={WEATHER_INK} /></svg>;
export const HubSign = () => <svg width={21} height={12} viewBox="0 0 21 12" aria-hidden="true"><circle cx={6} cy={6} r={5} fill={HUB_INK} /><circle cx={17} cy={6} r={3.2} fill={QUIET_INK} /></svg>;
