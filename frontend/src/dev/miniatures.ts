/**
 * Gallery of the miniatures, on tiles in the map's own colours. Open /src/dev/miniatures.html.
 *   ?show=models&page=1   every model at four sizes, turning slowly
 *   ?show=plants          whole refineries, assembled from the units they report; ?ids=a,b chooses them
 *   ?show=stress          150 refineries at one time, with ships, tanks and pumpjacks
 *   ?only=crude,coker     some models
 *   ?px=16,40,100,260     widths on screen, in pixels
 *   ?spin=0 ?freeze=12    stand still
 *   ?lamps=0 ?alarm=1 ?ghost=1 ?highlight=1 ?fill=0.4 ?tick=0.5   try a state
 *   ?turn=0.5 ?pitch=40 ?bearing=0 ?scale=6
 */
import { BufferAttribute, Group, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, ShaderMaterial } from "three";
import { unitKm } from "../map/engine/detail";
import { MapEngine } from "../map/engine/engine";
import { HexGrid, hexCorner } from "../map/engine/geo";
import { SHADING, shared } from "../map/engine/shading";
import type { Frame, Layer } from "../map/engine/types";
import { Batch } from "../map/miniatures/batch";
import { MODEL_IDS, MODELS, type ModelId } from "../map/miniatures/models";
import { plant, type Units } from "../map/miniatures/plant";
import fixture from "../map/miniatures/plant.fixture.json";
import { kindOf } from "../map/miniatures/tables";
import { Works } from "../map/miniatures/works";
import { LAND, SEA } from "../map/palette";

const query = new URLSearchParams(location.search);
const number = (key: string, or: number) => (query.has(key) ? Number(query.get(key)) : or);
const list = (key: string, or: readonly string[]) => query.get(key)?.split(",") ?? [...or];
const engine = new MapEngine();
const SCALE = number("scale", 6), CENTRE = [0, 1500] as const, FLAT_GROUND = { z0: 0, z1: 0 }, PITCH = number("pitch", 40);
/** Ground distance that looks as long as one pixel across, seen at this tilt. */
const DEEP = 1 / Math.cos((PITCH * Math.PI) / 180);
const AFLOAT = new Set<ModelId>(["tankerSmall", "tankerMedium", "tankerLarge", "barges", "jetty", "platform", "floater"]);
const REAL = fixture as unknown as Units[];

/** Dark tiles, so that a model is judged against land and not against black. `sea` says which of them are water. */
function land(radius: number, tones: readonly string[], sea: (x: number, y: number) => boolean): Mesh {
  const p: number[] = [], n: number[] = [], grid = new HexGrid(radius), at: number[] = [];
  const face = (a: number[], b: number[], c: number[], u: number[]) => { p.push(...a, ...b, ...c); n.push(...u, ...u, ...u); };
  for (let k = 0; k < 6; k++) {
    const [ax, ay] = hexCorner(k), [bx, by] = hexCorner(k + 1), i = 0.955, m = (k * Math.PI) / 3, tilt = [Math.cos(m) * 0.6, Math.sin(m) * 0.6, 0.8];
    face([0, 0, 0], [ax * i, ay * i, 0], [bx * i, by * i, 0], [0, 0, 1]);
    face([ax * i, ay * i, 0], [ax, ay, -0.03], [bx, by, -0.03], tilt);
    face([ax * i, ay * i, 0], [bx, by, -0.03], [bx * i, by * i, 0], tilt);
  }
  const reach = 2600 / SCALE;
  for (let c = 0; c < grid.size; c++) {
    const [x, y] = grid.center(c), dx = x - CENTRE[0], dy = y - CENTRE[1];
    if (Math.abs(dx) < reach && Math.abs(dy) < reach) at.push(x, y, (c % 997) + (sea(dx * SCALE, (dy * SCALE) / DEEP) ? 1000 : 0));
  }
  const g = new InstancedBufferGeometry();
  g.setAttribute("position", new BufferAttribute(new Float32Array(p), 3));
  g.setAttribute("normal", new BufferAttribute(new Float32Array(n), 3));
  g.setAttribute("at", new InstancedBufferAttribute(new Float32Array(at), 3));
  g.instanceCount = at.length / 3;
  const rgb = (hex: string) => `vec3(${[1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2).map((v) => v.toFixed(4)).join()})`;
  const mesh = new Mesh(g, new ShaderMaterial({
    uniforms: shared,
    vertexShader: /* glsl */ `attribute vec3 at; varying vec3 vN; varying vec2 vW; varying float vS;
      void main() { vN = normal; vW = at.xy + position.xy * ${radius.toFixed(1)}; vS = at.z; gl_Position = projectionMatrix * viewMatrix * vec4(vW, position.z * ${radius.toFixed(1)}, 1.0); }`,
    fragmentShader: /* glsl */ `${SHADING} varying vec3 vN; varying vec2 vW; varying float vS;
      void main() {
        float pick = hash1(vS) * ${tones.length.toFixed(1)}; vec3 c = ${tones.map(rgb).reduce((all, tone, i) => (i ? `mix(${all}, ${tone}, step(${i.toFixed(1)}, pick))` : tone), "")};
        c = mix(c, vec3(dot(c, vec3(0.3, 0.5, 0.2))), 0.35) * (0.88 + 0.24 * hash1(vS + 3.0) + 0.10 * (hash2(floor(vW * 9.0)) - 0.5));
        vec3 n = normalize(vN);
        if (vS >= 1000.0) { c = ${rgb(SEA.shelf)} * (0.97 + 0.06 * hash1(vS)); n = normalize(mix(vec3(0.0, 0.0, 1.0), n, 0.25)); }
        gl_FragColor = vec4(haze(shade(c, n, 1.0), vW), 1.0);
        #include <colorspace_fragment>
      }`,
  }));
  mesh.frustumCulled = false;
  return mesh;
}

