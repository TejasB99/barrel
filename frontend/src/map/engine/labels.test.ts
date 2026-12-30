import { describe, expect, it } from "vitest";
import { isUnclear, isWorthIt, leaves, place, tells, type Box, type Candidate } from "./labels";

const AREA: Box = { x0: 0, y0: 0, x1: 1000, y1: 600 };
const box = (x: number, y: number, w = 80, h = 14): Box => ({ x0: x, y0: y, x1: x + w, y1: y + h });
const label = (id: string, priority: number, ...spots: Box[]): Candidate => ({ id, priority, spots });
const NONE = new Map<string, number>();

/** Numbers that look random and are the same in every run. */
function dice(seed: number) {
  let s = seed;
  return () => ((s = (s * 1103515245 + 12345) % 2147483648) / 2147483648);
}

function crowd(count: number, seed = 7): Candidate[] {
  const roll = dice(seed);
  return Array.from({ length: count }, (_, i) => {
    const x = roll() * 1000, y = roll() * 600, w = 40 + roll() * 80;
    return label(`city ${i}`, Math.round(roll() * 500), box(x + 7, y - 7, w), box(x - 7 - w, y - 7, w), box(x - w / 2, y - 21, w), box(x - w / 2, y + 7, w));
  });
}
const boxesOf = (list: readonly Candidate[], chosen: ReadonlyMap<string, number>) =>
  [...chosen].map(([id, spot]) => list.find((c) => c.id === id)!.spots[spot]!);

