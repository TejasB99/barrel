import { Color, Float32BufferAttribute, Group, InstancedBufferGeometry, Mesh, ShaderMaterial, Uint16BufferAttribute, Vector2 } from "three";
import { FROM, appear } from "../engine/detail";
import { SMALL, type XY } from "../engine/geo";
import { SHADOW, SHADOW_STRENGTH, shared } from "../engine/shading";
import type { Layer } from "../engine/types";
import { COVER } from "../engine/world";
import { PLANT } from "../palette";
import { ease, random, wide, type Cells } from "./cells";
import { TERRAIN, tables } from "./glsl";
import type { Stage } from "./index";
import { LIE } from "./lie";
import { InView, blocksOf } from "./view";

/** What a clump is made of. The shader knows the shape behind each number. */
const KIND = { conifer: 0, broadleaf: 1, scrub: 2, rocks: 3, cactus: 4 } as const;
/** Low plants on open ground, by cover: which, and the share of the ground they take. */
const LOW: Readonly<Record<number, readonly [number, number]>> = {
  [COVER.shrub]: [KIND.scrub, 0.5], [COVER.desert]: [KIND.rocks, 0.26], [COVER.wetland]: [KIND.scrub, 0.2], [COVER.grass]: [KIND.scrub, 0.08],
};
const SPOTS = 64, CAPACITY = 24000;
/** Crowns in a clump. Conifers are slim, so it takes more of them to close a wood. */
const CONIFERS = 8, OTHERS = 5;
/** Low plants and rocks appear from here on. Any smaller, they would be black specks. */
const LOW_FROM = 2.2;
const AREA = 1.5 * Math.sqrt(3) * SMALL.radius ** 2;
/** Shadows of trees come in from here on, over a range of a third. From farther away they would be thinner than a pixel. */
const SHADOWS_FROM = 1.3;
/** Below this scale crowns are so small that four sides are enough. */
const TINY_UNTIL = 1.6;
/** From this scale on, crowns are large enough to have a round shape. */
const NEAR_FROM = 3;
/** The list of clumps is made again when the scale has changed by this factor. In between, clumps grow in place. */
const STEP = Math.log(1.14);

/** Width in km of a clump. As the reader comes closer, clumps shrink on the ground, grow on the screen and multiply. */
export const clumpKm = (scale: number) => 17 / scale ** 0.67;
/** Clumps on a small hexagon that is all forest. */
export const clumpCount = (scale: number) => Math.min(AREA / (0.88 * clumpKm(scale) ** 2), SPOTS);

