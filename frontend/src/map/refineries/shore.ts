import type { World } from "../engine/world";

/** True where a plant can stand: a large hexagon that is land. */
export const isLand = ({ coarse }: World, x: number, y: number) => {
  const i = coarse.at(x, y);
  return i >= 0 && !coarse.isWater(i);
};
