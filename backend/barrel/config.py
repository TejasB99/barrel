"""Application settings and filesystem layout.

Everything BARREL reads or writes lives under one data directory. Tests point
``BARREL_DATA_DIR`` at a temporary folder, so they never touch real data.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_VERSION = "1.0.0"
#: "full" is the application on your own computer. "public" may be shown to everybody, see ``store/edition.py``.
EDITIONS = ("full", "public")


def _load_dotenv(path: Path) -> dict[str, str]:
    """Read simple KEY=VALUE lines. Real environment variables win over the file."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    host: str
    port: int
    eia_api_key: str | None
    offline: bool
    edition: str = "full"           # one of EDITIONS
    records_dir: Path | None = None     # for the ledger and the weekly copies, if they do not stand in the data folder

    @property
    def public(self) -> bool:
        """The edition that leaves out what may not be passed on."""
        return self.edition == "public"

    # --- layout -----------------------------------------------------------
    @property
    def raw_dir(self) -> Path:
        """Files exactly as downloaded, one folder per source."""
        return self.data_dir / "raw"

    @property
    def curated_dir(self) -> Path:
        """Versioned, validated analytical tables (Parquet)."""
        return self.data_dir / "curated"

    @property
    def reference_dir(self) -> Path:
        """Hand-curated, cited reference data (JSON and CSV)."""
        return self.data_dir / "reference"

    @property
    def geo_dir(self) -> Path:
        """Static map geometry served to the browser."""
        return self.data_dir / "geo"

    @property
    def vintages_dir(self) -> Path:
        """Snapshots of weekly data as first seen by this installation."""
        return (self.records_dir or self.data_dir) / "vintages"

    @property
    def ledger_dir(self) -> Path:
        """Append-only forecast ledger."""
        return (self.records_dir or self.data_dir) / "ledger"

    @property
    def models_dir(self) -> Path:
        """Trained models, model cards and evaluation reports."""
        return self.data_dir / "models"

    @property
    def user_dir(self) -> Path:
        """Saved scenarios, watchlists and imported price files."""
        return self.data_dir / "user"

    @property
    def logs_dir(self) -> Path:
        """One line for each request and each step of a refresh, see ``store/journal.py``."""
        return self.data_dir / "work" / "logs"

    @property
    def frontend_dist(self) -> Path:
        return PROJECT_ROOT / "frontend" / "dist"

    def redact(self, text: str) -> str:
        """Remove secrets from any text before it is logged, stored or returned."""
        if self.eia_api_key:
            text = text.replace(self.eia_api_key, "<EIA_API_KEY>")
        return text


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env = {**_load_dotenv(PROJECT_ROOT / ".env"), **os.environ}
    edition = env.get("BARREL_EDITION") or "full"
    if edition not in EDITIONS:         # a slip of the pen must not turn the public edition into the full one
        raise ValueError(f"BARREL_EDITION is {edition!r}. Choose {' or '.join(EDITIONS)}.")
    records = env.get("BARREL_RECORDS_DIR") if edition != "public" else None        # the public edition shows the records of its own data folder
    return Settings(
        data_dir=Path(env.get("BARREL_DATA_DIR") or PROJECT_ROOT / "data"),
        host=env.get("BARREL_HOST", "127.0.0.1"),
        port=int(env.get("BARREL_PORT", "8787")),
        eia_api_key=env.get("EIA_API_KEY") or None,
        offline=env.get("BARREL_OFFLINE", "0") in {"1", "true", "yes"},
        edition=edition,
        records_dir=(PROJECT_ROOT / records) if records else None,
    )