/** Trees, scrub and rocks in small clumps that stand on tiles and on mountain sides, each with a flat shadow. */
export function createPlants({ cells, lie, sight }: Stage): Layer {
  const object = new Group(), early = new Group();
  // Drawn before the tiles, so the chip skips the ground behind a tree.
  early.renderOrder = 1.7;
  object.add(early);
  const { grid } = cells.small, share = shares(cells.small), growing: number[] = [];
  share.all.forEach((v, c) => { if (v) growing.push(c); });
  const blocks = blocksOf(growing, (c) => grid.center(c), 64, 14, 40), conifers = new InView(blocks, CAPACITY), others = new InView(blocks, CAPACITY);
  const uniforms = {
    ...shared, ...tables(cells), ...lie.uniforms,
    uSpots: { value: scatter(SPOTS).map(([x, y]) => new Vector2(x, y)) }, uClump: { value: 1 }, uCount: { value: 1 }, uShown: { value: 1 }, uRound: { value: 1 },
    uPaint: { value: [PLANT.conifer, PLANT.broadleaf, PLANT.scrub, PLANT.boulder, PLANT.cactus].map((hex) => new Color(hex)) },
  };
  const solid = new ShaderMaterial({ uniforms, vertexShader: VERTEX, fragmentShader: FRAGMENT });
  const shadow = new ShaderMaterial({ uniforms, defines: { IS_SHADOW: 1 }, vertexShader: VERTEX, fragmentShader: SHADE, ...SHADOW });
  const copies = (list: InView, crowns: number, isNear: boolean, sectors: number, material: ShaderMaterial, group: Group) => {
    const g = new InstancedBufferGeometry(), { point, index } = clump(crowns, isNear, sectors);
    g.setAttribute("point", new Float32BufferAttribute(point, 3));
    g.setAttribute("aId", list.ids);
    g.setIndex(new Uint16BufferAttribute(index, 1));
    const mesh = new Mesh(g, material);
    mesh.frustumCulled = false;
    group.add(mesh);
    return { mesh, g };
  };
  const slim = { tiny: copies(conifers, CONIFERS, false, 4, solid, early), solid: copies(conifers, CONIFERS, false, 5, solid, early), shadow: copies(conifers, CONIFERS, false, 3, shadow, object) };
  const round = { tiny: copies(others, OTHERS, false, 4, solid, early), solid: copies(others, OTHERS, false, 5, solid, early), near: copies(others, OTHERS, true, 5, solid, early), shadow: copies(others, OTHERS, false, 4, shadow, object) };
  const all = [...Object.values(slim), ...Object.values(round)];

  /** Clumps on a hexagon that is all forest, and whether low plants are large enough to be seen. */
  let most = 0, hasLow = false;
  const choose = (isConifer: boolean) => (cell: number, out: Uint32Array, n: number) => {
    const full = share.all[cell]!, limit = (most * full) / 31, start = turnOf(grid.cols, cell);
    for (let k = 0; k < SPOTS && k + start < limit; k++) {
      const kind = kindOf(cells.small, share, cell, k);
      if ((kind === KIND.conifer) === isConifer && (hasLow || kind < KIND.scrub)) out[n++] = cell | (k << 18) | (kind << 24) | (full << 27);
    }
    return n;
  };
  const chooseConifers = choose(true), chooseOthers = choose(false);

  return {
    id: "plants", object,
    update(frame) {
      const { scale } = frame, shown = frame.shown("plants") * appear(scale, FROM.trees);
      uniforms.uShown.value = shown;
      if (!shown) { for (const { mesh } of all) mesh.visible = false; return; }
      const step = Math.ceil(Math.log(scale) / STEP), thin = frame.quality === "low" ? 0.5 : 1;
      most = clumpCount(Math.exp(step * STEP)) * thin;
      hasLow = scale > LOW_FROM;
      uniforms.uClump.value = clumpKm(scale);
      uniforms.uCount.value = clumpCount(scale) * thin;
      uniforms.uRound.value = Math.min(Math.max(Math.log(scale / NEAR_FROM) / Math.log(1.3), 0), 1);
      const view = sight(frame), rule = (step + 1024) * 4 + Number(hasLow) * 2 + Number(thin === 1), casts = scale > SHADOWS_FROM && frame.quality !== "low", isNear = scale > NEAR_FROM, isTiny = scale < TINY_UNTIL;
      const some = conifers.update(view, rule, chooseConifers), rest = others.update(view, rule, chooseOthers);
      const draw = ({ mesh, g }: (typeof all)[number], count: number, isOn: boolean) => { g.instanceCount = count; mesh.visible = isOn && count > 0; };
      draw(slim.tiny, some, isTiny); draw(slim.solid, some, !isTiny); draw(slim.shadow, some, casts);
      draw(round.tiny, rest, isTiny); draw(round.solid, rest, !isTiny && !isNear); draw(round.near, rest, isNear); draw(round.shadow, rest, casts);
    },
    dispose() { for (const { g } of all) g.dispose(); solid.dispose(); shadow.dispose(); },
  };
}

interface Shares { /** Share of the ground with trees, 0 to 1. */ wood: Float32Array; /** Ground with any plants, in steps of 1/31. */ all: Uint8Array }

function shares(cells: Cells): Shares {
  const n = cells.grid.size, wood = new Float32Array(n), all = new Uint8Array(n);
  for (let c = 0; c < n; c++) {
    if (!cells.has[c] || cells.isWater(c) || cells.cover[c] === COVER.foreign || cells.cover[c] === COVER.ice) continue;
    const [x, y] = cells.grid.center(c);
    // Slow noise gathers trees into groves with glades between, as real forests have them.
    const w = Math.min(Math.max((cells.trees[c]! - 0.1) * 1.75, 0), 1) * (cells.cover[c] === COVER.urban ? 0.3 : 1) * (0.62 + 0.5 * ease(wide(x, y, 58, 61)));
    wood[c] = w;
    all[c] = Math.round(31 * Math.min(1, w + (LOW[cells.cover[c]!]?.[1] ?? 0) * (1 - w)));
  }
  return { wood, all };
}

