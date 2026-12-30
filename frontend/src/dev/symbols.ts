/**
 * Specimen page for the flat marks: every shape at seven sizes, and every state. Open /src/dev/symbols.html.
 *   ?land=%2314181b  colour of the ground   ?freeze=12  stand still   ?scale=2
 */
import { Color, Mesh, PlaneGeometry, ShaderMaterial } from "three";
import { MapEngine } from "../map/engine/engine";
import { shared } from "../map/engine/shading";
import { Symbols, type MapSymbol, type SymbolShape } from "../map/engine/symbols";
import type { Frame } from "../map/engine/types";

const query = new URLSearchParams(location.search), engine = new MapEngine(), SCALE = 2, MIDDLE = [0, 1500] as const;
const marks = new Symbols(200), ground = { z0: 0, z1: 0 };

/** Pixels from the middle of the page, right and up, to the map plane without tilt. */
const put = (x: number, y: number, look: Partial<MapSymbol> & Pick<MapSymbol, "shape" | "size">) =>
  marks.set(marks.count, { x: MIDDLE[0] + x / SCALE, y: MIDDLE[1] + y / SCALE, ground, ...look });

const SHAPES: SymbolShape[] = ["disc", "ring", "square", "diamond", "triangle", "dock", "bar", "storm", "cross"], SIZES = [6, 8, 10, 14, 20, 30, 44];
SHAPES.forEach((shape, row) => SIZES.forEach((size, i) => put(-560 + i * 62 + size / 2, 290 - row * 66, {
  shape, size, fill: "#8d98a1", outline: shape === "dock" || shape === "cross" ? null : "#d9e0e5", ...(shape === "bar" && { level: 0.62, tick: 0.45 }),
})));
const states: (Partial<MapSymbol> & Pick<MapSymbol, "shape" | "size">)[][] = [10, 18, 32].map((size) => [
  { shape: "disc", size, fill: "#c98a1e", fillOpacity: 0.35, outline: "#e8c07a" },
  { shape: "disc", size, fill: "#c98a1e", fillOpacity: 0.35, outline: "#e8c07a", gap: 0.12, width: 1.6 },
  { shape: "disc", size, fill: "#c98a1e", fillOpacity: 0.35, outline: "#e8c07a", gap: 0.4, width: 1.6 },
  { shape: "disc", size, fill: "#c98a1e", fillOpacity: 0.35, outline: "#e8c07a", highlight: 1 },
  { shape: "disc", size, fill: "#c98a1e", fillOpacity: 0.35, outline: "#e8c07a", alarm: 1 },
  { shape: "square", size, fill: "#1fa3b3", outline: "#8fdbe4", highlight: 0.6 },
  { shape: "triangle", size, fill: "#1fa3b3", outline: "#8fdbe4", highlight: 1, turn: Math.PI },
  { shape: "square", size, fill: "#1fa3b3", outline: "#8fdbe4", level: 0.4, tick: 0.7 },
  { shape: "dock", size, fill: "#a9b2b9", highlight: 1 },
]);
states.forEach((row, r) => row.forEach((look, i) => put(-60 + i * 72, 220 - r * 96, look)));
for (let i = 0; i < 14; i++) put(-40 + i * 24, -110 + 12 * Math.sin(i), { shape: "disc", size: 40 - i * 2.4, fill: "#8d98a1", fillOpacity: 0.5, outline: "#dfe4e7" });

const land = new Mesh(new PlaneGeometry(4000, 4000), new ShaderMaterial({
  uniforms: { uTone: { value: new Color(query.get("land") ?? "#14181b") } },
  vertexShader: "void main() { gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
  fragmentShader: "uniform vec3 uTone; void main() { gl_FragColor = vec4(uTone, 1.0);\n#include <colorspace_fragment>\n}",
}));
land.position.set(MIDDLE[0], MIDDLE[1], -1);
engine.scene.add(land);
engine.add({ id: "bench", object: marks.object, update: (f: Frame) => marks.update(f), dispose: () => marks.dispose() });
engine.attach(document.getElementById("map")!);
engine.setMode("terminal", true);
if (query.has("freeze")) engine.freeze(Number(query.get("freeze")));
engine.camera.jump({ x: MIDDLE[0], y: MIDDLE[1], scale: SCALE, pitch: 0, bearing: 0 });
engine.ready();
Object.assign(window, { engine, marks, shared });