interface Note { x: number; y: number; name: string; detail: string }
const notes: Note[] = [], root = new Group(), batches = new Map<string, Batch>(), spun: { batch: Batch; index: number }[] = [], ponds: [number, number, number, number][] = [];
let works: Works | null = null;

const place = (x: number, y: number) => ({ x: CENTRE[0] + x / SCALE, y: CENTRE[1] + (y / SCALE) * DEEP, ground: FLAT_GROUND });
const sizeOf = (px: number) => px / (unitKm(SCALE) * SCALE);
const look = () => ({ lamps: number("lamps", 1), alarm: number("alarm", 0), ghost: number("ghost", 0), highlight: number("highlight", 0) });

function show(model: ModelId, px: number, x: number, y: number, turn = number("turn", 0.45)) {
  let batch = batches.get(model);
  if (!batch) { batches.set(model, (batch = new Batch(model, 512))); root.add(batch.object); }
  const index = batch.count;
  batch.set(index, { ...place(x, y), size: sizeOf(px), turn, ...look(), fill: number("fill", 0.62), tick: number("tick", 0.45) });
  return { batch, index };
}

/** Rows of exhibits, each with one picture for each size. Returns how many fit on a page. */
function hang<T>(all: readonly T[], width: number, height: number, sizes: readonly number[], one: (item: T, px: number, x: number, y: number) => void, note: (item: T) => [string, string]): number {
  const cell = sizes.reduce((sum, px) => sum + px * 1.12 + 14, 0) + 20, tall = Math.max(...sizes) * 1.1 + 40, across = Math.max(1, Math.floor(width / cell)), rows = Math.max(1, Math.floor((height - 40) / tall));
  const page = number("page", 1), here = all.slice((page - 1) * across * rows, page * across * rows), down = Math.ceil(here.length / across);
  here.forEach((item, i) => {
    let x = -((across * cell) / 2) + (i % across) * cell + 10;
    const y = (down * tall) / 2 - (Math.floor(i / across) + 0.56) * tall - 8, left = x;
    sizes.forEach((px) => { x += px * 0.56 + 7; one(item, px, x, y); x += px * 0.56 + 7; });
    const [name, detail] = note(item);
    notes.push({ x: (left + x) / 2, y: y - Math.max(...sizes) * 0.42 - 4, name, detail });
    ponds.push([left - 6, y - tall * 0.46, x + 6, y + tall * 0.42]);
  });
  return across * rows;
}

function build(width: number, height: number): string[] {
  const what = query.get("show") ?? "models";
  if (what === "plants") {
    const wanted = list("ids", ["port-arthur-motiva-tx", "whiting-in", "wood-river-il", "delaware-city-de", "el-dorado-ks", "big-spring-tx", "salt-lake-city-chevron-ut", "pasadena-next-wave-tx"]);
    const shown = wanted.map((id) => REAL.find((r) => r.id === id) ?? REAL[Number(id)]!), at: ConstructorParameters<typeof Works>[0][number][] = [];
    hang(shown, width, height, list("px", ["16", "40", "100", "260"]).map(Number), (units, px, x, y) => {
      const plan = plant(units);
      at.push({ parts: plan.parts, turn: number("turn", plan.turn), size: sizeOf(px), ...place(x, y), ...look() });
    }, (units) => {
      const { parts } = plant(units), kinds = new Set(parts.flatMap(({ unit }) => unit ?? [])).size;
      return [units.id, `${units.capacity_bcd ? `${Math.round(units.capacity_bcd / 1000)} kb/d` : "no crude unit"}, kinds of unit: ${kinds}, parts: ${parts.length}`];
    });
    ponds.length = 0;
    works = new Works(at);
    root.add(works.object);
  } else if (what === "stress") {
    const px = number("px", 60), step = px * 1.16, across = Math.floor(width / step), count = number("count", 150);
    const deep = (height - 60) / Math.ceil(count / across), at: ConstructorParameters<typeof Works>[0][number][] = [];
    for (let i = 0; i < count; i++) {
      const plan = plant(REAL[i % 100]!), x = ((i % across) + 0.5) * step - (across * step) / 2, y = height / 2 - 50 - (Math.floor(i / across) + 0.5) * deep;
      at.push({ parts: plan.parts, turn: plan.turn, size: sizeOf(px), ...place(x, y), ...look() });
    }
    works = new Works(at);
    root.add(works.object);
    const more: [ModelId, number][] = [["tankerLarge", 10], ["tankerMedium", 12], ["tankerSmall", 14], ["barges", 8], ["jetty", 12], ["platform", 16], ["pumpjack", 60], ["railRack", 14], ["tank", 60], ["gauge", 24], ["ethanol", 20], ["pumpStation", 12]];
    let i = 0;
    const total = more.reduce((sum, [, n]) => sum + n, 0);
    for (const [model, n] of more) for (let k = 0; k < n; k++, i++) show(model, px * 0.42, ((((i * 37) % total) + 0.5) / total - 0.5) * width, height / 2 - 50 - (((i % 9) + 0.02) / 9) * (height - 60), i);
  } else {
    const only = list("only", MODEL_IDS) as ModelId[];
    const page = hang(only, width, height, list("px", ["16", "40", "100", "260"]).map(Number), (model, px, x, y) => {
      const exhibit = show(model, px, x, y);
      if (number("spin", 1)) spun.push(exhibit);
    }, (model) => [MODELS[model].name, `${([0, 1, 2] as const).map((f) => kindOf(model).shape(f).triangles).join(" / ")} triangles`]);
    const first = (number("page", 1) - 1) * page;
    // Ships and docks get water; a quay has it on one side only.
    only.slice(first, first + page).forEach((model, i) => { const pond = ponds[i]!; if (model === "quay") pond[3] = (pond[1] + pond[3]) / 2 - 20; else if (!AFLOAT.has(model)) pond.fill(0); });
    return Array.from({ length: Math.ceil(only.length / page) }, (_, i) => `?show=models&page=${i + 1}`);
  }
  return ["?show=models&page=1"];
}

