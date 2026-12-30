"""Height picture for the mountains of Hex World: exactly the drawn extent of the map, 2 km for each pixel.

    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/heights.py

Ranges on the map stand where they stand in life because the browser lifts its mountains by this picture. Grey 0 is sea
level and white is ``TOP`` metres. It is a drawing aid, not a source of heights: the picture is compressed, and a hexagon
keeps the exact mean height from ``level0.bin`` and ``level1.bin``. It reads ``data/work/hexworld/height.npy``, which
``rasters.py`` makes from the terrain tiles named in the manifest.
"""

from __future__ import annotations

import io

import numpy as np
import rasters as R
from geo import EXTENT, INSETS
from geo_common import atomic_write_bytes
from PIL import Image
from scipy.ndimage import gaussian_filter
from sources import BASE

OUT = BASE / "hex" / "heights.webp"
PIXEL = 2                       # km
TOP = 4400                      # metres
CREST = 0.4                     # how far a pixel leans from its mean towards its highest point, so ridges keep an edge
STRIP = 128                     # rows at a time, to stay small in memory


def read() -> np.ndarray:
    """Heights in metres. Row 0 is south."""
    rows, cols = R.window((EXTENT.x0, EXTENT.y0, EXTENT.x1, EXTENT.y1))
    high, wide = (rows.stop - rows.start) // PIXEL, (cols.stop - cols.start) // PIXEL
    source, out = R.load("height"), np.empty((high, wide), np.float32)
    for r in range(0, high, STRIP):
        n = min(STRIP, high - r)
        part = np.maximum(source[rows.start + r * PIXEL:rows.start + (r + n) * PIXEL, cols], 0).astype(np.float32).reshape(n, PIXEL, wide, PIXEL)
        out[r:r + n] = (1 - CREST) * part.mean(axis=(1, 3)) + CREST * part.max(axis=(1, 3))
    return out


def soften_insets(height: np.ndarray) -> None:
    """A state drawn at 30% size has slopes three times too steep. Lower its peaks to match the rest of the map."""
    for inset in INSETS:
        x0, y0, x1, y1 = inset.rect
        part = slice(round((y0 - EXTENT.y0) / PIXEL), round((y1 - EXTENT.y0) / PIXEL)), slice(round((x0 - EXTENT.x0) / PIXEL), round((x1 - EXTENT.x0) / PIXEL))
        if inset.scale < 1:
            low = gaussian_filter(height[part], 12)
            height[part] = low + (height[part] - low) * inset.scale ** 0.5


def build(quality: int = 90) -> int:
    height = read()
    soften_insets(height)
    grey = np.clip(np.rint(height / TOP * 255), 0, 255).astype(np.uint8)
    out = io.BytesIO()
    Image.fromarray(grey[::-1]).convert("RGB").save(out, "WEBP", quality=quality, method=6)
    atomic_write_bytes(OUT, out.getvalue())
    return len(out.getvalue())


def describe() -> dict:
    """What the manifest can say about the picture."""
    with Image.open(OUT) as image:
        width, height = image.size
    return {"file": OUT.name, "width": width, "height": height, "bytes": OUT.stat().st_size, "about": f"Heights of the whole extent for drawing mountains, north at the top. Black is sea level, white is {TOP} m."}


if __name__ == "__main__":
    print(f"{OUT.name}: {build():,} bytes")
