import { DataTexture, RedFormat, UnsignedByteType } from "three";
import { EXTENT } from "../engine/geo";

/** Side of a square of fine land in km. `tools/geo_shores.py` cuts the same squares. */
export const SQUARE = 160;
export const COLUMNS = Math.ceil((EXTENT.x1 - EXTENT.x0) / SQUARE), ROWS = Math.ceil((EXTENT.y1 - EXTENT.y0) / SQUARE);
/** The tags of fine land are higher by this, so a shader can tell it from the usual land. */
export const FINE = 10;

/** How far fine land has taken over in each square, 0 to 255. The shaders of the usual land and coasts read it. */
export const shares = new Uint8Array(COLUMNS * ROWS);
export const takeover = new DataTexture(shares, COLUMNS, ROWS, RedFormat, UnsignedByteType);
takeover.unpackAlignment = 1;
takeover.needsUpdate = true;
/** For lines that step back where fine land and its own finer lines are drawn. */
export const GAPS = { picture: takeover, size: SQUARE };