let last: Frame | null = null;
const layer: Layer = {
  id: "refineries", // The real place in the drawing order.
  object: root,
  update(frame: Frame) {
    last = frame;
    let busy = false;
    if (frame.animate) for (const { batch, index } of spun) { batch.set(index, { turn: number("turn", 0.45) + frame.time * 0.25 }); busy = true; }
    for (const batch of batches.values()) if (batch.update(frame)) busy = true;
    if (works?.update(frame)) busy = true;
    label();
    return busy;
  },
  dispose() { for (const batch of batches.values()) batch.dispose(); works?.dispose(); },
};

const board = document.getElementById("notes")!;
let written: HTMLDivElement[] | null = null;
function label() {
  written ??= notes.map(({ name, detail }) => {
    const div = document.createElement("div"), small = document.createElement("small");
    small.textContent = detail;
    div.append(name, small);
    board.append(div);
    return div;
  });
  notes.forEach(({ x, y }, i) => {
    const at = engine.camera.screenOf(CENTRE[0] + x / SCALE, CENTRE[1] + (y / SCALE) * DEEP, 0);
    written![i]!.style.transform = `translate(${Math.round(at.x)}px, ${Math.round(at.y)}px) translate(-50%, 0)`;
  });
}

engine.attach(document.getElementById("map")!);
if (query.has("freeze")) engine.freeze(number("freeze", 12));
engine.camera.jump({ x: CENTRE[0], y: CENTRE[1], scale: SCALE, pitch: PITCH, bearing: number("bearing", 0) });
const pages = build(innerWidth, innerHeight), inPond = (x: number, y: number) => ponds.some(([x0, y0, x1, y1]) => x > x0 && x < x1 && y > y0 && y < y1);
engine.scene.add(land(number("hex", 22), list("land", [LAND.crop, LAND.grass, LAND.shrub, LAND.mixed]), inPond));
engine.add(layer);
engine.ready();

document.getElementById("pages")!.replaceChildren(...[...pages, "?show=plants", "?show=stress"].map((href, i) => {
  const a = document.createElement("a");
  a.href = href;
  a.textContent = i < pages.length ? `Models ${i + 1}` : href.slice(6).replace(/^./, (c) => c.toUpperCase());
  if (href === (location.search || "?show=models&page=1")) a.setAttribute("aria-current", "page");
  return a;
}));

const middle = (all: number[]) => Number(all.sort((a, b) => a - b)[all.length >> 1]!.toFixed(2));

/** Median time in milliseconds to draw one picture, and to sort all copies again while the camera moves. */
function cost() {
  const gl = engine.renderer.getContext(), pixel = new Uint8Array(4), draw: number[] = [], sort: number[] = [];
  for (let i = 0; i < 14; i++) {
    const start = performance.now();
    engine.renderer.render(engine.scene, engine.camera.three);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
    if (i > 4) draw.push(performance.now() - start);
  }
  for (let i = 0; i < 90 && last; i++) {
    engine.camera.jump({ x: CENTRE[0] + (i % 5) * 0.001 });
    const start = performance.now();
    layer.update(last);
    if (i > 50) sort.push(performance.now() - start);
  }
  engine.camera.jump({ x: CENTRE[0] });
  engine.invalidate();
  return { milliseconds: middle(draw), sort: middle(sort), triangles: engine.stats.triangles, calls: engine.stats.calls };
}
Object.assign(window, { engine, bench: { cost, batches, places: [] } });
