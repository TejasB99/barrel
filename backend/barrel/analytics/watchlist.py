"""The user's watchlist: measures that the morning brief always shows, in the user's order.

The list lives in ``data/user/watchlist.json``. It holds only the ids of known measures, so
nothing a user or a file puts there can reach a query, a path or the page as raw text.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ..config import get_settings
from ..store.edition import left_out
from ..store.raw import atomic_write_json
from . import brief_measures as M

log = logging.getLogger("barrel.watchlist")

LIMIT = 30
DEFAULT: tuple[str, ...] = (
    "stocks.CRUDE.CUSHING", "stocks.CRUDE.US", "stocks.DISTILLATE.US", "stocks.DISTILLATE.P1", "stocks.GASOLINE.P1", "stocks.JET.US",
    "utilization.CRUDE.P3", "exports.DISTILLATE.US", "tightness.DISTILLATE.P1", "spread.ULSD_NYH_USGC", "spread.CRACK_321_USGC_WTI",
)


@dataclass(frozen=True)
class Saved:
    ids: tuple[str, ...]
    is_default: bool
    updated_at: str | None = None
    note: str | None = None                     # said when a saved list could not be used in full


class Watchlist:
    """Reads and writes one saved list. Tests pass their own folder, so they never touch the user's file."""

    def __init__(self, folder: Path | None = None):
        self.path = (folder or get_settings().user_dir) / "watchlist.json"

    def read(self) -> Saved:
        if not self.path.exists():
            return Saved(_known(DEFAULT)[0], True)
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            ids, updated = [str(i) for i in saved["ids"]], saved.get("updated_at")
        except (OSError, ValueError, TypeError, KeyError):
            log.warning("the saved watchlist could not be read, so the standard list is used")
            return Saved(_known(DEFAULT)[0], True, note="BARREL could not read your saved watchlist, so this is the standard one. Save a new list to replace the damaged file.")
        known, dropped = _known(ids)
        note = f"{dropped} saved {'entry is' if dropped == 1 else 'entries are'} no longer available, so BARREL left {'it' if dropped == 1 else 'them'} out." if dropped else None
        return Saved(known[:LIMIT], False, updated if isinstance(updated, str) else None, note)

    def write(self, ids: list[str]) -> Saved:
        """Save a new list. Raises ``ValueError`` if it is too long or holds something BARREL does not know, and says why if the public edition lacks it."""
        unique = tuple(dict.fromkeys(ids))
        cat = M.catalogue()
        unknown = [i for i in unique if i not in cat]
        if any(map(M.is_price, unknown)):
            raise left_out()
        if unknown:
            raise ValueError(f"BARREL does not know {'this measure' if len(unknown) == 1 else 'these measures'}: {', '.join(i[:60] for i in unknown[:3])}.")
        if len(unique) > LIMIT:
            raise ValueError(f"A watchlist can hold {LIMIT} measures. This one has {len(unique)}.")
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        atomic_write_json(self.path, {"ids": list(unique), "updated_at": now})
        return Saved(unique, False, now)


def _known(ids) -> tuple[tuple[str, ...], int]:
    """(ids BARREL can measure, how many were dropped)."""
    cat = M.catalogue()
    kept = tuple(dict.fromkeys(i for i in ids if i in cat))
    return kept, len(set(ids)) - len(kept)
