/**
 * Map bench: the engine alone, without the application around it. Open /src/dev/map.html.
 *   ?view=gulf      a place from `places.ts`; `home` by default
 *   ?mode=terminal  one of the four modes
 *   ?freeze=12      stops the clock at that second, so two pictures of one view match
 *   ?product=CRUDE  product for stocks and movements; DISTILLATE by default
 *   ?month=2026-01  month for the movements; the latest by default
 *   ?measure=days   what colours the regions in Terminal and Fundamentals: a name from `measures.ts`, or `none`; `normal` by default
 *   ?scenario=1     a made-up outage at the largest plant in Texas, to test how the map shows scenarios
 *   ?scenario=2     the same, and stocks change in every region while two ports and a storage site lose capacity
 *   ?storms=2005    storm tracks of that season; with &active=1 also a made-up system that is active now
 *   ?blank=P4       takes the stocks of a region away, to test "no data"
 *   ?week=120       plays ten years of history, stopped at that week
 *   ?select=ID      a selected refinery or refining centre, such as baytown-tx or centre:houston
 *   ?stress=1       draws made-up hexagons instead of the world, to measure what this graphics chip can handle
 * `tools/map_shots.py` drives this page through `window.bench`.
 */
import { BufferGeometry, Float32BufferAttribute, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, ShaderMaterial } from "three";
import { MapEngine } from "../map/engine/engine";
import { LARGE, hexCorner } from "../map/engine/geo";
import { PLACES, viewOf, type PlaceId } from "../map/engine/places";
import { SHADING, shared } from "../map/engine/shading";
import type { MapMode } from "../map/engine/types";
import { Inputs, type StormTrack } from "../map/inputs";
import { isMeasure, readMeasure } from "../map/measures";
import { buildScene } from "../map/scene";

const query = new URLSearchParams(location.search);
const engine = new MapEngine();
const inputs = new Inputs(() => engine.invalidate());

const ask = async (path: string) => (await fetch(`/api/${path}`)).json();

/** Fill the map from the API, as the application does. */
async function load() {
  const product = query.get("product") ?? "DISTILLATE", at = query.has("month") ? `&at=${query.get("month")}` : "";
  const [refineries, basins, gauges, network, summary] = await Promise.all([
    ask("map/refineries"), ask("map/basins"), ask(`map/gauges?product=${product}`), ask(`flows/network?product=${product}&scope=all&by_mode=true${at}`), ask(`regions?product=${product}`),
  ]);
  const runs = Object.fromEntries((summary.regions as { id: string; utilization?: { value: number | null } }[]).flatMap(({ id, utilization: u }) => (typeof u?.value === "number" ? [[id, u.value]] : [])));
  const measure = query.get("measure") ?? "normal";
  inputs.set({ product, refineries, basins, gauges, network, runs, measure: isMeasure(measure) ? readMeasure(measure, summary)?.map ?? null : null });
  if (query.has("blank")) inputs.set({ gauges: { ...gauges, gauges: gauges.gauges.map((g: { id: string }) => (g.id === query.get("blank") ? { ...g, stock: null, fill: null } : g)) } });
  if (query.has("storms")) inputs.set({ storms: await season(query.get("storms")!) });
  if (query.has("select")) inputs.set({ selected: { kind: "refinery", id: query.get("select")! } });
  if (query.has("week")) inputs.set({ playback: { data: await ask(`map/playback?product=${product}`), week: Number(query.get("week")) } });
  if (query.has("scenario")) {
    const plants = inputs.get("refineries")!.refineries.filter((r) => r.state === "TX").sort((a, b) => b.capacity_bcd - a.capacity_bcd);
    const gulf = inputs.get("gauges")!.gauges.find((g) => g.id === "P3")?.stock?.value ?? 0;
    // Less leaves the Gulf Coast by pipeline and for Europe, and Europe sends more to the East Coast.
    const moved = (id: string, by: number) => { const base: number = network.edges.find((e: { id: string }) => e.id === id)?.volume.value ?? 0; return { [id]: { base, scenario: Math.max(base + by, 0) } }; };
    const movements = { ...moved("P3>P1:pipeline", -120), ...moved("P3>TR:Northwest Europe", -90), ...moved("TR:Northwest Europe>P1", 60) };
    inputs.set({ scenario: { name: "Trial outage", outages: { [plants[0]!.id]: 1 }, stocks: { P3: { base: gulf, scenario: gulf * 0.93 } }, movements, limits: [] } });
    if (query.get("scenario") === "2") {
      const stocks = { P1: { base: 27.633, scenario: 23.078 }, P2: { base: 31.187, scenario: 31.139 }, P3: { base: 46.1, scenario: 53.28 }, P4: { base: 3.813, scenario: 3.81 }, P5: { base: 12.6, scenario: 11.99 } };
      const limits = [{ kind: "port", id: "houston", share: 0.4 }, { kind: "port", id: "long-beach", share: 0.25 }, { kind: "terminal", id: "bryan-mound", share: 0.6 }] as const;
      inputs.set({ scenario: { ...inputs.get("scenario")!, stocks, limits: [...limits] } });
    }
  }
}