describe("place", () => {
  it("never writes one name over another, or outside the area", () => {
    const list = crowd(400), boxes = boxesOf(list, place(list, NONE, AREA));
    expect(boxes.length).toBeGreaterThan(60);
    for (const [i, a] of boxes.entries()) {
      expect(a.x0 >= 0 && a.y0 >= 0 && a.x1 <= 1000 && a.y1 <= 600).toBe(true);
      for (const b of boxes.slice(i + 1)) expect(a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0).toBe(false);
    }
  });

  it("gives the same answer whatever the order of the names", () => {
    const list = crowd(300), sorted = (m: Map<string, number>) => [...m].sort(([a], [b]) => (a < b ? -1 : 1));
    expect(sorted(place([...list].reverse(), NONE, AREA))).toEqual(sorted(place(list, NONE, AREA)));
  });

  it("keeps clear of the panels", () => {
    const panel = { ...AREA, x0: 300 };
    expect(place([label("under the panel", 900, box(250, 100))], NONE, panel).size).toBe(0);
    expect(place([label("beside it", 1, box(301, 100))], NONE, panel).size).toBe(1);
  });

  it("takes the next spot when the best one is taken", () => {
    const chosen = place([label("Houston", 500, box(100, 100)), label("Pasadena", 100, box(110, 104), box(110, 140))], NONE, AREA);
    expect(chosen).toEqual(new Map([["Houston", 0], ["Pasadena", 1]]));
  });

  it("does not move a name that is on screen, even when a better spot becomes free", () => {
    const pasadena = label("Pasadena", 100, box(110, 104), box(110, 140));
    expect(place([pasadena], new Map([["Pasadena", 1]]), AREA).get("Pasadena")).toBe(1);
  });

  it("drops a name on screen rather than letting it jump", () => {
    const list = [label("Houston", 500, box(110, 140)), label("Pasadena", 100, box(110, 104), box(110, 140))];
    expect(place(list, new Map([["Pasadena", 1]]), AREA)).toEqual(new Map([["Houston", 0]]));
  });

  it("does not swap two names for a small difference in importance", () => {
    const a = label("a", 500, box(100, 100)), b = label("b", 530, box(120, 100));
    expect([...place([a, b], NONE, AREA).keys()]).toEqual(["b"]);
    expect([...place([a, b], new Map([["a", 0]]), AREA).keys()]).toEqual(["a"]);
    expect([...place([a, { ...b, priority: 600 }], new Map([["a", 0]]), AREA).keys()]).toEqual(["b"]);
  });

  it("stays the same while the map moves by a pixel at a time", () => {
    const list = crowd(250, 3);
    let shown = place(list, NONE, AREA);
    const first = shown;
    let kept = 0;
    for (let step = 1; step <= 20; step++) {
      const moved = list.map((c) => ({ ...c, spots: c.spots.map(({ x0, y0, x1, y1 }) => ({ x0: x0 + step, y0, x1: x1 + step, y1 })) }));
      const next = place(moved, shown, AREA);
      for (const [id, spot] of next) if (shown.has(id)) expect(spot).toBe(shown.get(id));
      shown = next;
    }
    for (const id of first.keys()) if (shown.has(id)) kept++;
    expect(kept / first.size).toBeGreaterThan(0.9); // The rest left over the right edge.
  });

  it("lets no new name in while the map zooms fast, except the selected one", () => {
    const list = [label("new", 900, box(100, 100)), label("old", 100, box(300, 100)), { ...label("selected", 100, box(500, 100)), strong: true }];
    expect([...place(list, new Map([["old", 0]]), AREA, false).keys()].sort()).toEqual(["old", "selected"]);
  });

  it("always writes the selected name, before everything else", () => {
    const list = [label("big", 999, box(100, 100)), { ...label("selected", 1, box(120, 100)), strong: true }];
    expect([...place(list, new Map([["big", 0]]), AREA).keys()]).toEqual(["selected"]);
  });

  it("writes one name where a refining centre carries the name of its city", () => {
    const city: Candidate = { ...label("city", 599, box(100, 100)), twin: "centre" }, centre = label("centre", 600, box(100, 160));
    expect([...place([city, centre], NONE, AREA).keys()]).toEqual(["centre"]);
    expect([...place([city, centre], new Map([["city", 0]]), AREA).keys()]).toEqual(["centre"]); // Also when the city was there first.
    expect([...place([city, { ...centre, spots: [box(-20, 160)] }], NONE, AREA).keys()]).toEqual(["city"]); // The centre has no room.
  });

  it("writes no name on a thing, except the selected one where nothing else is free", () => {
    const plant: Candidate = { ...label("plant", 500, box(100, 160)), covers: box(100, 100, 80, 50) }, near = label("near", 400, box(120, 110), box(120, 200));
    expect(place([plant, near], NONE, AREA)).toEqual(new Map([["plant", 0], ["near", 1]]));
    const crowded: Candidate = { ...label("selected", 1, box(120, 110)), strong: true };
    expect(place([plant, crowded], NONE, AREA)).toEqual(new Map([["selected", 0], ["plant", 0]]));
    expect(place([plant, { ...crowded, strong: false }], NONE, AREA)).toEqual(new Map([["plant", 0]]));
    // A name that matters more than the thing may lie on it, but takes a clear spot where there is one.
    expect(place([plant, { ...crowded, strong: false, priority: 700 }], NONE, AREA).get("selected")).toBe(0);
    expect(place([plant, { ...near, priority: 700 }], NONE, AREA).get("near")).toBe(1);
    // Within one band no name lies on the next thing, even when its own thing is larger. It goes to another spot, or waits.
    expect(place([plant, { ...crowded, strong: false, priority: 590 }], NONE, AREA)).toEqual(new Map([["plant", 0]]));
    expect(place([plant, { ...near, priority: 590 }], NONE, AREA).get("near")).toBe(1);
  });

  it("keeps names clear of a thing that has no name of its own", () => {
    const sign: Candidate = { id: "sign", priority: 750, spots: [], covers: box(100, 100, 40, 14) }, beside = label("Chicago", 600, box(90, 100), box(90, 130));
    expect(place([sign, beside], NONE, AREA)).toEqual(new Map([["Chicago", 1]]));
    expect(place([sign, { ...beside, spots: [box(90, 100)] }], NONE, AREA).size).toBe(0);
    // The figure of a region matters more. It has one place, so it is written there all the same.
    expect(place([sign, label("East Coast", 900, box(90, 100))], NONE, AREA)).toEqual(new Map([["East Coast", 0]]));
  });

  it("writes every row of a table, or none of them", () => {
    const row = (id: string, y: number): Candidate => ({ ...label(id, 600, box(100, y)), table: "exports" }), rows = [row("heading", 100), row("one", 115), row("two", 130)];
    expect(place(rows, NONE, AREA).size).toBe(3);
    expect([...place([...rows, label("region", 800, box(100, 128))], NONE, AREA).keys()]).toEqual(["region"]);
    // A row that comes in while the map zooms fast joins its table at once.
    expect(place(rows, new Map([["heading", 0]]), AREA, false).size).toBe(3);
    expect(place(rows, NONE, AREA, false).size).toBe(0);
  });

  it("keeps names clear of a leader line", () => {
    const chip = { ...label("chip", 900, box(100, 100, 150, 60)), strong: true, tip: [400, 400] as const };
    const across = label("across", 500, box(260, 270), box(100, 400)), aside = label("aside", 500, box(500, 200));
    expect(place([chip, across, aside], NONE, AREA)).toEqual(new Map([["chip", 0], ["across", 1], ["aside", 0]]));
  });

  it("sends no hairline across a name or a thing, and lets no name lie on one", () => {
    // One spot right below the thing, which is taken, and two farther down on a line. The first line would cross a name.
    const name = label("name", 700, box(150, 120, 80, 14)), far: Candidate = { ...label("far", 600, box(160, 126), box(160, 200), box(60, 200)), tips: [null, [200, 90], [100, 90]] };
    expect(place([name, far], NONE, AREA).get("far")).toBe(2);
    expect(place([{ ...name, covers: box(90, 150, 20, 20) }, far], NONE, AREA).get("far")).toBe(2); // Where nothing else is free a line may cross a thing, but never a name.
    const tank: Candidate = { ...label("tank", 940, box(600, 100)), covers: box(90, 150, 20, 20) };
    expect([...place([name, tank, far], NONE, AREA).keys()]).toEqual(["tank", "name"]); // Nor a thing that matters far more: it would look struck out.
    expect(place([far, label("later", 500, box(180, 160), box(400, 160))], NONE, AREA)).toEqual(new Map([["far", 0], ["later", 0]]));
    const out: Candidate = { ...far, spots: far.spots.slice(1), tips: far.tips!.slice(1) };
    expect(place([out, label("later", 500, box(180, 160), box(400, 160))], NONE, AREA)).toEqual(new Map([["far", 0], ["later", 1]]));
  });

  it("lets names step aside where that makes room for one more", () => {
    const named = (id: string, priority: number, ...spots: Box[]): Candidate => ({ ...label(id, priority, ...spots), tips: spots.map(() => null) });
    const a = named("a", 700, box(100, 100), box(100, 200)), b = named("b", 600, box(110, 105)), c = named("c", 800, box(100, 205), box(100, 300));
    expect(place([a, b], NONE, AREA)).toEqual(new Map([["a", 1], ["b", 0]]));
    expect(place([a, b, c], NONE, AREA)).toEqual(new Map([["a", 1], ["b", 0], ["c", 1]])); // One after the other.
    // Nobody gives up a place for it, or the spot next to a selected thing. And what is on screen does not jump while the map moves.
    expect(place([{ ...a, spots: a.spots.slice(0, 1) }, b], NONE, AREA)).toEqual(new Map([["a", 0]]));
    expect(place([{ ...a, strong: true }, b], NONE, AREA)).toEqual(new Map([["a", 0]]));
    expect(place([a, b], new Map([["a", 0]]), AREA)).toEqual(new Map([["a", 0]]));
    expect(place([a, b], NONE, AREA, false).size).toBe(0);
    expect(place([a, b], new Map([["a", 0]]), AREA, true, true)).toEqual(new Map([["a", 1], ["b", 0]]));
  });

  it("moves names to a new arrangement only for one that matters, or to save a line", () => {
    const plant = (id: string, priority: number): Candidate => ({ ...label(id, priority, box(0, 0), box(0, 50)), tips: [null, [0, 0]] }), large = plant("large", 660), small = plant("small", 610), town = label("town", 500, box(0, 90));
    const all = [large, small, town], worth = (fresh: Record<string, number>, kept: Record<string, number>) => isWorthIt(all, new Map(Object.entries(fresh)), new Map(Object.entries(kept)));
    expect(worth({ large: 0 }, { small: 0, town: 0 })).toBe(true);
    expect(worth({ small: 0, town: 0 }, { large: 1 })).toBe(false);
    expect(worth({ large: 0, town: 0 }, { large: 0 })).toBe(false);
    expect(worth({ large: 0, small: 0 }, { large: 1, small: 0 })).toBe(true);
    expect(worth({ large: 1 }, { large: 1 })).toBe(false);
  });

  it("runs the leader of a table from its side, never through its rows", () => {
    const row = (id: string, y: number): Candidate => ({ ...label(id, 600, box(100, y, 150)), table: "t" });
    const first = { ...row("a", 100), tip: [400, 130] as const }, table = [first, row("b", 115), row("c", 130)];
    // From the first row alone the line passes the one. From the side of the whole table it runs level, through the other.
    const near = label("near", 500, box(264, 110, 14, 8)), level = label("level", 500, box(300, 126));
    expect([...place([{ ...first, table: undefined }, near], NONE, AREA).keys()]).toEqual(["a"]);
    expect([...place([...table, near, level], NONE, AREA).keys()]).toEqual(["a", "b", "c", "near"]);
  });

  it("starts a leader on the side that faces its end, away from the corner", () => {
    const from = box(100, 100, 150, 60);
    expect(leaves(from, [400, 400])).toEqual([236, 160]);
    expect(leaves(from, [180, 20])).toEqual([180, 100]);
    expect(leaves(from, [20, 130])).toEqual([100, 130]);
    expect(leaves(from, [150, 130])).toBeNull();
  });

  it("keeps two names clearly apart, so no figure seems to belong to the next plant", () => {
    const one = label("345,000 b/d", 600, box(100, 100)), two = label("253,000 b/d", 500, box(188, 100), box(188, 130)), only = { ...two, spots: two.spots.slice(0, 1) };
    expect(place([one, two], NONE, AREA).get("253,000 b/d")).toBe(1); // Eight pixels are hardly more than the space between two words.
    expect(place([one, only], NONE, AREA).size).toBe(1);
    // Names on screen may come that close while the map moves. Where it rests, the lesser one goes and looks for another place.
    const shown = new Map([["345,000 b/d", 0], ["253,000 b/d", 0]]);
    expect(place([one, only], shown, AREA).size).toBe(2);
    expect(place([one, only], shown, AREA, true, true).size).toBe(1);
  });

  it("lets the name of a thing come closer where it would else be missing, but not the name of a town", () => {
    const one = label("Norco", 640, box(100, 100)), next = (priority: number, x: number) => label("next", priority, box(x, 100));
    expect(place([one, next(610, 190)], NONE, AREA).size).toBe(2); // Ten pixels.
    expect(place([one, next(610, 187)], NONE, AREA).size).toBe(1); // Seven.
    expect(place([one, next(500, 190)], NONE, AREA).size).toBe(1);
    // With a free spot farther away it does not come closer.
    expect(place([one, label("next", 610, box(190, 100), box(190, 130))], NONE, AREA).get("next")).toBe(1);
    // Where the map comes to rest, the two stay as they are.
    expect(place([one, next(610, 190)], new Map([["Norco", 0], ["next", 0]]), AREA, true, true).size).toBe(2);
  });

  it("leaves a wide space around a name where it can", () => {
    const midwest = label("Midwest", 800, box(100, 100)), iowa = label("IOWA", 400, box(110, 120), box(110, 96), box(110, 128));
    expect(place([midwest, iowa], NONE, AREA).get("IOWA")).toBe(2); // The first spot is free, but only six pixels below.
    expect(place([midwest, iowa, label("Des Moines", 500, box(110, 145))], NONE, AREA).get("IOWA")).toBe(0); // Close is still better than not at all.
    const refinery = label("refinery", 600, box(100, 80), box(194, 100), box(100, 60));
    expect(place([midwest, refinery], NONE, AREA).get("refinery")).toBe(2);
    expect(place([midwest, { ...refinery, tips: [null, [150, 90], [150, 90]] }], NONE, AREA).get("refinery")).toBe(0); // That is not worth a line.
  });

  it("finds names that the reader could take for the name of another thing", () => {
    const own = box(100, 100, 60, 40), right = box(168, 113);
    expect(isUnclear(right, own, [])).toBe(false);
    expect(isUnclear(right, own, [box(160, 135, 60, 40)])).toBe(true); // Right below the name, and as close to it.
    expect(isUnclear(right, own, [box(262, 100, 60, 40)])).toBe(false); // On its other side, but clearly farther away.
    expect(isUnclear(right, own, [], [box(170, 132)])).toBe(true); // Five pixels above another name: two rows of one list.
    expect(isUnclear(right, own, [], [box(170, 142)])).toBe(false);
  });

  it("knows which names of assets tell the city too", () => {
    for (const [asset, city] of [["Chicago", "Chicago"], ["Houston and Texas City", "Houston"], ["Toledo and Detroit", "Detroit"], ["San Francisco Bay", "San Francisco"]] as const)
      expect(tells(asset, city, 0.4)).toBe(true);
    expect(tells("Houston and Texas City", "Texas", 0.4)).toBe(true); // No city has this name, so it does no harm.
    expect(tells("Philadelphia and New Jersey", "New York", 0.4)).toBe(false);
    expect(tells("Houston Refining", "Houston", 6)).toBe(false); // Close up, a plant is not its city.
    expect(tells("Cushing", "Cushing", 6)).toBe(true);
  });

  it("writes a selected name that a panel covers in part, but never two over each other", () => {
    const strong = (id: string, x: number): Candidate => ({ ...label(id, 500, box(x, 100)), strong: true });
    expect([...place([strong("a", 950), strong("b", 960), strong("c", 300)], NONE, AREA).keys()].sort()).toEqual(["a", "c"]);
  });

  it("shows as much as it can of a selected name at the edge", () => {
    const storm = { ...label("storm", 900, box(950, 140, 150, 40), box(985, 100, 150, 40), box(840, 100, 163, 40)), strong: true };
    expect(place([storm], NONE, AREA)).toEqual(new Map([["storm", 2]]));
    expect(place([{ ...storm, spots: [box(1010, 140), box(1020, 100)] }], NONE, AREA).size).toBe(0);
  });
});
