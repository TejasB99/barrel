"""Grey shaded relief for the flat modes, exactly the drawn extent of the map, 2 km for each pixel.

Mid grey (128) is level ground, lighter faces the light and darker turns away, so a shader can multiply the land colour
by ``texture / 0.5``. The main light stands in the north-west. The sea is black. Shade runs on for 6 km past the coast, so
that a land shape drawn over the picture never catches a dark rim. Lakes are level grey.
"""

from __future__ import annotations

import io
import math

import numpy as np
import rasters as R
from geo import EXTENT, INSETS
from geo_common import atomic_write_bytes
from PIL import Image
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter
from sources import BASE

OUT = BASE / "hex" / "relief.webp"
PIXEL = 2                       # km
SKIRT = 3                       # pixels of land shade kept beyond the coast
LEVEL = 128
LIGHTS = ((315, 45, 0.6), (350, 50, 0.2), (270, 50, 0.2))      # direction, height above the horizon, share
STRETCH = 6.0                   # heights are stretched for a pixel of 2 km of real ground
SMOOTH = 0.6


def shade(height: np.ndarray, metres: float) -> np.ndarray:
    """Change in brightness against level ground, below 0 is darker. ``metres`` is the real size of a pixel. Row 0 is south."""
    # Slopes look gentler the coarser the pixel, so coarse areas (Alaska) need more stretch to look the same.
    factor = STRETCH * (metres / 2000) ** 0.65 / metres
    north, east = np.gradient(gaussian_filter(height, SMOOTH))
    east, north = east * factor, north * factor
    length = np.sqrt(1 + east**2 + north**2)
    change = np.zeros_like(height)
    for azimuth, elevation, share in LIGHTS:
        a, e = math.radians(azimuth), math.radians(elevation)
        change += share * ((math.sin(e) - math.cos(e) * (east * math.sin(a) + north * math.cos(a))) / length - math.sin(e))
    return np.where(change < 0, np.maximum(change / 0.75, -1), np.minimum(change / 0.30, 1))


def halve(a: np.ndarray) -> np.ndarray:
    return (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4


def build(quality: int = 82) -> int:
    rows, cols = R.window((EXTENT.x0, EXTENT.y0, EXTENT.x1, EXTENT.y1))
    owner, lake = R.load("owner"), R.load("lake")
    small = tuple((s.stop - s.start) // PIXEL for s in (rows, cols))
    height, land = np.empty(small, np.float32), np.empty(small, bool)
    water = np.empty(small, bool)
    for r in range(0, small[0], 200):
        part = slice(rows.start + r * 2, rows.start + min(r + 200, small[0]) * 2)
        height[r:r + 200] = halve(np.maximum(R.load("height")[part, cols], 0).astype(np.float32))
        land[r:r + 200] = halve((np.asarray(owner[part, cols]) > 0).astype(np.float32)) >= 0.5
        water[r:r + 200] = halve((np.asarray(lake[part, cols]) > 0).astype(np.float32)) >= 0.5

    change = shade(height, PIXEL * 1000)
    for inset in INSETS:
        x0, y0, x1, y1 = inset.rect
        part = slice(round((y0 - EXTENT.y0) / 2), round((y1 - EXTENT.y0) / 2)), slice(round((x0 - EXTENT.x0) / 2), round((x1 - EXTENT.x0) / 2))
        change[part] = shade(height[part], PIXEL * 1000 / inset.scale)

    # Carry the shade of the nearest land over the water's edge.
    near = binary_dilation(land, iterations=SKIRT)
    index = distance_transform_edt(~land, return_distances=False, return_indices=True).astype(np.int32)
    change = change[index[0], index[1]]
    change[water] = 0
    del index
    grey = np.where(near | water, LEVEL + np.where(change < 0, change * 112, change * 96), 0)
    image = Image.fromarray(np.clip(np.rint(grey), 0, 255).astype(np.uint8)[::-1])
    out = io.BytesIO()
    image.convert("RGB").save(out, "WEBP", quality=quality, method=6)
    atomic_write_bytes(OUT, out.getvalue())
    return len(out.getvalue())


def describe() -> dict:
    """What the manifest says about the picture."""
    with Image.open(OUT) as image:
        width, height = image.size
    return {"file": OUT.name, "width": width, "height": height, "bytes": OUT.stat().st_size, "about": f"Grey hillshade of the whole extent, north at the top. {LEVEL} is level ground, lighter faces the north-west, black is sea."}


if __name__ == "__main__":
    print(f"{OUT.name}: {build():,} bytes")