/** The storms of one season, in the form that the application gives them to the map. */
async function season(year: string): Promise<StormTrack[]> {
  const { metadata, features } = await (await fetch("/geo/storms.json")).json();
  const past = features.filter((f: { properties: { year: number } }) => String(f.properties.year) === year).map(({ properties: p, geometry }: { properties: { id: string; name: string; times: string[]; wind_kt: number[] }; geometry: { coordinates: [number, number][] } }): StormTrack =>
    ({ id: p.id, name: p.name, active: false, source: metadata.source, points: p.times.map((time, i) => [...geometry.coordinates[i]!, p.wind_kt[i]!, time]) }));
  return query.has("active") ? [...past, { id: "TRIAL", name: "Trial system", active: true, source: "Made up for this test page", points: [[-88.2, 25.9, 95, "2026-09-08T15:00Z"]] }] : past;
}

function prism(): BufferGeometry {
  const p: number[] = [], n: number[] = [];
  const tri = (a: number[], b: number[], c: number[], na: number[], nb = na, nc = na) => { p.push(...a, ...b, ...c); n.push(...na, ...nb, ...nc); };
  for (let k = 0; k < 6; k++) {
    const [ax, ay] = hexCorner(k), [bx, by] = hexCorner(k + 1), i = 0.93;
    const mx = Math.cos((k * Math.PI) / 3), my = Math.sin((k * Math.PI) / 3), up = [0, 0, 1], bevel = [mx * 0.6, my * 0.6, 0.8], side = [mx, my, 0];
    tri([0, 0, 1], [ax * i, ay * i, 1], [bx * i, by * i, 1], up);
    tri([ax * i, ay * i, 1], [ax, ay, 0.93], [bx, by, 0.93], bevel);
    tri([ax * i, ay * i, 1], [bx, by, 0.93], [bx * i, by * i, 1], bevel);
    tri([ax, ay, 0.93], [ax, ay, 0], [bx, by, 0], side);
    tri([ax, ay, 0.93], [bx, by, 0], [bx, by, 0.93], side);
  }
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(p, 3));
  g.setAttribute("normal", new Float32BufferAttribute(n, 3));
  return g;
}

