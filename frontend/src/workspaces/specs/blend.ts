import type { PostBody, Schema } from "@/api/client";

export type Body = PostBody<"/api/specs/compatibility">;
export type Kind = Pick<Schema<"SpecType">, "id" | "after_ethanol" | "usual_rvp">;
type TypeId = NonNullable<Body["type"]>;
type Octane = NonNullable<Body["octane"]>;

/** A batch of gasoline, as the reader describes it. */
export interface Blend {
  type: TypeId;
  octane: Octane;
  /** psi. Null: the reader does not know it. */
  rvp: number | null;
  /** The pressure counts with the ethanol in it. */
  after: boolean;
  /** Percent of the finished gasoline. */
  ethanol: number;
  /** ppm. Null: not given. */
  sulfur: number | null;
}

/** The names in the address bar. What follows the usual barrel of its type is left out. */
const NAMES = ["type", "grade", "rvp", "basis", "ethanol", "sulfur"] as const;
const FIRST = "CBOB", OCTANES: readonly Octane[] = ["REGULAR", "MIDGRADE", "PREMIUM"];
/** What the reader entered lies in these bounds, and the server refuses anything outside them. */
export const BOUNDS = { rvp: [1, 20], ethanol: [0, 85], sulfur: [0, 1000] } as const;

const figure = (text: string | undefined, [low, high]: readonly [number, number]) => { const value = text ? Number(text) : NaN; return value >= low && value <= high ? value : undefined; };
const kindOf = (kinds: readonly Kind[], id: string | undefined) => kinds.find((k) => k.id === id) ?? kinds.find((k) => k.id === FIRST) ?? { id: FIRST, after_ethanol: false, usual_rvp: null };

/** An ordinary summer barrel of a type: regular, with 10% ethanol, at the pressure that the server names for it. */
export function usualBlend(kinds: readonly Kind[], type?: string): Blend {
  const kind = kindOf(kinds, type);
  return { type: kind.id as TypeId, octane: "REGULAR", rvp: kind.usual_rvp, after: kind.after_ethanol, ethanol: 10, sulfur: null };
}

export function readBlend(params: Readonly<Record<string, string | undefined>>, kinds: readonly Kind[]): Blend {
  const usual = usualBlend(kinds, params.type), rvp = figure(params.rvp, BOUNDS.rvp);
  return {
    ...usual, octane: OCTANES.find((o) => o.toLowerCase() === params.grade) ?? usual.octane, rvp: params.rvp === "none" ? null : rvp ?? usual.rvp,
    after: params.basis === "after" ? true : params.basis === "before" ? false : usual.after, ethanol: figure(params.ethanol, BOUNDS.ethanol) ?? usual.ethanol, sulfur: figure(params.sulfur, BOUNDS.sulfur) ?? null,
  };
}

export function writeBlend(blend: Blend, kinds: readonly Kind[]): Record<string, string> {
  const usual = usualBlend(kinds, blend.type), out: Partial<Record<(typeof NAMES)[number], string>> = {};
  if (blend.type !== FIRST) out.type = blend.type;
  if (blend.octane !== usual.octane) out.grade = blend.octane.toLowerCase();
  if (blend.rvp !== usual.rvp) out.rvp = blend.rvp === null ? "none" : String(blend.rvp);
  if (blend.after !== usual.after) out.basis = blend.after ? "after" : "before";
  if (blend.ethanol !== usual.ethanol) out.ethanol = String(blend.ethanol);
  if (blend.sulfur !== null) out.sulfur = String(blend.sulfur);
  return out;
}

/** The address texts of a screen with another blend in them. */
export function withBlend(params: Readonly<Record<string, string>>, blend: Blend, kinds: readonly Kind[]): Record<string, string> {
  return { ...Object.fromEntries(Object.entries(params).filter(([k]) => !(NAMES as readonly string[]).includes(k))), ...writeBlend(blend, kinds) };
}

/** A new type is another barrel: it starts from its own pressure. The rest of the description stays. */
export const changeType = (blend: Blend, type: string, kinds: readonly Kind[]): Blend => { const { type: id, rvp, after } = usualBlend(kinds, type); return { ...blend, type: id, rvp, after }; };

export const bodyOf = (blend: Blend, where: { area: string; date: string; level: Body["level"] }): Body =>
  ({ ...where, type: blend.type, octane: blend.octane, rvp: blend.rvp, rvp_after_ethanol: blend.after, ethanol: blend.ethanol, sulfur: blend.sulfur }) as Body;
