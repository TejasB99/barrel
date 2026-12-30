import { Color, Group, type BufferGeometry, type Mesh, type ShaderMaterial } from "three";
import { appear } from "../engine/detail";
import { INSETS, projectMain, type XY } from "../engine/geo";
import { LineSet, type Line } from "../engine/lines";
import type { Layer } from "../engine/types";
import type { Atlas } from "./atlas";
import { depthPicture } from "./depths";
import { BASE, Edges, FAINT, OUTLINE, UNSEEN } from "./edges";
import { fill, sheet } from "./fill";
import { INK } from "./ink";
import type { Marks } from "./marks";
import { triangles, type Lake } from "./shapes";
import { GAPS } from "./squares";

const LAND = /* glsl */ `
uniform vec3 uHome, uAbroad;
void main() {
  // The hills are a whisper: they place a refinery in its landscape and never compete with a figure.
  gl_FragColor = vec4((vTag > 0.5 ? uHome : uAbroad) * (1.0 + hill() * (vTag > 0.5 ? 1.5 : 0.8)), uShown * afloat(vWorld) * handover());
  #include <colorspace_fragment>
}`;

const SEA = /* glsl */ `
uniform vec3 uDeep, uShallow;
uniform sampler2D uDepths;
void main() {
  // The sea floor in two quiet tones: the shelf, where the platforms stand, and the deep beyond it.
  float deep = smoothstep(0.12, 0.66, texture(uDepths, onPlane()).r);
  // Beyond the plane no depth is known. The floor falls away there, or the last tone would run on as a pale band.
  deep = mix(1.0, deep, smoothstep(-350.0, 0.0, insidePlane(vWorld)));
  gl_FragColor = vec4(mix(uShallow, uDeep, deep), uShown);
  #include <colorspace_fragment>
  gl_FragColor.rgb += (hash2(gl_FragCoord.xy) - 0.5) / 255.0; // So few dark tones would show as steps.
}`;

const LAKE = /* glsl */ `
uniform vec3 uInk;
void main() {
  // The tag is the scale from which this lake is large enough to see.
  // Fine land has all its lakes cut out, so there this shape steps back.
  gl_FragColor = vec4(uInk, uShown * smoothstep(0.87, 1.15, uScale / vTag) * (1.0 - takenOver()));
  #include <colorspace_fragment>
}`;

const NO_PLATES = new Map<never, number>();

/** Lakes appear once they are about this long on screen, in pixels. Abroad they matter less. */
const LAKE_PIXELS = 26, FAR_LAKE_PIXELS = 60;

