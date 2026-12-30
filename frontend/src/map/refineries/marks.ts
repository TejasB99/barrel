import { Object3D } from "three";
import { FROM } from "../engine/detail";
import { shared } from "../engine/shading";
import { Symbols, type MapSymbol } from "../engine/symbols";
import type { Frame, Ground } from "../engine/types";
import type { PlantReport, Reports } from "./reports";
import type { Thing } from "./stands";

/** Pixels across a circle for 1,000 b/d of capacity, at a scale of 1. Area follows capacity at every scale. */
const WIDE = 0.86;
/** A plant without crude distillation has no area of its own. It gets the smallest circle. */
const LEAST = 4.5;
const INK = "#cfd6da";
const sizeOf = ({ capacity }: Thing) => Math.max(WIDE * Math.sqrt(capacity / 1000), LEAST);
/** A little larger as the reader comes closer. In Fundamentals the regions are the picture, so the circles stay small. */
const zoomOf = ({ scale, mix }: Frame) => Math.min(1.5, Math.max(0.74, 0.74 + 0.3 * Math.log2(scale / 0.36))) * (1 - 0.5 * mix.fundamentals);

/** Shape and colour of a state that somebody reported, as `docs/DESIGN.md` sets them. The state of most plants is unknown, and they have no such mark. */
export const STATE_MARKS = {
  normal: { shape: "disc", fill: "#4fa36b", size: 7 },
  partial: { shape: "disc", fill: "#e0a33a", level: 0.5, size: 9 },
  shutdown: { shape: "cross", fill: "#d4605a", width: 2, size: 9 },
} as const satisfies Record<PlantReport["state"], Partial<MapSymbol>>;

/** The circles of the flat modes. The largest have the lowest numbers, so small ones lie on top. */
export class FlatMarks {
  /** Add this to the layer's object. It is no `Group`: three.js would then draw it in an order of its own, under the land. */
  readonly object = new Object3D();
  private readonly symbols: Symbols;
  /** Marks of reported states, in the middle of their circles. */
  private readonly states: Symbols;
  /** Position of each thing among the circles, and the other way round. */
  private readonly rank: number[] = [];
  private readonly order: number[];
  private isRaised = false;

  constructor(private readonly things: readonly Thing[], private readonly grounds: readonly Ground[]) {
    this.order = things.map((_, i) => i).sort((a, b) => things[b]!.capacity - things[a]!.capacity || a - b);
    this.symbols = new Symbols(things.length, { casing: 1.6 });
    this.states = new Symbols(things.length, { casing: 1.6, order: 1 });
    this.object.add(this.symbols.object, this.states.object);
    this.order.forEach((i, k) => {
      const { x, y, members, from } = things[i]!;
      this.rank[i] = k;
      this.symbols.set(k, {
        shape: "disc", x, y, ground: grounds[i]!, size: sizeOf(things[i]!), fill: INK, fillOpacity: 0.2, outline: INK, width: 1.2,
        ...(from > 0 && { from }), ...(members.length > 1 && { to: FROM.largeRefineries * 1.12 }),
      });
    });
  }

  /** `idle` is the share of capacity that does not run: it opens the ring. */
  set(i: number, state: { idle: number; highlight: number; alarm: number }) {
    this.symbols.set(this.rank[i]!, { gap: Math.min(state.idle, 1), highlight: state.highlight, alarm: state.alarm });
  }

  /** Mark the plants whose state somebody reported. */
  report(reports: Reports) {
    this.states.count = 0;
    this.things.forEach(({ id, x, y, from, members }, i) => {
      const report = members.length === 1 && reports.get(id);
      if (report) this.states.set(this.states.count, { ...STATE_MARKS[report.state], x, y, ground: this.grounds[i]!, ...(from > 0 && { from }) });
    });
  }

  update(frame: Frame, shown: number, heightAt?: (x: number, y: number, frame: Frame) => number): boolean {
    const { fundamentals } = frame.mix, relief = Math.max(shared.uRelief.value, 1e-3);
    // In Fundamentals the regions rise, and the marks with them.
    if (heightAt && (fundamentals > 0 || this.isRaised)) {
      this.isRaised = fundamentals > 0;
      this.order.forEach((i, k) => {
        const { x, y } = this.things[i]!, z = heightAt(x, y, frame) / relief;
        this.symbols.set(k, { ground: this.isRaised ? { z0: z, z1: z } : this.grounds[i]! });
      });
    }
    this.states.update(frame, shown * (1 - fundamentals));
    return this.symbols.update(frame, shown * (1 - 0.35 * fundamentals), zoomOf(frame));
  }

  /** Pixels from the middle of a circle to its edge, now. */
  radiusOf(i: number, frame: Frame): number { return (sizeOf(this.things[i]!) * zoomOf(frame)) / 2; }

  pick(px: number, py: number, frame: Frame): { thing: number; distance: number } | null {
    const found = this.symbols.pick(px, py, frame);
    return found && { thing: this.order[found.index]!, distance: found.distance };
  }

  dispose() {
    this.symbols.dispose();
    this.states.dispose();
  }
}
