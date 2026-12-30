import type { MapEngine } from "../engine/engine";
import { PRIORITY } from "../engine/labels";
import { Symbols } from "../engine/symbols";
import type { Frame, Label } from "../engine/types";
import type { RefineryLayer } from "../refineries/layer";

/** Pixels: the mark, its height over a miniature, the room it leaves round a circle, half its width with the dark edge, and what a plant without a name covers. */
const SIZE = 9, OVER = 9, ROUND = 3, EDGE = 7, UNNAMED = [6, 12, 4] as const;
const NOTHING: readonly Label[] = [];
/** A refining centre counts as near when this share of its capacity is. */
const MOST = 0.5;

/**
 * A small open circle for every refinery near the storm track that the reader chose: over its miniature in Hex World, round
 * its circle on the flat maps. Where plants crowd, their miniatures stand beside their real places, so the marks go where
 * the refinery layer draws them.
 */
export class NearbyMarks {
  private readonly marks: Symbols;
  private plants: ReadonlySet<string> = new Set();
  /** Number of each plant and centre that counts as near, by id. Null until the refinery layer has them. */
  private near: ReadonlyMap<string, number> | null = null;
  /** The refinery layer makes a new list whenever its view or its facts change. */
  private seen: readonly Label[] | null = null;
  /** Labels without words that keep the names of plants off the marks. */
  rooms = NOTHING;

  constructor(private readonly engine: Pick<MapEngine, "get">, private readonly color: string, most = 160) {
    this.marks = new Symbols(most, { casing: 2.2, order: 2 });
  }

  /** Add this to the layer's own group, not to one inside it: three.js would then draw the marks before the flat ground, which hides them. */
  get object() { return this.marks.object; }

  /** Choose the refineries to mark, by id. An empty list removes all marks. */
  choose(plants: Iterable<string>) {
    this.plants = new Set(plants);
    this.near = this.seen = null;
  }

  update(frame: Frame, shown: number) {
    const layer = this.engine.get<RefineryLayer>("refineries"), stands = layer?.stands, visible = shown * frame.shown("refineries");
    if (!this.plants.size || !stands || visible < 0.004) { this.marks.object.visible = false; this.rooms = NOTHING; this.seen = null; return; }
    const names = layer!.labels();
    if (names !== this.seen) {
      this.seen = names;
      this.near ??= new Map(stands.things.flatMap(({ id, members }, i) => (shareOf(members, this.plants) >= MOST ? [[id, i] as const] : [])));
      const isFlat = frame.mix.hex < 0.5, covers = new Map(names.map((label) => [label.id, label.covers])), rooms: Label[] = [];
      let k = 0;
      for (const { hit: { id, x, y } } of layer!.list(frame)) {
        const i = this.near.get(id);
        if (i === undefined || k === this.marks.capacity) continue;
        const [side, up] = covers.get(id) ?? UNNAMED;
        this.marks.set(k++, { shape: "ring", outline: this.color, width: 1.7, x, y, ground: stands.at(i, frame.scale), size: isFlat ? 2 * (side + ROUND) : SIZE, shift: [0, isFlat ? 0 : up + OVER] });
        // Just below the names of plants in rank: high enough for all of them to keep clear of it.
        const round = side + ROUND + 2;
        rooms.push({ id: `near ${id}`, kind: "note", text: "", x, y, priority: PRIORITY.asset - 1, covers: isFlat ? [round, round, round] : [EDGE, up + OVER + EDGE, 1] });
      }
      this.marks.count = k;
      this.rooms = rooms;
    }
    this.marks.update(frame, visible);
  }

  dispose() { this.marks.dispose(); }
}

/** Share of the capacity of some plants that belongs to the chosen ones. Plants that distil no crude oil count a little, so none gets lost. */
function shareOf(plants: readonly { id: string; capacity_bcd: number }[], chosen: ReadonlySet<string>): number {
  const sum = (list: typeof plants) => list.reduce((all, p) => all + Math.max(p.capacity_bcd, 1), 0);
  return sum(plants.filter((p) => chosen.has(p.id))) / sum(plants);
}
