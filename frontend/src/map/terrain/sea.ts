import { ClampToEdgeWrapping, DataTexture, DataUtils, Group, HalfFloatType, LinearFilter, Mesh, PlaneGeometry, RGFormat, ShaderMaterial } from "three";
import { EXTENT, INSETS, LARGE } from "../engine/geo";
import { shared } from "../engine/shading";
import type { Layer } from "../engine/types";
import type { Cells, Tables } from "./cells";
import { TERRAIN, real, tables } from "./glsl";
import type { Stage } from "./index";
import { WATER, waterUniforms } from "./water";

const PIXEL = 8; // km for each pixel of the depth picture

/** Lines of equal depth in metres. Between them the sea floor is one sheet of the model, so depth can be read as on a chart. */
const SHEETS = [50, 200, 1000, 2500] as const;
/** The frames of Alaska and Hawaii as trays set into the sea: middle and half size, in km. `flat/borders.ts` draws the same outline. */
const TRAYS = INSETS.map(({ rect: [x0, y0, x1, y1] }) => [(x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + LARGE.radius, (y1 - y0) / 2]).map(([x, y, wide, high]) => [x!, y! + LARGE.radius / 2, wide!, high! + LARGE.radius / 2]);

/** The sea: one flat sheet. Depth gives its tone, and the shore follows the hexagons at both levels of detail. */
export function createSea(stage: Stage): Layer {
  const width = EXTENT.x1 - EXTENT.x0, height = EXTENT.y1 - EXTENT.y0, beyond = 3;
  const sheet = new PlaneGeometry(width * beyond, height * beyond);
  const material = new ShaderMaterial({
    uniforms: { ...shared, ...tables(stage.cells), ...waterUniforms(stage) },
    vertexShader: /* glsl */ `
      ${TERRAIN}
      varying vec2 vWorld;
      void main() {
        vWorld = position.xy + ORIGIN + vec2(${width / 2}.0, ${height / 2}.0);
        gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, SEA_Z * uRelief - 0.02, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      ${TERRAIN}
      ${WATER}
      varying vec2 vWorld;
      const vec4 SHEET = vec4(${SHEETS.map((m) => real(Number(depthTone(m).toFixed(4)))).join(", ")});

      float depthAt(vec2 p) { return textureLod(uDepth, (p - ORIGIN) / (ORIGIN_FAR - ORIGIN), 0.0).r; }

      /** Km to the edge of the nearest tray, negative inside. */
      float trayAt(vec2 p) {
        ${TRAYS.map((t, i) => `vec2 q${i} = abs(p - vec2(${real(t[0]!)}, ${real(t[1]!)})) - vec2(${real(t[2]!)}, ${real(t[3]!)});`).join("\n        ")}
        return min(max(q0.x, q0.y), max(q1.x, q1.y));
      }

      /** Rim, foam and joints for one size of hexagon. The rim is as wide as suits a hexagon of radius rim_. \`shore\` marks its edges with land beside them. */
      vec3 beside(vec3 color, ivec2 c, uint shore, float radius, float rim_, float near, float px) {
        vec2 at = vWorld - hexCenter(c, radius);
        float edge = edgeAt(at, radius);
        color *= 1.0 + uRelief * near * (0.10 * (random(uvec2(c), 5u) - 0.5) - 0.34 * fineLine(edge, 0.02 * radius, px));
        return rim(color, vWorld, shoreAt(at, shore, radius), rim_, px, uRelief);
      }

      void main() {
        vec2 look = floorAt(vWorld);
        float px = length(vec2(length(dFdx(vWorld)), length(dFdy(vWorld)))) * 0.72, near = smoothstep(0.02, 0.5, look.g);
        vec3 wave = waves(vWorld);
        // The floor goes down in sheets with a clear edge. An edge that faces the sun catches light, any other throws shade on
        // the next sheet. Close up the picture of the depths is too coarse for that, and the floor is smooth again.
        float cut = 1.0 - smoothstep(2.2, 4.5, uScale), rim_ = 0.0;
        vec4 past = (look.r - SHEET) / max(fwidth(look.r), 2e-5), over = clamp(past + 0.5, 0.0, 1.0);
        vec4 shade_ = over * exp(-max(past, 0.0) / 11.0), lip = clamp(1.1 - abs(past + 0.7), 0.0, 1.0);
        float edge = dot(shade_ + lip, vec4(1.0));
        if (cut * edge > 0.02) {
          vec2 fall = vec2(depthAt(vWorld + vec2(12.0, 0.0)) - depthAt(vWorld - vec2(12.0, 0.0)), depthAt(vWorld + vec2(0.0, 12.0)) - depthAt(vWorld - vec2(0.0, 12.0)));
          float lee = 0.5 - 0.5 * dot(fall / (length(fall) + 2e-3), normalize(uSun.xy));
          rim_ = dot(lip, vec4(mix(0.34, 0.12, lee))) - dot(shade_, vec4(mix(0.10, 0.30, lee)));
        }
        float deep = mix(look.r, dot(over, vec4(0.25)) * 0.9 + 0.1 * look.r, 0.62 * cut);
        vec3 color = mix(mix(uShallow, uShelf, smoothstep(0.0, 0.42, deep)), uDeep, smoothstep(0.38, 0.95, deep));
        color *= (1.0 + 0.16 * wave.x) * (1.0 + cut * uRelief * rim_);
        // The trays lie a little lower than the sea around them.
        float tray = trayAt(vWorld);
        color *= 1.0 - uRelief * (tray < 0.0 ? 0.10 + 0.30 * exp(tray / (10.0 / uScale)) : 0.0);
        vec3 normal = normalize(vec3(wave.yz * 0.5, 1.0));

        ivec2 l = hexAt(vWorld, LARGE_R), s = hexAt(vWorld, SMALL_R);
        uvec4 small = uDetail > 0.0 ? smallCell(s) : uvec4(0u);
        // Out at sea there are no small hexagons. There the large ones stay, but only along land that stays large too.
        bool isNear = exists(small);
        float fine = smoothstep(0.0, 1.0, uDetail);
        uvec4 large = largeCell(l);
        vec3 large_ = fine < 1.0 ? beside(color, l, shoreOf(large), LARGE_R, LARGE_R, near, px) : color;
        vec3 small_ = fine > 0.0 ? beside(color, isNear ? s : l, isNear ? shoreOf(small) : largeShoreOf(large), isNear ? SMALL_R : LARGE_R, SMALL_R, near, px) : color;
        color = shade(mix(large_, small_, fine), normal, 1.0);
        // A hint of the bright evening sky, low in the west.
        color += uSkyColor * 0.012 * smoothstep(0.1, 1.0, dot(normalize(vWorld - uFocus + 1e-3), normalize(uSun.xy))) * length(vWorld - uFocus) / uReach;
        color = haze(color, vWorld);
        // In the west the sea runs on. Towards the other edges all of it fades with the land that ends there: beyond them the
        // depth picture only repeats its last row, and the sea would show it as stripes.
        float inside = min(ORIGIN_FAR.x - vWorld.x + 120.0, min(ORIGIN_FAR.y - vWorld.y, vWorld.y - ORIGIN.y));
        color = mix(color, fadeOut(color, vWorld), max(smoothstep(0.0, 0.3, look.g), 1.0 - smoothstep(60.0, 520.0, inside)));
        // Eight bits are too few for such dark, smooth tones. A little fixed noise hides the steps.
        gl_FragColor = vec4(color, 1.0);
        #include <colorspace_fragment>
        gl_FragColor.rgb += (hash2(gl_FragCoord.xy) - 0.5) / 255.0;
      }`,
  });
  const mesh = new Mesh(sheet, material), object = new Group(), late = new Group();
  mesh.frustumCulled = false;
  // Drawn after the land, so the chip skips every pixel that land already covers.
  late.renderOrder = 5.5;
  late.add(mesh);
  object.add(late);
  return {
    id: "sea", object,
    // Waves only move while something else keeps the map alive: a sea alone must not cost anything.
    update() {},
    dispose() { sheet.dispose(); material.dispose(); },
  };
}

/** Tone for a depth in metres: 0 at the shore, about a half at the edge of the shelf, 1 in the deep ocean. */
export const depthTone = (metres: number) => Math.min(1, Math.log2(1 + Math.max(metres, 0) / 12) / 8.4);

/** A soft picture of the sea floor: red is depth, green is how close land is. */
export function depthPicture({ large, small }: Tables): DataTexture {
  const w = Math.ceil((EXTENT.x1 - EXTENT.x0) / PIXEL), h = Math.ceil((EXTENT.y1 - EXTENT.y0) / PIXEL);
  const sum = new Float32Array(w * h), weight = new Float32Array(w * h);
  const splash = (cells: Cells, reach: number, power: number) => {
    const { grid } = cells, r = Math.ceil(reach / PIXEL);
    for (let c = 0; c < grid.size; c++) {
      if (!cells.has[c] || cells.cover[c] === 3) continue;
      const water = cells.isWater(c);
      // Nobody sees the sea under dry land.
      if (!water && !cells.isShore(c)) continue;
      const [x, y] = grid.center(c), px = (x - EXTENT.x0) / PIXEL - 0.5, py = (y - EXTENT.y0) / PIXEL - 0.5;
      const tone = water ? depthTone(-cells.elev[c]!) : 0, strong = power * (water ? 1 : 0.25);
      const [i0, i1] = [Math.max(0, Math.round(px) - r), Math.min(w - 1, Math.round(px) + r)];
      for (let j = Math.max(0, Math.round(py) - r); j <= Math.min(h - 1, Math.round(py) + r); j++) {
        for (let i = i0; i <= i1; i++) {
          const d = (((i - px) ** 2 + (j - py) ** 2) * PIXEL * PIXEL) / (reach * reach);
          if (d >= 1) continue;
          const k = strong * (1 - d) ** 2;
          sum[j * w + i]! += k * tone;
          weight[j * w + i]! += k;
        }
      }
    }
  };
  splash(large, 58, 1);
  splash(small, 21, 3);
  const land = new Float32Array(w * h);
  for (let j = 0; j < h; j++) {
    for (let i = 0; i < w; i++) {
      // The picture is blurred afterwards, so one place for each block of nine pixels is enough.
      if (i % 3 || j % 3) { land[j * w + i] = land[(j - (j % 3)) * w + i - (i % 3)]!; continue; }
      const c = large.grid.cellAt(EXTENT.x0 + (i + 1.5) * PIXEL, EXTENT.y0 + (j + 1.5) * PIXEL);
      land[j * w + i] = c >= 0 && !large.isWater(c) ? 1 : 0;
    }
  }
  // The hexagons must not show in the lines of equal depth.
  const [depths, weights] = [sum, weight].map((picture) => blur(blur(picture, w, h, 2), w, h, 2)) as [Float32Array, Float32Array];
  // Half floats: the sea floor falls so slowly that lines of equal depth would show the steps of single bytes.
  const close = blur(blur(land, w, h, 9), w, h, 9), data = new Uint16Array(w * h * 2);
  for (let k = 0; k < w * h; k++) {
    data[k * 2] = DataUtils.toHalfFloat(weights[k]! > 1e-4 ? depths[k]! / weights[k]! : 1);
    data[k * 2 + 1] = DataUtils.toHalfFloat(Math.min(1, close[k]!));
  }
  const texture = new DataTexture(data, w, h, RGFormat, HalfFloatType);
  texture.minFilter = texture.magFilter = LinearFilter;
  texture.wrapS = texture.wrapT = ClampToEdgeWrapping;
  texture.unpackAlignment = 1;
  texture.needsUpdate = true;
  return texture;
}

/** Mean over a square of 2r + 1 pixels, by running sums. */
function blur(source: Float32Array, w: number, h: number, r: number): Float32Array {
  const pass = (from: Float32Array, count: number, lines: number, step: number, next: number) => {
    const to = new Float32Array(from.length);
    for (let l = 0; l < lines; l++) {
      let run = 0;
      for (let i = -r; i <= r; i++) run += from[l * next + Math.min(Math.max(i, 0), count - 1) * step]!;
      for (let i = 0; i < count; i++) {
        to[l * next + i * step] = run / (2 * r + 1);
        run += from[l * next + Math.min(i + r + 1, count - 1) * step]! - from[l * next + Math.max(i - r, 0) * step]!;
      }
    }
    return to;
  };
  return pass(pass(source, w, h, 1, w), h, w, w, 1);
}
