/**
 * Line bench: every kind of line on made-up ground that is steeper than any real place, so weak joins show at once.
 * Open /src/dev/lines.html. `?mode=terminal` makes the ground flat.
 */
import { BufferGeometry, Float32BufferAttribute, Group, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, ShaderMaterial } from "three";
import { MapEngine } from "../map/engine/engine";
import { LARGE, SMALL, hexCorner, type HexGrid, type XY } from "../map/engine/geo";
import { LineSet, curve, type Line } from "../map/engine/lines";
import { SHADING, shared } from "../map/engine/shading";
import type { Frame, MapMode } from "../map/engine/types";

const query = new URLSearchParams(location.search);
const engine = new MapEngine();
const MIDDLE: XY = [0, 1500];

const height = (grid: HexGrid, cell: number) => {
  const [x, y] = grid.center(cell);
  const wave = Math.max(0, Math.sin((x - 60) / 95) * Math.cos((y - 1500) / 80) + 0.25) * 9;
  return 1 + wave + 1.4 * Math.abs(Math.sin(cell * 12.9898));
};
const world = {
  ground: (x: number, y: number) => ({ z0: height(LARGE, LARGE.cellAt(x, y)), z1: height(SMALL, SMALL.cellAt(x, y)) }),
};

/** Plain six-sided blocks at one level. */
function blocks(grid: HexGrid, level: 0 | 1) {
  const p: number[] = [], n: number[] = [];
  for (let k = 0; k < 6; k++) {
    const [ax, ay] = hexCorner(k), [bx, by] = hexCorner(k + 1), mx = Math.cos((k * Math.PI) / 3), my = Math.sin((k * Math.PI) / 3);
    p.push(0, 0, 1, ax, ay, 1, bx, by, 1, ax, ay, 1, ax, ay, 0, bx, by, 0, ax, ay, 1, bx, by, 0, bx, by, 1);
    n.push(0, 0, 1, 0, 0, 1, 0, 0, 1, mx, my, 0, mx, my, 0, mx, my, 0, mx, my, 0, mx, my, 0, mx, my, 0);
  }
  const base = new BufferGeometry().setAttribute("position", new Float32BufferAttribute(p, 3)).setAttribute("normal", new Float32BufferAttribute(n, 3));
  const at: number[] = [];
  for (let c = 0; c < grid.size; c++) {
    const [x, y] = grid.center(c);
    if (Math.abs(x - MIDDLE[0]) < 520 && Math.abs(y - MIDDLE[1]) < 380) at.push(x, y, height(grid, c), c % 97);
  }
  const g = new InstancedBufferGeometry().setAttribute("position", base.getAttribute("position")).setAttribute("normal", base.getAttribute("normal"));
  g.setAttribute("at", new InstancedBufferAttribute(new Float32Array(at), 4));
  const mesh = new Mesh(g, new ShaderMaterial({
    uniforms: shared,
    vertexShader: /* glsl */ `attribute vec4 at; varying vec3 vN; varying vec2 vW; varying float vS; uniform float uRelief, uDetail;
      void main() { vN = normal; vec3 w = vec3(at.xy + position.xy * ${grid.radius.toFixed(1)} * 0.985, position.z * at.z * uRelief - 0.02); vW = w.xy; vS = at.w;
        gl_Position = ${level ? "uDetail < 0.5" : "uDetail >= 0.5"} ? vec4(0.0, 0.0, 2.0, 1.0) : projectionMatrix * viewMatrix * vec4(w, 1.0); }`,
    fragmentShader: /* glsl */ `${SHADING} varying vec3 vN; varying vec2 vW; varying float vS;
      void main() { vec3 a = mix(vec3(0.030, 0.036, 0.034), vec3(0.036, 0.048, 0.038), hash1(vS)); gl_FragColor = vec4(shade(a, normalize(vN), 1.0), 1.0);
        #include <colorspace_fragment>
      }`,
  }));
  mesh.frustumCulled = false;
  return mesh;
}

const [mx, my] = MIDDLE;
const zig = (x: number, y: number, w: number, h: number, n: number): XY[] => Array.from({ length: n }, (_, i) => [x + (w * i) / (n - 1), y + (i % 2 ? h : 0)]);
const star = (x: number, y: number, r: number): XY[] => Array.from({ length: 11 }, (_, i) => [x + Math.sin((i * Math.PI) / 5) * (i % 2 ? r * 0.4 : r), y + Math.cos((i * Math.PI) / 5) * (i % 2 ? r * 0.4 : r)]);
const sweep = curve([[mx - 300, my - 120], [mx - 150, my + 40], [mx + 20, my - 60], [mx + 160, my + 90], [mx + 320, my + 20]]);

const thin: Line[] = [
  { id: "hair", points: [[mx - 320, my + 190], [mx + 320, my + 205]], color: "#8fa0ab", width: 1, opacity: 0.8 },
  { id: "north", points: [[mx - 330, my - 210], [mx - 322, my + 210]], color: "#8fa0ab", width: 1.25 },
  { id: "zigzag", points: zig(mx - 300, my + 130, 180, 26, 9), color: "#cdd6db", width: 1.5, opacity: 0.6 },
  { id: "star", points: star(mx + 250, my + 140, 42), color: "#e0a33a", width: 2 },
  { id: "pipe", points: curve([[mx - 300, my + 60], [mx - 100, my + 110], [mx + 80, my + 60], [mx + 200, my + 110]]), color: "#7d8b94", width: 1.6, flow: 14 },
  { id: "estimated", points: [[mx - 300, my - 20], [mx - 60, my + 20], [mx + 300, my - 34]], color: "#35d0e6", width: 2, evidence: "estimated" },
  { id: "illustrative", points: [[mx - 300, my - 40], [mx - 60, my], [mx + 300, my - 54]], color: "#35d0e6", width: 2.4, evidence: "illustrative" },
];
const wide: Line[] = [
  { id: "observed", points: sweep, color: "#35d0e6", width: 10, opacity: 0.6, flow: 16, casing: 3, fade: [30, 60] },
  { id: "crude", points: sweep.map(([x, y]) => [x + 10, y - 60]), color: "#c4683a", width: 9, opacity: 0.55, evidence: "estimated", casing: 3 },
  { id: "lane", points: sweep.map(([x, y]) => [x + 20, y - 100]), color: "#35d0e6", width: 7, opacity: 0.7, evidence: "illustrative", fade: 40 },
  { id: "sharp", points: [[mx + 60, my - 190], [mx + 150, my - 120], [mx + 170, my - 200], [mx + 260, my - 120], [mx + 262, my - 190]], color: "#9b82ea", width: 12, opacity: 0.5, glow: 6 },
];
const a = new LineSet(thin, { world }), b = new LineSet(wide, { world, lie: 1, bias: 6 }), object = new Group();
object.add(a.object, b.object);

engine.scene.add(blocks(LARGE, 0), blocks(SMALL, 1));
engine.ground = world.ground;
engine.add({ id: "bench", object, update: (f: Frame) => [a.update(f), b.update(f)].includes(true), dispose: () => { a.dispose(); b.dispose(); } });
engine.attach(document.getElementById("map")!);
engine.setMode((query.get("mode") ?? "hex") as MapMode, true);
if (query.has("freeze")) engine.freeze(Number(query.get("freeze")));
const show = (scale: number, pitch = 45, dx = 0, dy = 0, bearing = 0) => { engine.camera.jump({ x: mx + dx, y: my + dy, scale, pitch, bearing }); engine.invalidate(); };
show(2);
engine.ready();
Object.assign(window, { engine, show, sets: [a, b] });
