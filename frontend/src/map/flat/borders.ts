import { Group } from "three";
import { FROM, appear } from "../engine/detail";
import { INSETS, LARGE, type XY } from "../engine/geo";
import { LineSet } from "../engine/lines";
import type { Layer } from "../engine/types";
import type { Atlas } from "./atlas";
import { BASE, Edges, FAINT, OUTLINE, UNSEEN, type Course, type EdgeOptions, type Looks } from "./edges";
import { INK, RAISED } from "./ink";
import type { Marks } from "./marks";
import type { MeasureLayer } from "./measure";
import { links, plateEdges } from "./plates";
import { load, ringOf, seams, type Feature, type Ring } from "./shapes";

/** Every kind of border, as `Looks` describes it. The East Coast is one region, so its outside is drawn stronger than its parts. */
const LOOKS = {
  frame: { flat: { color: INK.state, width: 1, opacity: 1 }, hex: { color: RAISED.state, width: 1, opacity: 0.34 }, plates: { color: RAISED.state, width: 1, opacity: 0.3 } },
  state: { flat: { color: INK.state, width: 1, opacity: 1 }, hex: { color: RAISED.state, width: 1, opacity: 0.17 }, plates: { color: INK.water, width: 1, opacity: 0.3 } },
  part: { flat: { color: INK.region, width: 1, opacity: 0.6 }, hex: { color: RAISED.region, width: 1, opacity: 0.26 }, plates: null },
  region: { flat: { color: INK.region, width: 1.5, opacity: 1 }, hex: { color: RAISED.region, width: 1.4, opacity: 0.46, casing: 1.6 }, plates: null },
  country: { flat: { color: INK.country, width: 1.1, opacity: 1 }, hex: { color: RAISED.country, width: 1.1, opacity: 0.3 }, plates: null },
  /** Borders between other countries lie beyond the hexagon world. */
  abroad: { flat: { color: INK.country, width: 1.1, opacity: 1 }, hex: null, plates: null },
  // Fundamentals colours whole hexagons, so there a border runs along their edges and not along the true line.
  platePart: { flat: null, hex: null, plates: { color: INK.water, width: 1.3, opacity: 0.8 } },
  plateRegion: { flat: null, hex: null, plates: { color: INK.water, width: 2.2, opacity: 1 } },
  plateAbroad: { flat: null, hex: null, plates: UNSEEN },
  /** Hexagons draw their own coast. This line only shows when its region is marked. */
  hexCoast: { flat: null, hex: UNSEEN, plates: UNSEEN },
  /** The inland border of a marked region, and what joins it to that coast. */
  outline: { flat: UNSEEN, hex: UNSEEN, plates: null },
  link: { flat: null, hex: UNSEEN, plates: null },
} satisfies Record<string, Looks>;

/** The switch that a kind of line has beside the one for all borders. The marks of a region need none: they show what the reader chose. */
const SWITCH: Partial<Record<keyof typeof LOOKS, "stateLines" | "regionLines">> = { state: "stateLines", part: "regionLines", region: "regionLines", platePart: "regionLines", plateRegion: "regionLines" };

/** Hexagons of the outermost rows reach past the inset by up to one radius. The frame runs around them; at the foot of both insets there is only sea. */
const frames = () => INSETS.map(({ rect: [x0, y0, x1, y1] }): Ring => { const r = LARGE.radius, w = x0 - r, e = x1 + r, n = y1 + r; return [[w, y0], [e, y0], [e, n], [w, n], [w, y0]]; });
const isPart = ({ sides }: Course) => sides?.[0].slice(0, 2) === sides?.[1]?.slice(0, 2);

