"""Draw the terrain files as a flat picture, to judge the rules by eye.

    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/preview.py OUT.png                       the country, large hexagons
    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/preview.py OUT.png --level 1 --at -90 29.5 --km 500

Colours are brighter than on the map, so that classes are easy to tell apart.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geo
import numpy as np
from PIL import Image, ImageDraw

FOLDER = Path(__file__).resolve().parents[2] / "data" / "geo" / "hex"
TYPES = {"u32": "<u4", "i16": "<i2", "u8": "u1"}
COLOURS = {
    "none": "#ff00ff", "ocean": "#0b1a2a", "shelf": "#17334c", "lake": "#2b5f86", "crop": "#8f8144", "grass": "#6f7c4a", "shrub": "#8a7350", "desert": "#b98a55", "deciduous": "#4f7a42",
    "evergreen": "#24523a", "mixed": "#3c6640", "wetland": "#3f7d78", "urban": "#c9483b", "ice": "#e6eef2", "foreign": "#3a3f45",
}


def read(level: int, folder: Path = FOLDER) -> tuple[dict, geo.HexGrid, dict[str, np.ndarray]]:
    """Decode one file the way ``world.ts`` does."""
    manifest = json.loads((folder / "manifest.json").read_bytes())
    info = manifest["levels"][level]
    data, offset, fields = (folder / info["file"]).read_bytes(), 0, {}
    for name, kind in manifest["fields"]:
        assert offset % np.dtype(TYPES[kind]).itemsize == 0, f"{name} does not start at a multiple of its size"
        fields[name] = np.frombuffer(data, TYPES[kind], info["count"], offset)
        offset += fields[name].nbytes
    assert offset == len(data), "the file is longer or shorter than its fields"
    return manifest, geo.HexGrid(info["radius"], info["cols"], info["rows"]), fields


def draw(level: int, box: tuple[float, float, float, float], width: int, show: str = "cover") -> Image.Image:
    manifest, grid, f = read(level)
    slot = np.full(grid.size + 1, -1)
    slot[f["cell"]] = np.arange(len(f["cell"]))
    x0, y0, x1, y1 = box
    scale = width / (x1 - x0)
    height = round((y1 - y0) * scale)
    out = np.zeros((height, width, 3), np.uint8)
    palette = np.array([[int(COLOURS[c][i:i + 2], 16) for i in (1, 3, 5)] for c in manifest["cover"]], float)
    if show == "cover":
        tone = palette[f["cover"]] * (1 + 0.16 * (np.minimum(np.maximum(f["elev"], 0), 3000) / 3000))[:, None]
    else:
        rng = np.random.default_rng(3)
        tone = np.vstack([[30, 34, 40], rng.uniform(70, 220, (60, 3))])[f[show]]
    for r in range(0, height, 200):
        x, y = np.meshgrid(x0 + (np.arange(width) + 0.5) / scale, y1 - (np.arange(r, min(r + 200, height)) + 0.5) / scale)
        cell = grid.cell_at(x, y)
        at = slot[cell]
        rgb = np.where((at >= 0)[..., None], np.minimum(tone[at], 255), 12)
        if grid.radius * scale > 5:
            other = grid.cell_at(x + 1.2 / scale, y - 1.2 / scale)
            rgb = np.where((other != cell)[..., None], rgb * 0.72, rgb)
        out[r:r + 200] = rgb
    image = Image.fromarray(out)
    pen = ImageDraw.Draw(image)
    cx, cy = grid.centers
    size = grid.radius * scale
    if size > 3 and show == "cover":
        for i in np.flatnonzero(f["relief"] > 0):
            c = f["cell"][i]
            px, py = (cx[c] - x0) * scale, (y1 - cy[c]) * scale
            if -size < px < width + size and -size < py < height + size:
                kind, k = f["relief"][i], size * (0.28, 0.45, 0.62)[f["relief"][i] - 1]
                dark = tuple(int(v * 0.55) for v in tone[i])
                pen.polygon([(px - k, py + k * 0.5), (px, py - k * 0.6), (px + k, py + k * 0.5)], fill=dark if kind < 3 else (225, 232, 238))
    return image


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--level", type=int, default=0)
    parser.add_argument("--at", type=float, nargs=2, help="longitude and latitude of the middle")
    parser.add_argument("--km", type=float, default=600, help="width of the picture")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--show", default="cover")
    args = parser.parse_args()
    if args.at:
        x, y = (float(v[0]) for v in geo.project(*args.at))
        box = (x - args.km / 2, y - args.km * 0.3, x + args.km / 2, y + args.km * 0.3)
    else:
        box = (geo.EXTENT.x0, geo.EXTENT.y0, geo.EXTENT.x1, geo.EXTENT.y1)
    draw(args.level, box, args.width, args.show).save(args.out)
