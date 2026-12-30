import type { Object3D } from "three";
import type { MapCamera, View } from "./camera";
import type { XY } from "./geo";

/** The four looks of one map. Changing the mode never moves the camera or changes shared state. */
export type MapMode = "hex" | "terminal" | "fundamentals" | "flows";
export const MAP_MODES: readonly MapMode[] = ["hex", "terminal", "fundamentals", "flows"];

/**
 * Where a drawn thing comes from. Every flow, ship and tank level carries one of these, and each has its own line
 * style, so nobody can mistake a drawing for a measurement.
 *  - observed: a figure a public source reported.
 *  - estimated: our model worked it out from reported figures.
 *  - illustrative: drawn to help the reader; no source reports it at that place or time.
 */
export type Evidence = "observed" | "estimated" | "illustrative";

export type Quality = "high" | "medium" | "low";

/** Everything a layer needs to draw one frame. The engine reuses the object: do not keep it. */
export interface Frame {
  /** Seconds. Stops when animation is off, paused or frozen for a screenshot. */
  time: number;
  dt: number;
  view: Readonly<View>;
  camera: MapCamera;
  /** Pixels per km at the centre. All detail rules use this one number. */
  scale: number;
  /** Ground box in view, in km, with a margin. */
  bounds: readonly [number, number, number, number];
  /** 0 = large hexagons (level 0), 1 = small hexagons (level 1). Moves between them in a third of a second. */
  detail: number;
  mode: MapMode;
  /** Weight of each mode. The four add up to 1 and cross-fade when the mode changes. */
  mix: Readonly<Record<MapMode, number>>;
  /** How visible a layer is now, 0 to 1: its switch times its weight in the current mix of modes. */
  shown: (layer: string) => number;
  quality: Quality;
  /** False when the reader asked for less motion or paused the map. */
  animate: boolean;
  /** True while the camera moves: skip work that nobody can see. */
  moving: boolean;
}

export interface Layer {
  readonly id: string;
  /** Added to the scene once. Set `visible = false` when `frame.shown(id)` is 0. */
  readonly object?: Object3D;
  /**
   * Called before every frame. Return true only while something in view moves: that keeps the map drawing.
   * A still map must cost nothing.
   */
  update(frame: Frame): boolean | void;
  /** True while the layer must be updated although it is switched off, because another layer draws what this one told it. */
  isNeeded?(frame: Frame): boolean;
  /** Names to write. The engine places them by priority and hides those that collide. */
  labels?(frame: Frame): readonly Label[];
  /** What is under a pixel, if anything. Compare projected positions; never read pixels back from the graphics chip. */
  pick?(px: number, py: number, frame: Frame): Hit | null;
  /** Facts about a thing this layer drew, for the tooltip. */
  card?(hit: Pick<Hit, "kind" | "id">): Card | null;
  /** The course of a line, in km on the map plane, so that a box of facts can keep clear of it. */
  path?(id: string): readonly (readonly XY[])[];
  /** The assets in view, for the "In view" list that keyboard and screen-reader users read. */
  list?(frame: Frame): readonly Listed[];
  dispose(): void;
}

export type HitKind =
  | "refinery" | "storage" | "port" | "terminal" | "rail" | "platform" | "basin" | "pipeline" | "flow" | "plant" | "storm" | "region" | "area" | "event" | "weather" | "alert" | "hub" | "waterway";

export interface Hit {
  kind: HitKind;
  layer: string;
  id: string;
  /** Anchor on the ground plane, for the tooltip and for flying there. */
  x: number;
  y: number;
  /** Its real place in km. A miniature can stand beside it, where a larger one covers the ground. */
  real?: readonly [x: number, y: number];
  /** Lower wins when several things overlap: usually the distance in pixels. */
  distance: number;
}

/** What a tooltip says about one thing. Every figure keeps its unit, its period and its source. */
export interface Card {
  title: string;
  subtitle?: string;
  /** Leave it out for a rule: it is no figure, so nobody reported or estimated it. */
  evidence?: Evidence;
  /** A plain warning, for example "Illustrative. Not a real vessel." */
  note?: string;
  rows: { name: string; value: string; detail?: string }[];
  period?: string;
  source?: string;
  /** Lineage reference of the main figure. */
  ref?: string;
  /** What a click opens, in words, for example "Open refinery". Leave it out when a click does nothing. */
  action?: string;
  /** A page of the source itself. The pinned card links to it. */
  link?: { name: string; url: string };
}

export interface Listed {
  hit: Hit;
  name: string;
  /** For example "630,000 b/d". */
  size: string;
  /** Larger comes first. */
  weight: number;
}

/** `part` names something inside a thing, such as a unit of a refinery. */
export type LabelKind = "region" | "state" | "city" | "water" | "asset" | "part" | "value" | "figure" | "flow" | "note";

export interface Label {
  /** Stable, so a label keeps its place while the map moves. */
  id: string;
  kind: LabelKind;
  /** Empty for a thing that has no name, such as a sign. With `covers`, the names around it still keep clear of it. */
  text: string;
  /** Second line in smaller type, for example a capacity. A line break starts a third one, which is quieter still. */
  detail?: string;
  /** A shorter second line for a name with `covers`. It is used where the whole one finds no room beside the thing. */
  short?: string;
  x: number;
  y: number;
  /** Height of the anchor above the ground, in km. The board adds the height of the ground itself. */
  z?: number;
  /** Pixels between the anchor and the text, upwards. */
  lift?: number;
  align?: "center" | "left" | "right";
  /** From the anchor to the nearest edge of the area that this label names, in km. Where that is far, the name may step farther aside. */
  reach?: number;
  /** For the name of an area: how large it is set, from 0 for the usual look to 1 for the wide capitals of an atlas. Where that finds no room, the usual look stands in. */
  spread?: number;
  /** Extra pixels between the anchor and the text of a label with `align` left or right, for a wide thing with its text beside it. */
  away?: number;
  /**
   * Pixels that the thing itself covers around the anchor: to each side, up and down. Other names keep clear of it, and
   * only one of a higher band of `PRIORITY` may lie there when it has no other spot. An "asset" with this and without
   * `lift` gets its name around the thing: below it, beside it or above it, or a little farther out on a hairline.
   */
  covers?: readonly [side: number, up: number, down: number];
  /** Higher is placed first. */
  priority: number;
  /** Scale range, in pixels per km, in which the label may appear. */
  from?: number;
  to?: number;
  /** Colour of a small mark before the text, for example the product colour. */
  mark?: string;
  /** Direction of the text on the map in degrees, anticlockwise from east, for a name along a river. Level without it. */
  along?: number;
  /** The point on the map plane that the label is about, when it stands beside it. A hairline joins the two. */
  leader?: readonly [x: number, y: number];
  /** Set on a small dark plate instead of a halo: for figures on coloured ground. `mark` is then a bar at its left edge. */
  chip?: boolean;
  /** Selected or hovered: always placed and drawn brighter. */
  strong?: boolean;
}

/** Ground height in km at both levels of detail. Draw at `z0 + (z1 - z0) * detail`. */
export interface Ground { z0: number; z1: number }

export interface EngineEvents {
  view: View;
  hover: Hit | null;
  click: Hit | null;
  mode: MapMode;
  /** The first complete picture is on screen. */
  ready: undefined;
  /** Frames stay slow although the picture quality is already at its lowest. */
  slow: undefined;
}
