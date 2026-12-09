"""Paths and environment settings for this project.

The data root follows the framework rule
``~/data/<codename>/{raw,external,interim,curated,reports}``, plus ``manifest/`` for the
fetch log ``manifest/fetches.jsonl`` that ``data/SOURCES.md`` defines. Raw snapshots are
``raw/<dataset>/<as_of>/`` and are append-only. Add a property here for each dataset
folder the project uses, so notebooks and scripts do not rebuild paths.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

CODENAME = "arcgis-hub"
DATA_ENV = CODENAME.upper().replace("-", "_") + "_DATA"
DEFAULT_DATA_ROOT = Path.home() / "data" / CODENAME
SUBDIRS = ("raw", "external", "interim", "curated", "reports", "manifest", "runs", "cache")
# src/<package>/config.py puts the repo root at parents[2] in a source checkout, which the editable
# install keeps. A regular install puts parents[2] inside the environment, so the import stops
# rather than send outputs there. Outputs live in the repo, not the data root.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if not (_REPO_ROOT / "pyproject.toml").is_file():
    raise ImportError(
        f"{__name__} is not in a source checkout: {_REPO_ROOT} has no pyproject.toml. "
        "Install the project with `pip install -e . --no-deps --no-build-isolation`."
    )
OUTPUT_DIR = _REPO_ROOT / "outputs"
CONFIG_FILE = _REPO_ROOT / "config" / "hub.toml"


@dataclass(frozen=True)
class Settings:
    """Values from config/hub.toml."""

    org_url: str
    credit_ceiling: float
    credits_per_10mb_month: float
    size_factor: float
    folders: dict[str, str]
    accu_export_dir: Path
    bushfire_site_url: str
    window_days: int
    stale_fail_days: int
    refresh_days: int

    @classmethod
    def load(cls, path: Path = CONFIG_FILE) -> Settings:
        with path.open("rb") as handle:
            raw = tomllib.load(handle)
        return cls(
            org_url=str(raw["org_url"]),
            credit_ceiling=float(raw["credit_ceiling"]),
            credits_per_10mb_month=float(raw["credits_per_10mb_month"]),
            size_factor=float(raw["size_factor"]),
            folders={str(k): str(v) for k, v in raw["folders"].items()},
            accu_export_dir=Path(raw["accu"]["export_dir"]),
            bushfire_site_url=str(raw["bushfire"]["site_url"]).rstrip("/"),
            window_days=int(raw["bushfire"]["window_days"]),
            stale_fail_days=int(raw["bushfire"]["stale_fail_days"]),
            refresh_days=int(raw["bushfire"]["refresh_days"]),
        )


def _is_iso_date(name: str) -> bool:
    try:
        return date.fromisoformat(name).isoformat() == name
    except ValueError:
        return False


@dataclass(frozen=True)
class Paths:
    """Data root layout."""

    root: Path

    @classmethod
    def from_env(cls, root: Path | str | None = None) -> Paths:
        """Use ``root``, else the ``DATA_ENV`` variable, else ``~/data/<codename>``.

        An empty ``root`` or an empty variable counts as unset.
        """
        chosen = Path(root) if root else Path(os.environ.get(DATA_ENV) or DEFAULT_DATA_ROOT)
        return cls(root=chosen.expanduser())

    @property
    def raw(self) -> Path:
        return self.root / "raw"

    @property
    def external(self) -> Path:
        return self.root / "external"

    @property
    def interim(self) -> Path:
        return self.root / "interim"

    @property
    def curated(self) -> Path:
        return self.root / "curated"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @property
    def manifest(self) -> Path:
        return self.root / "manifest"

    @property
    def runs(self) -> Path:
        return self.root / "runs"

    @property
    def cache(self) -> Path:
        return self.root / "cache"

    @property
    def work(self) -> Path:
        return self.root / "interim" / "fgdb"

    @property
    def registry_file(self) -> Path:
        return self.root / "registry.json"

    @property
    def lock_file(self) -> Path:
        return self.root / "hub.lock"

    def ensure_layout(self) -> None:
        for name in SUBDIRS:
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def snapshots(self, dataset: str, filename: str) -> list[tuple[str, Path]]:
        """``(as_of, file path)`` pairs under ``raw/<dataset>/``, oldest first.

        Folders not named with a canonical ISO date, such as ``backup/``, are ignored, as are
        dated folders without the file. An absent dataset gives ``[]``.
        """
        folder = self.raw / dataset
        if not folder.is_dir():
            return []
        return [
            (child.name, child / filename)
            for child in sorted(folder.iterdir())
            if _is_iso_date(child.name) and (child / filename).is_file()
        ]