if (query.has("stress")) {
  const base = prism(), g = new InstancedBufferGeometry(), copies = Number(query.get("stress")) || 1;
  g.setAttribute("position", base.getAttribute("position"));
  g.setAttribute("normal", base.getAttribute("normal"));
  const at = new Float32Array(LARGE.size * 4);
  for (let c = 0; c < LARGE.size; c++) {
    const [x, y] = LARGE.center(c);
    at.set([x, y, 4 + 10 * Math.max(0, Math.sin(x / 310) * Math.cos(y / 270)) + 2 * Math.sin(c * 12.9), c % 97], c * 4);
  }
  g.setAttribute("at", new InstancedBufferAttribute(at, 4));
  g.instanceCount = LARGE.size;
  const material = new ShaderMaterial({
    uniforms: shared,
    vertexShader: /* glsl */ `attribute vec4 at; varying vec3 vN; varying vec2 vW; varying float vS;
      void main() { vN = normal; vec3 w = vec3(at.xy + position.xy * ${LARGE.radius.toFixed(1)}, position.z * at.z); vW = w.xy; vS = at.w; gl_Position = projectionMatrix * viewMatrix * vec4(w, 1.0); }`,
    fragmentShader: /* glsl */ `${SHADING} varying vec3 vN; varying vec2 vW; varying float vS;
      void main() { vec3 a = mix(vec3(0.030, 0.036, 0.040), vec3(0.036, 0.052, 0.038), hash1(vS)); gl_FragColor = vec4(haze(shade(a, normalize(vN), 1.0), vW), 1.0);
        #include <colorspace_fragment>
      }`,
  });
  for (let i = 0; i < copies; i++) {
    const mesh = new Mesh(g, material);
    mesh.frustumCulled = false;
    mesh.position.z = i * 0.01;
    engine.scene.add(mesh);
  }
}

/** Show a named place at once. */
function show(place: string) {
  engine.camera.jump(place in PLACES ? viewOf(place as PlaceId) : engine.camera.home());
  engine.invalidate();
}

/** Median time to draw one picture, in milliseconds. Reading one pixel back makes the browser wait for the graphics chip. */
function cost() {
  const gl = engine.renderer.getContext(), pixel = new Uint8Array(4), times: number[] = [];
  for (let i = 0; i < 14; i++) {
    const start = performance.now();
    engine.renderer.render(engine.scene, engine.camera.three);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
    if (i > 4) times.push(performance.now() - start);
  }
  return { milliseconds: Number(times.sort((a, b) => a - b)[4]!.toFixed(1)), triangles: engine.stats.triangles, calls: engine.stats.calls };
}

/**
 * Time in milliseconds that the graphics chip itself needs for one picture, by its own clock, or null where the browser does
 * not tell. It is the best of several tries: other programs use the same chip, and their work must not count.
 */
async function chip(tries = 12): Promise<number | null> {
  const gl = engine.renderer.getContext() as WebGL2RenderingContext, clock = gl.getExtension("EXT_disjoint_timer_query_webgl2");
  let best: number | null = null;
  for (let i = 0; clock && i < tries; i++) {
    const query_ = gl.createQuery();
    gl.beginQuery(clock.TIME_ELAPSED_EXT, query_);
    engine.renderer.render(engine.scene, engine.camera.three);
    gl.endQuery(clock.TIME_ELAPSED_EXT);
    gl.flush();
    for (let k = 0; k < 200 && !gl.getQueryParameter(query_, gl.QUERY_RESULT_AVAILABLE); k++) await new Promise((done) => setTimeout(done, 3));
    // The first pictures after a change of view still move data to the chip.
    if (i > 1 && gl.getQueryParameter(query_, gl.QUERY_RESULT_AVAILABLE) && !gl.getParameter(clock.GPU_DISJOINT_EXT)) best = Math.min(best ?? Infinity, gl.getQueryParameter(query_, gl.QUERY_RESULT) / 1e6);
    gl.deleteQuery(query_);
  }
  return best && Number(best.toFixed(1));
}

engine.attach(document.getElementById("map")!);
engine.setMode((query.get("mode") ?? "hex") as MapMode, true);
if (query.has("freeze")) engine.freeze(Number(query.get("freeze")));
show(query.get("view") ?? "home");
const loaded = query.has("stress") ? Promise.resolve(engine.ready()) : Promise.all([buildScene(engine, inputs), load()]);
Object.assign(window, { engine, inputs, bench: { show, cost, chip, loaded, places: Object.keys(PLACES) } });