/** Land and water by their true shapes, for Terminal and Flows. */
export function createFlatland(atlas: Atlas, marks: Marks): Layer {
  const object = new Group(), fills: Mesh<BufferGeometry, ShaderMaterial>[] = [], lines: LineSet[] = [];
  const paint = { uHome: { value: new Color(INK.land) }, uAbroad: { value: new Color(INK.abroad) } };
  const area = (mesh: Mesh<BufferGeometry, ShaderMaterial>) => { fills.push(mesh); object.add(mesh); };
  const drawn = (set: LineSet) => { lines.push(set); object.add(set.object); atlas.prepare(set); return set; };

  const depths = depthPicture(atlas.world);
  const water = { uDeep: { value: new Color(INK.water) }, uShallow: { value: new Color(INK.shelf) }, uDepths: { value: depths } };
  area(fill(sheet(-12000, -9000, 12000, 12000), SEA, water, 0));
  const nets = [10, 5, 1].map((degrees) => ({ from: { 10: 0, 5: 0.55, 1: 3 }[degrees]!, set: drawn(graticule(degrees)) }));
  // The insets have a scale of their own, so the net must not run through them.
  for (const { rect } of INSETS) area(fill(sheet(...rect), SEA, water, 1.5));
  const home = fill(triangles(atlas.states.map(({ polygons }) => ({ polygons, tag: 1 }))), LAND, paint, 3);
  area(home);
  atlas.shores.under(home);
  object.add(atlas.shores.object);

  let isAsked = false, shores: { set: LineSet; from: number[]; now: Float64Array } | null = null, coast: Edges[] = [], seen = "";
  const addRest = () => {
    if (isAsked) return;
    isAsked = true;
    void atlas.rest().then(({ neighbours, lakes, coasts, farCoasts }) => {
      area(fill(triangles(neighbours.map(({ polygons }) => ({ polygons, tag: 0 }))), LAND, paint, 2));
      const inland = lakes.filter((lake) => !lake.great), from = inland.map((lake) => scaleOf(lake, atlas));
      area(fill(triangles(inland.map(({ polygons }, i) => ({ polygons, tag: from[i]! }))), LAKE, { uInk: { value: new Color(INK.shelf) } }, 4));
      const line = (points: Line["points"], i: number, color: string, width: number): Line => ({ id: String(i), points, color, width });
      const rings = inland.flatMap(({ polygons }, i) => polygons.flat().map((ring) => ({ ring, from: from[i]! })));
      shores = { set: drawn(new LineSet(rings.map(({ ring }, i) => line(ring, i, INK.shore, 1)), { order: 5, gaps: GAPS, ...FAINT })), from: rings.map((r) => r.from), now: new Float64Array(rings.length).fill(1) };
      drawn(new LineSet(farCoasts.map((p, i) => line(p, i, INK.farCoast, 1)), { order: 5, ...FAINT }));
      coast = [
        new Edges(coasts, { flat: { color: INK.coast, width: 1.1, opacity: 1 }, hex: null, plates: null }, { order: 6, gaps: GAPS, ...BASE }),
        new Edges(coasts, { flat: UNSEEN, hex: null, plates: null }, { order: 7, gaps: GAPS, ...OUTLINE }),
      ];
      for (const { set } of coast) { object.add(set.object); atlas.prepare(set); }
      atlas.engine.invalidate();
    });
  };
  // The hexagon world opens without these shapes. Fetch them once the map is calm, so a change of mode is instant.
  atlas.whenCalm(addRest);

  return {
    id: "flatland", object,
    update(frame) {
      const shown = frame.shown("flatland"), step = Math.log2(frame.scale).toFixed(1);
      addRest();
      for (const { material } of fills) material.uniforms.uShown!.value = shown;
      if (shores && step !== seen) {
        seen = step;
        const { set, now, from } = shores, scale = 2 ** Number(step);
        // At each step only a few of some hundred shores change.
        from.forEach((at, i) => {
          const opacity = appear(scale, at);
          if (opacity !== now[i]) set.style(String(i), { opacity: (now[i] = opacity) });
        });
      }
      for (const set of lines) if (!nets.some((net) => net.set === set)) set.update(frame, shown);
      for (const edges of coast) edges.update(frame, shown, marks, NO_PLATES);
      for (const { set, from } of nets) set.update(frame, shown * (from ? appear(frame.scale, from) : 1));
      return atlas.shores.update(frame, shown, marks);
    },
    dispose() {
      for (const mesh of fills) { mesh.geometry.dispose(); mesh.material.dispose(); }
      for (const set of lines) set.dispose();
      for (const edges of coast) edges.dispose();
      atlas.shores.dispose();
      depths.dispose();
    },
  };
}

/** The scale from which a lake is worth drawing: by its size on screen, and later outside the country. */
function scaleOf({ box, label }: Lake, { world }: Atlas) {
  const size = Math.max(box[2] - box[0], box[3] - box[1]), isHome = world.regionAt(...label) !== null;
  return (isHome ? LAKE_PIXELS : FAR_LAKE_PIXELS) / Math.max(size, 0.5);
}

/** Lines of longitude and latitude, as on a printed chart. The land covers them, so they only show at sea. */
function graticule(degrees: number): LineSet {
  const lines: Line[] = [], add = (id: string, points: XY[]) => lines.push({ id, points, color: INK.net, width: 1 });
  const isNew = (v: number) => degrees === 10 || v % (degrees === 5 ? 10 : 5) !== 0;
  for (let lon = -180; lon <= -40; lon += degrees) if (isNew(lon)) add(`m${lon}`, Array.from({ length: 31 }, (_, i) => projectMain(lon, 10 + i * 2)));
  for (let lat = 10; lat <= 70; lat += degrees) if (isNew(lat)) add(`p${lat}`, Array.from({ length: 71 }, (_, i) => projectMain(-180 + i * 2, lat)));
  return new LineSet(lines, { order: 1 });
}