/** Which kind stands on spot k of a hexagon. */
function kindOf(cells: Cells, { wood, all }: Shares, c: number, k: number): number {
  const cover = cells.cover[c]!, dice = random(c * SPOTS + k, 51), [low] = LOW[cover] ?? [KIND.broadleaf], [x, y] = cells.grid.center(c);
  if (dice * all[c]! > wood[c]! * 31) return low === KIND.rocks && isSonoran(x, y) && random(c * SPOTS + k, 52) < 0.6 ? KIND.cactus : low;
  // The west has conifers almost everywhere, the north-east has some.
  const elsewhere = x < -650 ? 0.92 : y > 2250 ? 0.45 : 0.14;
  const conifers = cover === COVER.evergreen ? 0.94 : cover === COVER.mixed ? 0.5 : cover === COVER.deciduous ? Math.min(elsewhere, 0.4) * 0.5 : elsewhere;
  return random(c * SPOTS + k, 53) < conifers ? KIND.conifer : KIND.broadleaf;
}

/** Tall cacti grow in the Sonoran Desert only: southern Arizona and the corner of California beside it. */
const isSonoran = (x: number, y: number) => x > -1760 && x < -1270 && y > 1080 && y < 1420;

/** Where in the queue the first clump of a hexagon stands, so that neighbours never get one at the same moment. The shader does the same. */
const turnOf = (cols: number, c: number) => (0.7548776662 * (c % cols) + 0.569840291 * Math.floor(c / cols)) % 1;

/**
 * Points in a hexagon of radius 1. However many of the first are used, they are spread evenly, also across the borders of
 * hexagons that use the same points (a sequence by Martin Roberts, 2018).
 */
export function scatter(count: number): XY[] {
  const s = Math.sqrt(3), out: XY[] = [];
  for (let k = 0; k < count; k++) {
    const u = (0.5 + k * 0.7548776662) % 1, v = (0.5 + k * 0.569840291) % 1;
    let best: XY = [9, 9];
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
      const p: XY = [s * (u - i) + (s / 2) * (v - j), 1.5 * (v - j)];
      if (Math.hypot(...p) < Math.hypot(...best)) best = p;
    }
    out.push(best);
  }
  return out;
}

/** The crowns of one clump: for each corner the number of the crown, its ring (2 is the tip) and its angle. */
function clump(crowns: number, isNear: boolean, sectors: number): { point: number[]; index: number[] } {
  const point: number[] = [], index: number[] = [], rings = isNear ? [0, 1] : [0];
  for (let crown = 0; crown < crowns; crown++) {
    const first = point.length / 3, tip = first + rings.length * sectors;
    rings.forEach((ring, r) => {
      for (let i = 0; i < sectors; i++) {
        point.push(crown, ring, ((i + r * 0.5) * 2 * Math.PI) / sectors);
        const a = first + r * sectors + i, b = first + r * sectors + ((i + 1) % sectors);
        if (r === rings.length - 1) index.push(a, b, tip);
        else index.push(a, b, a + sectors, b, b + sectors, a + sectors);
      }
    });
    point.push(crown, 2, 0);
  }
  return { point, index };
}