export function createBorders(atlas: Atlas, measure: MeasureLayer, marks: Marks): Layer {
  const { world, engine } = atlas, object = new Group();
  const switches = new Map<Edges, "stateLines" | "regionLines">();
  const add = (list: Edges[], kind: keyof typeof LOOKS, courses: readonly Course[], order: number, options: EdgeOptions = {}) => {
    const edges = new Edges(courses, LOOKS[kind], { world, order, ...options }), own = SWITCH[kind];
    if (own) switches.set(edges, own);
    list.push(edges);
    object.add(edges.set.object);
    atlas.prepare(edges.set);
  };
  const lines: Edges[] = [], between = (kind: string) => atlas.seams.filter((seam) => seam.kind === kind);
  add(lines, "frame", frames().map((points) => ({ points })), 0, BASE);
  add(lines, "state", between("state"), 1, BASE);
  add(lines, "part", between("part"), 3, BASE);
  add(lines, "region", between("region"), 4, BASE);
  const marked: Course[] = [...between("part"), ...between("region")];
  add(lines, "outline", marked, 5, OUTLINE);

  let provinces: LineSet | null = null, isAsked = false;
  const addRest = () => {
    if (isAsked) return;
    isAsked = true;
    void atlas.rest().then(({ countryLines, provinceLines }) => {
      const home = countryLines.filter(({ sides }) => sides);
      add(lines, "country", home, 2, BASE);
      add(lines, "abroad", countryLines.filter(({ sides }) => !sides), 2, { ...BASE, sinks: true });
      add(lines, "outline", home, 5, OUTLINE);
      marked.push(...home);
      // The first mark in the hexagon world must not wait for these.
      atlas.whenCalm(() => void alongHexagons(0));
      atlas.whenCalm(() => void alongHexagons(1));
      provinces = new LineSet(provinceLines.map((points, i) => ({ id: String(i), points, color: INK.farCoast, width: 1, opacity: 0.8 })), { order: 0, ...FAINT });
      object.add(provinces.object);
      atlas.prepare(provinces);
      engine.invalidate();
    });
  };
  atlas.whenCalm(addRest);

  // Lines along the hexagons, large and small. The first mark or the first visit to Fundamentals builds them.
  const sizes: Edges[][] = [];
  const alongHexagons = (size: number) => sizes[size] ??= (() => {
    const level = size ? world.fine : world.coarse, { region, sea, abroad } = plateEdges(level, world.manifest.regions), list: Edges[] = [];
    add(list, "hexCoast", sea, 2);
    add(list, "link", links(marked, sea, 1.7 * level.grid.width), 2);
    add(list, "plateAbroad", abroad, 2);
    add(list, "platePart", region.filter(isPart), 3);
    add(list, "plateRegion", region.filter((c) => !isPart(c)), 4);
    return list;
  })();

  let counties: LineSet | null = null, isLoading = false;
  return {
    id: "borders", object,
    update(frame) {
      const shown = frame.shown("borders"), flat = frame.mix.terminal + frame.mix.flows, isOn = (edges: Edges) => { const own = switches.get(edges); return own === undefined || frame.shown(own) > 0; };
      if (flat > 0) addRest();
      for (const edges of lines) edges.update(frame, isOn(edges) ? shown : 0, marks, measure.heights);
      const needsHexagons = frame.mix.fundamentals > 0 || (frame.mix.hex > 0 && marks.isOn);
      for (const [size, share] of [1 - frame.detail, frame.detail].entries()) {
        const list = needsHexagons && share > 0 ? alongHexagons(size) : sizes[size];
        for (const edges of list ?? []) edges.update(frame, needsHexagons && isOn(edges) ? shown * share : 0, marks, measure.heights);
      }
      const isDivided = frame.shown("stateLines") > 0 ? shown : 0;
      provinces?.update(frame, isDivided * flat);
      // County lines belong to the flat map only. On hexagons they would read as cracks.
      const near = appear(frame.scale, FROM.counties) * flat;
      if (near > 0 && !isLoading) {
        isLoading = true;
        void loadCounties().then((set) => { counties = set; object.add(set.object); atlas.prepare(set); engine.invalidate(); });
      }
      counties?.update(frame, isDivided * near);
    },
    dispose() {
      for (const edges of [...lines, ...sizes.flatMap((list) => list ?? [])]) edges.dispose();
      provinces?.dispose();
      counties?.dispose();
    },
  };
}

const breath = () => new Promise<void>((done) => setTimeout(done));

/** Lines between counties of one state. State lines and coasts are already there, so each line is drawn once. */
async function loadCounties(): Promise<LineSet> {
  const features = await load<{ state: string }>("us_counties.geojson"), byState = new Map<string, Feature<{ state: string }>[]>();
  for (const f of features) byState.set(f.properties.state, [...(byState.get(f.properties.state) ?? []), f]);
  const lines: Ring[] = [];
  // A hundred thousand points. One state at a time, so the map keeps moving meanwhile.
  for (const list of byState.values()) {
    const shapes = list.map(({ geometry: { type, coordinates } }) =>
      ({ polygons: ((type === "Polygon" ? [coordinates] : coordinates) as XY[][][]).map((p) => p.map((r) => ringOf(r))) }));
    lines.push(...(seams(shapes, (_, b) => (b === null ? null : "county")).get("county") ?? []));
    await breath();
  }
  return new LineSet(lines.map((points, i) => ({ id: String(i), points, color: INK.county, width: 1 })), { order: -1 });
}
