import type { LayerFactory } from "../scene";
import { SignLayer } from "./layer";
import { alertSigns, eventSigns, weatherSigns } from "./model";

/** What is out of the ordinary: weather alerts, figures that are unusual for the time of year, and documented events. */
export const createConditions: LayerFactory = (context) => [
  new SignLayer(context, "weather", "weather", ["weather"], (inputs) => { const now = inputs.get("weather"); return now ? weatherSigns(now) : []; }),
  new SignLayer(context, "alerts", "alert", ["alerts", "product"], (inputs) => alertSigns(inputs.get("alerts") ?? [], inputs.get("product"))),
  new SignLayer(context, "events", "event", ["events"], (inputs) => { const now = inputs.get("events"); return now ? eventSigns(now) : []; }),
];