const VERTEX = /* glsl */ `
${TERRAIN}
${LIE}
attribute vec3 point;
attribute uint aId;
uniform vec2 uSpots[${SPOTS}];
uniform vec3 uPaint[5];
uniform float uClump, uCount, uShown, uRound;
varying vec3 vWorld, vRound;
varying float vOpen;
flat varying vec4 vTone;  // colour; light that arrives

mat2 turned(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

void main() {
  int cell_ = int(aId & 0x3ffffu), k = int(aId >> 18 & 63u), kind = int(aId >> 24 & 7u), crown = int(point.x), ring = int(point.y);
  ivec2 home = ivec2(cell_ % SMALL_SIZE.x, cell_ / SMALL_SIZE.x);
  uvec2 one = uvec2(cell_, k), seed = uvec2(cell_, k * 8 + crown + 1);
  vec4 r = vec4(random(seed, 42u), random(seed, 43u), random(seed, 44u), random(seed, 45u));

  // The clump: where it stands, and how far it has grown
  vec2 spot = turned(1.0471976 * floor(6.0 * random(uvec2(cell_, 0), 41u))) * uSpots[k];
  vec2 middle = hexCenter(home, SMALL_R) + spot * SMALL_R;
  // Clumps differ in size, and each strays a little from its spot
  float clump = uClump * (0.80 + 0.45 * random(one, 49u));
  middle += (vec2(random(one, 54u), random(one, 55u)) - 0.5) * 0.45 * uClump;
  float start = float(k) + fract(0.7548776662 * float(home.x) + 0.569840291 * float(home.y));
  float queue = uCount * float(aId >> 27) / 31.0, grown = smoothstep(start, start * 1.3 + 0.25 * min(queue, 1.0), queue) * uShown;
  if (kind > 1) grown *= smoothstep(${LOW_FROM.toFixed(1)}, ${(LOW_FROM * 1.5).toFixed(1)}, uScale);

  // The crown: place, half widths and height, in clump widths
  bool isTree = kind < 2, isCone = kind == 0, isLast = crown == (isCone ? ${CONIFERS - 1} : ${OTHERS - 1});
  float spin = 6.2831853 * random(one, 46u), around = spin + (float(crown) + 0.5 * (r.x - 0.5)) * (isCone ? ${((2 * Math.PI) / (CONIFERS - 1)).toFixed(7)} : ${((2 * Math.PI) / (OTHERS - 1)).toFixed(7)});
  vec2 way = vec2(cos(around), sin(around)), place = vec2(0.0);
  vec3 size;
  if (isTree) {
    float w = 0.165 + 0.075 * r.z;
    if (isCone) {
      // The largest stands in the middle, the others in two rings around it.
      if (isLast) w *= 1.15; else place = ((crown & 1) == 0 ? 0.24 + 0.08 * r.y : 0.42 + 0.08 * r.y) * way;
      size = vec3(w * 0.88, w * 0.88, w * 2.6);
    } else {
      if (!isLast) place = (0.25 + 0.10 * r.y) * way;
      size = vec3(w * 1.3, w * 1.3, w * 1.65);
    }
  } else if (kind == 2) {
    if (!isLast) place = (0.30 + 0.12 * r.y) * way;
    size = vec3(vec2(0.055 + 0.04 * r.z), 0.07 + 0.03 * r.w);
  } else {
    if (crown > 0) place = (0.12 + 0.26 * r.y) * way;
    float w = crown == 0 ? 0.095 + 0.04 * r.z : 0.03 + 0.04 * r.z;
    size = vec3(w * 1.25, w, w * (0.8 + 0.5 * r.w));
    if (kind == 4 && crown < 3) size = vec3(0.032, 0.032, 0.19 + 0.09 * r.z);
  }

  // The ground under the crown: a tile, or the mountain on it
  vec2 foot = middle + place * clump;
  ivec2 big = hexAt(foot, LARGE_R), little = hexAt(foot, SMALL_R);
  uvec4 large = largeCell(big), small = uDetail > 0.0 ? smallCell(little) : uvec4(0u);
  bool isFine = uDetail > 0.5 && exists(small);
  uvec4 cell = isFine ? small : large;
  bool isHilly = reliefOf(cell) > 0;
  float wide = size.y * clump;

  // Nothing stands in water, abroad, on snow, in a river or on the ground of a site, and no tree above the tree line
  gl_Position = vec4(0.0, 0.0, 2.0, 1.0); // Behind everything: nothing is drawn.
  if (isWater(cell) || isForeign(cell)) return;
  #ifdef IS_SHADOW
    if (!isTree && uScale < 4.0) return;
  #endif
  vec3 clear = clearAt(foot);
  float real_ = realAt(foot, 0.0), aboveSnow = real_ - snowLine(foot);
  grown *= (1.0 - siteIn(clear, wide, 1.18)) * step(clear.x, 1.0 - (0.7 + wide) / 9.0) * (1.0 - smoothstep(-0.35, -0.15, aboveSnow));
  if (isTree) {
    grown *= 1.0 - smoothstep(-0.62, -0.42, aboveSnow);
    // The crests of high ranges stay open.
    if (isHilly) grown *= 1.0 - 0.8 * smoothstep(0.32, 0.60, real_ - realAt(foot, 4.0) + 0.16 * (r.w - 0.5));
  }
  if (grown <= 0.02) return;

  // Nor on a cliff
  vec4 lie = lieAt(foot);
  vec2 tilt = lie.xy * 8.0 * (1.0 + uTaller) * uRanges;
  float steep = isHilly ? length(tilt) : 0.0, ground = exists(small) ? smallTop(little, small) : topOf(large);
  grown *= 1.0 - smoothstep(1.9, 3.2, steep);
  if (grown <= 0.02) return;
  if (isHilly) ground = max(ground, sheetAt(foot, foot - hexCenter(isFine ? little : big, isFine ? SMALL_R : LARGE_R), isFine ? SMALL_R : LARGE_R, endsOf(cell), topOf(cell), isFine ? uFacets.y : uFacets.x) - 0.12);
  // On a slope a crown stands a little in the ground, or its lower side would float.
  ground -= min(0.45 * wide * steep, 0.35 * size.z * clump);

  // Its shape: a ring near the ground, a ring halfway up, and the tip
  float angle = point.z + 6.2831853 * r.w, rough = 0.84 + 0.32 * random(seed, uint(47 + int(point.z * 2.0) + ring * 13));
  vec2 dir = vec2(cos(angle), sin(angle));
  vec2 form;  // radius, height
  vec3 round_;
  if (ring == 2) { form = vec2(0.0, 1.0); round_ = vec3(0.0, 0.0, 1.0); }
  else if (ring == 0) { form = isCone ? vec2(1.0, 0.07) : kind == 4 && crown < 3 ? vec2(1.0, 0.0) : isTree ? vec2(0.94, mix(0.30, 0.16, uRound)) : vec2(1.0, 0.0); round_ = vec3(dir, isCone ? 0.35 : 0.2); }
  else {
    vec2 line = mix(vec2(0.94, 0.30), vec2(0.0, 1.0), 0.5), full = kind == 4 && crown < 3 ? vec2(0.95, 0.92) : isTree ? vec2(0.80, 0.70) : vec2(0.72, 0.72);
    form = isCone ? vec2(0.50, 0.50) : mix(line, full, isTree ? uRound : 1.0);
    round_ = vec3(dir * (isCone ? 1.0 : 0.62), isCone ? 0.45 : 0.75);
  }
  vec2 side = dir * form.x * rough * size.xy;
  vec3 world = vec3(foot + side * clump * grown, (ground + form.y * size.z * clump * grown) * uRelief);

  vRound = round_;
  // From far away crowns are small, and strong contrast would make them specks.
  float calm = smoothstep(1.6, 0.4, uScale);
  vOpen = isTree ? mix(mix(0.36, 0.6, calm), mix(1.15, 1.0, calm), form.y) : mix(0.8, 1.1, form.y);
  vec3 paint = uPaint[kind == 4 && crown > 2 ? 3 : kind];
  float vary = random(one, 48u);
  paint *= 0.80 + 0.34 * r.y + 0.22 * (vary - 0.5);
  if (kind == 1) paint *= mix(vec3(1.0), vec3(1.07, 1.0, 0.88), smoothstep(0.55, 1.0, vary));
  // A wood on the far side of a ridge is darker as a whole. So the ridge can still be read under its trees.
  float side_ = clamp(dot(normalize(vec3(-2.0 * tilt, 1.0)), uSun) / uSun.z, 0.4, 1.3);
  vTone = vec4(mix(paint, toneOf(cell), isTree ? mix(0.25, 0.45, calm) : 0.4) * mix(1.0, side_, 0.75), mix(0.25, 1.0, lie.z));
  #ifdef IS_SHADOW
    world = shadowAt(world, (ground + 0.03) * uRelief);
  #endif
  vWorld = world;
  gl_Position = projectionMatrix * viewMatrix * vec4(world, 1.0);
}`;

const FRAGMENT = /* glsl */ `
${TERRAIN}
varying vec3 vWorld, vRound;
varying float vOpen;
flat varying vec4 vTone;
void main() {
  vec3 facet = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
  vec3 color = shade(vTone.rgb, normalize(mix(normalize(vRound), facet, 0.4)), vOpen, vTone.a);
  gl_FragColor = vec4(fadeOut(haze(color, vWorld.xy), vWorld.xy), 1.0);
  #include <colorspace_fragment>
}`;

const SHADE = /* glsl */ `
${TERRAIN}
uniform float uShown;
void main() { gl_FragColor = vec4(0.004, 0.007, 0.012, ${SHADOW_STRENGTH} * uShown * uRelief * smoothstep(${SHADOWS_FROM.toFixed(2)}, ${(SHADOWS_FROM * 1.33).toFixed(2)}, uScale)); }`;
