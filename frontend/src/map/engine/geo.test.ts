import { describe, expect, it } from "vitest";
import points from "./geo.fixture.json";
import { EXTENT, LARGE as large, SMALL as small, hexCorner, insetAt, project, unproject } from "./geo";

describe("projection", () => {
  it("matches PROJ within five metres, insets included", () => {
    for (const [, lon, lat, x, y] of points as [string, number, number, number, number][]) {
      const [px, py] = project(lon, lat);
      expect(Math.hypot(px - x, py - y), `${lon}, ${lat}`).toBeLessThan(0.005);
    }
  });

  it("goes back to the same longitude and latitude", () => {
    for (const [area, lon, lat, x, y] of points as [string, number, number, number, number][]) {
      if (area === "US" && insetAt(x, y)) continue; // Open Pacific that the insets cover.
      const [a, b] = unproject(...project(lon, lat));
      expect(a).toBeCloseTo(lon, 5);
      expect(b).toBeCloseTo(lat, 5);
    }
  });
});

describe("hexagon grid", () => {
  it("finds the cell under its own centre and next to every corner", () => {
    for (let cell = 0; cell < large.size; cell += 37) {
      const [x, y] = large.center(cell);
      expect(large.cellAt(x, y)).toBe(cell);
      for (let k = 0; k < 6; k++) {
        const [cx, cy] = hexCorner(k);
        expect(large.cellAt(x + cx * 24 * 0.98, y + cy * 24 * 0.98)).toBe(cell);
      }
    }
  });

  it("puts a small hexagon on the centre of every large one", () => {
    for (let cell = 0; cell < large.size; cell += 53) {
      const [x, y] = large.center(cell), [sx, sy] = small.center(small.cellAt(x, y));
      expect(Math.hypot(x - sx, y - sy)).toBeLessThan(1e-6);
    }
  });

  it("orders neighbours to match the edges", () => {
    const [x, y] = [100, 1500], cell = large.cellAt(x, y), [cx, cy] = large.center(cell);
    large.neighbors(cell).forEach((n, k) => {
      const [nx, ny] = large.center(n), angle = (60 * k * Math.PI) / 180;
      expect(nx - cx).toBeCloseTo(large.width * Math.cos(angle), 6);
      expect(ny - cy).toBeCloseTo(large.width * Math.sin(angle), 6);
    });
  });

  it("covers the whole extent", () => {
    for (const grid of [large, small]) {
      for (const x of [EXTENT.x0, EXTENT.x1]) for (const y of [EXTENT.y0, EXTENT.y1]) expect(grid.cellAt(x, y)).toBeGreaterThanOrEqual(0);
    }
  });
});
