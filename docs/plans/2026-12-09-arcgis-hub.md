# arcgis-hub Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use kit:build-flow to execute this plan.

**Goal:** Build the `hub` publisher that turns accu-tracker's export and bushfire-exposure's public site into private hosted layers in one ArcGIS Online organisation, plus the ArcPy map book script and the luminosity timers.

**Architecture:** One Python package, `arcgis_hub`, in a conda env. Feed adapters read each project's published contract and fail closed on drift. The publisher writes zipped file geodatabases and creates or overwrites hosted layers through a thin `agol.py` client, the only module that imports `arcgis`. A credit guard, a privacy sweep and a JSON registry of item IDs protect the org. systemd user timers on luminosity run `hub publish <feed>` under `op run`. A separate script, run by hand in ArcGIS Pro on susanna, exports the map book.

**Tech Stack:** Python 3.12, conda-forge (pandas 3.0, geopandas, pyogrio, pyarrow, shapely), `arcgis` 2.4.4 from PyPI, pytest, ruff, mypy, bash, systemd, 1Password CLI, ArcGIS Pro with arcpy.

Design: `docs/plans/2026-12-09-arcgis-hub-design.md` (approved 2026-12-09). Planning-time changes, both recorded in the design doc:

- bushfire-exposure must publish `data/postal_areas.geojson` (Jarrod's choice, 2026-12-09). Prerequisite P1 below; the hub's live bushfire run waits for it, the offline tasks do not.
- The join view is replaced by summary fields on `fire_postal_areas`.

Smaller choices made in this plan, not in the design: `argparse` rather than typer (no extra dependency); no `geoframe` import (the framework repo is private and this repo's CI is public); no `notebooks/` folder (the hub has no analysis notebooks).

Working directory for every command: `~/Documents/arcgis-hub/.worktrees/arcgis-hub`. `E` below stands for `conda run -n arcgis-hub`.

---

## Prerequisites outside this repo (orchestrator, not build-flow)

### P1: bushfire-exposure publishes all Postal Area outlines

File this story on bushfire-exposure's own board (`cd ~/Documents/bushfire-exposure && story create ...`, priority P2, type feature, gates test and lint). Story text:

> Publish `data/postal_areas.geojson` on the site: one feature per row of `ref.postal_area` (385 today), property `poa_code_2021` only, geometry simplified with `POA_SIMPLIFY_M` in EPSG:9473 then transformed to EPSG:4326 with 6 decimals, ordered by `poa_code_2021`. Add `publish/sql/postal_areas.sql` (`SELECT poa_code_2021, ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(geom, %(tolerance_m)s::double precision), 4326), 6) AS geometry FROM ref.postal_area ORDER BY poa_code_2021`), read it in `read_snapshot`, render it in `render.py` with `dump_json`, add the path to `LAYOUT_FILES` and `build_site`, and extend the site tests. Outlines are ABS ASGS data (CC BY 4.0) and carry no building data, so ADR 0004 holds. Consumer: arcgis-hub's bushfire feed. Done when the file is on the public site after a ship to luminosity.

### P2: register the codename

In `~/Documents/standards` (edited on lux only), one commit adds:

- `STANDARDS.md` section 4 row: `| arcgis-hub | arcgis-hub | lux |`
- `inventory/projects.md` row: `| arcgis-hub | research-code | active | lux, luminosity, susanna | lux: ~/Documents/arcgis-hub | none yet | ~/data/arcgis-hub; luminosity: /mnt/data/arcgis-hub | ? | Created 2026-12-09 from kit:brainstorming; design docs/plans/2026-12-09-arcgis-hub-design.md. Publishes accu-tracker and bushfire-exposure outputs into a private ArcGIS Online org (ArcGIS for Personal Use, non-commercial) and exports an ArcPy map book on susanna. Public repo planned. |`

---

### Task 1: Scaffold from the framework template

**Files:**
- Create: `environment.yml`, `pyproject.toml`, `src/arcgis_hub/__init__.py`, `src/arcgis_hub/py.typed`, `src/arcgis_hub/config.py` (template copy), `tests/__init__.py`, `tests/test_package.py`, `tests/test_config.py`, `.github/workflows/ci.yml`, `geospatial-practices.md`, `outputs/.gitkeep`, `pro/.gitkeep`
- Modify: `CLAUDE.md`

**Step 1: Copy the template pieces**

```bash
T=~/Documents/geospatial-framework/template
cp -R $T/src $T/tests $T/outputs .
mkdir -p .github/workflows pro && touch pro/.gitkeep
mv src/package_name src/arcgis_hub
git -C ~/Documents/geospatial-framework show geospatial--v0.2.0:practices/geospatial-practices.md > geospatial-practices.md
sed -i '' 's/package_name/arcgis_hub/g' tests/test_package.py tests/test_config.py
sed -i '' 's/^CODENAME = "package_name".*/CODENAME = "arcgis-hub"/' src/arcgis_hub/config.py
```

Then write `src/arcgis_hub/__init__.py`:

```python
"""Publish the owner's geospatial project outputs to a private ArcGIS Online org."""

__version__ = "0.1.0"
```

**Step 2: Write `environment.yml`**

```yaml
# CI builds its environment from this file and caches it under a key taken from the file.
# After every change here, rewrite environment.lock.yml with the command in AGENTS.md.
# arcgis comes from PyPI (geospatial-framework ADR 0001 allows pip for packages absent from
# conda-forge). Its runtime dependencies are listed here so pip pulls as little as possible;
# arcgis pins pandas>=3.0,<3.1.
name: arcgis-hub
channels:
  - conda-forge
  - nodefaults
dependencies:
  - python=3.12
  - pandas>=3.0,<3.1
  - numpy>=2.3,<3
  - geopandas
  - pyogrio
  - pyarrow>=17,<24
  - shapely
  - dask>=2026.1.2
  - matplotlib-base
  - pillow
  - lxml
  - cryptography
  - requests>=2.32.3
  - requests-oauthlib
  - requests-toolbelt
  - pydantic>=2.8.2,<3
  - networkx>=3.3,<4
  - ujson
  - cachetools
  - keyring
  - truststore
  - pytest
  - ruff
  - mypy
  - pip
  - setuptools
  - pip:
      - arcgis>=2.4.4,<2.5
```

**Step 3: Write `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[project]
name = "arcgis-hub"
version = "0.1.0"
description = "Publish the owner's geospatial project outputs to a private ArcGIS Online org."
readme = "README.md"
requires-python = ">=3.12"
# Runtime dependencies come from environment.yml (geospatial-framework ADR 0001).
dependencies = []

[project.scripts]
hub = "arcgis_hub.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
arcgis_hub = ["py.typed"]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]

[tool.mypy]
python_version = "3.12"
strict = true
ignore_missing_imports = true
warn_return_any = false

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
markers = [
    "live: publishes to the real ArcGIS Online org; needs credentials",
    "live_contract: reads the real accu-tracker export and bushfire-exposure site",
]
addopts = "-m 'not live and not live_contract'"
```

**Step 4: Write `.github/workflows/ci.yml`**

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    defaults:
      run:
        shell: bash -el {0}
    steps:
      - uses: actions/checkout@v4
      - uses: mamba-org/setup-micromamba@v2
        with:
          environment-file: environment.yml
          cache-environment: true
      - run: pip install -e . --no-deps --no-build-isolation
      - run: ruff check src tests pro
      - run: ruff format --check src tests pro
      - run: mypy src
      - run: pytest -q
```

Add `@geospatial-practices.md` on its own line after `@AGENTS.md` in `CLAUDE.md`.

**Step 5: Create the environment**

```bash
conda env create -f environment.yml
E pip install -e . --no-deps --no-build-isolation
E pip check
E python -c "import arcgis, geopandas, pyogrio; print(arcgis.__version__)"
```

Expected: `pip check` prints `No broken requirements found.`; the last line prints `2.4.4.x`. If the solve fails on pandas 3.0 with geopandas, stop and report: do not loosen the arcgis pin.

**Step 6: Run the template tests**

Run: `E pytest -q`
Expected: 8 passed.

**Step 7: Write the lock**

```bash
E conda env export --no-builds | grep -v -E '^prefix:|^ +- (arcgis-hub|geoframe)==' | sed '${/^  - pip:$/d;}' > environment.lock.yml
```

Expected: `environment.lock.yml` exists and names `arcgis==2.4.4.x` under pip.

---

### Task 2: Settings and hub paths

**Files:**
- Create: `config/hub.toml`, `tests/test_settings.py`
- Modify: `src/arcgis_hub/config.py`

**Step 1: Write the failing test** (`tests/test_settings.py`)

```python
"""Settings come from config/hub.toml; Paths adds the hub's own files."""

from pathlib import Path

from arcgis_hub.config import Paths, Settings


def test_settings_load_reads_the_repo_config() -> None:
    settings = Settings.load()
    assert settings.org_url == "https://www.arcgis.com"
    assert settings.credit_ceiling == 150
    assert settings.credits_per_10mb_month == 2.4
    assert settings.folders == {"accu": "accu-tracker", "bushfire": "bushfire-exposure"}
    assert settings.accu_export_dir == Path("/mnt/data/accu-tracker/reports/export")
    assert settings.bushfire_site_url.startswith("https://")
    assert not settings.bushfire_site_url.endswith("/")
    assert (settings.window_days, settings.stale_fail_days, settings.refresh_days) == (365, 3, 5)


def test_hub_paths_sit_under_the_data_root(tmp_path: Path) -> None:
    paths = Paths(root=tmp_path)
    assert paths.registry_file == tmp_path / "registry.json"
    assert paths.lock_file == tmp_path / "hub.lock"
    assert paths.runs == tmp_path / "runs"
    assert paths.cache == tmp_path / "cache"
    assert paths.work == tmp_path / "interim" / "fgdb"
    paths.ensure_layout()
    assert paths.runs.is_dir() and paths.cache.is_dir()
```

**Step 2: Run it to see it fail**

Run: `E pytest tests/test_settings.py -v`
Expected: FAIL with `ImportError: cannot import name 'Settings'`.

**Step 3: Write `config/hub.toml`**

```toml
# arcgis-hub settings. No secrets here: credentials come from 1Password at run time.
org_url = "https://www.arcgis.com"
# Refuse a publish whose projected yearly storage burn passes this many credits (of 200).
credit_ceiling = 150
credits_per_10mb_month = 2.4
# Hosted size is estimated as this multiple of the file geodatabase size.
size_factor = 1.5

[folders]
accu = "accu-tracker"
bushfire = "bushfire-exposure"

[accu]
export_dir = "/mnt/data/accu-tracker/reports/export"

[bushfire]
site_url = "https://dezbazxl8aqhc.cloudfront.net"
window_days = 365
stale_fail_days = 3
refresh_days = 5
```

**Step 4: Extend `src/arcgis_hub/config.py`**

Add `import tomllib` to the imports, change `SUBDIRS` and add the constant and class below after `OUTPUT_DIR`:

```python
SUBDIRS = ("raw", "external", "interim", "curated", "reports", "manifest", "runs", "cache")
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
```

Add these properties to `Paths`:

```python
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
```

**Step 5: Run the tests**

Run: `E pytest -q`
Expected: 10 passed.

---

### Task 3: Errors, contract checks and layer types

**Files:**
- Create: `src/arcgis_hub/errors.py`, `src/arcgis_hub/contract.py`, `src/arcgis_hub/layers.py`, `tests/test_contract.py`

**Step 1: Write the failing test** (`tests/test_contract.py`)

```python
"""Contract checks raise ContractError with the place and the problem."""

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

from arcgis_hub.contract import require_columns, require_count, require_epsg
from arcgis_hub.errors import ContractError, HubError


def test_contract_error_is_a_hub_error() -> None:
    assert issubclass(ContractError, HubError)


def test_require_columns_names_the_missing_ones() -> None:
    frame = pd.DataFrame({"a": [1]})
    require_columns(frame, ["a"], "here")
    with pytest.raises(ContractError, match=r"here: missing columns \['b'\]"):
        require_columns(frame, ["a", "b"], "here")


def test_require_epsg_rejects_another_crs_and_a_missing_one() -> None:
    frame = gpd.GeoDataFrame({"a": [1]}, geometry=[Point(115, -32)], crs="EPSG:4326")
    require_epsg(frame, 4326, "here")
    with pytest.raises(ContractError, match="EPSG:7844, expected EPSG:4326"):
        require_epsg(frame.set_crs("EPSG:7844", allow_override=True), 4326, "here")
    with pytest.raises(ContractError, match="EPSG:None"):
        require_epsg(gpd.GeoDataFrame({"a": [1]}, geometry=[Point(0, 0)]), 4326, "here")


def test_require_count_checks_both_bounds() -> None:
    require_count(5, (1, 10), "here")
    with pytest.raises(ContractError, match="here: 11 rows, expected 1 to 10"):
        require_count(11, (1, 10), "here")
    with pytest.raises(ContractError):
        require_count(0, (1, 10), "here")
```

**Step 2: Run it to see it fail**

Run: `E pytest tests/test_contract.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.contract'`.

**Step 3: Write `src/arcgis_hub/errors.py`**

```python
"""Errors the CLI maps to exit codes: HubError subclasses exit 1, CredentialError exits 3."""


class HubError(Exception):
    """A failure the run record names; exit 1."""


class ContractError(HubError):
    """A source project's export does not match the contract the hub reads."""


class StaleUpstreamError(HubError):
    """The source has not refreshed within the allowed number of days."""


class PublishError(HubError):
    """ArcGIS Online refused or did not complete a publish step."""


class PrivacyError(HubError):
    """A hub item was shared beyond private; it has been reset."""


class BudgetError(HubError):
    """The projected yearly credit burn passes the ceiling."""


class CredentialError(Exception):
    """Missing credentials or a failed sign-in; exit 3."""
```

**Step 4: Write `src/arcgis_hub/contract.py`**

```python
"""Checks every feed adapter runs before any upload."""

from __future__ import annotations

from collections.abc import Sequence

import geopandas as gpd
import pandas as pd

from arcgis_hub.errors import ContractError


def require_columns(frame: pd.DataFrame, required: Sequence[str], where: str) -> None:
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ContractError(f"{where}: missing columns {missing}")


def require_epsg(frame: gpd.GeoDataFrame, epsg: int, where: str) -> None:
    found = frame.crs.to_epsg() if frame.crs is not None else None
    if found != epsg:
        raise ContractError(f"{where}: CRS is EPSG:{found}, expected EPSG:{epsg}")


def require_count(count: int, bounds: tuple[int, int], where: str) -> None:
    low, high = bounds
    if not low <= count <= high:
        raise ContractError(f"{where}: {count} rows, expected {low} to {high}")
```

**Step 5: Write `src/arcgis_hub/layers.py`**

```python
"""What a feed adapter hands to the publisher."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd


@dataclass(frozen=True, eq=False)
class Layer:
    """One hosted layer or table. ``frame`` is a GeoDataFrame for a feature layer."""

    name: str
    title: str
    kind: Literal["feature", "table"]
    frame: pd.DataFrame
    snippet: str
    licence: str
    attribution: str
    as_of: str


@dataclass(frozen=True, eq=False)
class FeedResult:
    """Every layer of one feed, validated, with the version used for change detection."""

    feed: str
    source_version: str
    as_of: str
    layers: tuple[Layer, ...]
    notes: tuple[str, ...] = ()
```

**Step 6: Run the tests**

Run: `E pytest -q`
Expected: 14 passed.

---

### Task 4: accu-tracker feed

**Files:**
- Create: `src/arcgis_hub/feeds/__init__.py` (empty), `src/arcgis_hub/feeds/accu.py`, `tests/conftest.py`, `tests/test_feed_accu.py`

**Step 1: Write the shared fixtures** (`tests/conftest.py`)

```python
"""Small fixtures that match the real export formats."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Polygon

TINY_ACCU_BOUNDS = {"project-areas.geojson": (1, 10), "offsets": (1, 10), "trend.parquet": (1, 10)}
OFFSETS_ATTRIBUTION = "WA Offsets Register (DWER-078), Government of Western Australia."


def square(x: float, y: float) -> Polygon:
    return Polygon([(x, y), (x + 0.1, y), (x + 0.1, y + 0.1), (x, y + 0.1)])


def _write(folder: Path, stem: str, ext: str, data: bytes) -> str:
    name = f"{stem}-{hashlib.sha256(data).hexdigest()[:8]}.{ext}"
    (folder / name).write_bytes(data)
    return name


def write_manifest(folder: Path, files: dict[str, dict[str, object]], skipped: dict[str, str]) -> None:
    for entry in files.values():
        entry.update({"as_of": "2026-12-02", "generated_at": "2026-12-02T04:40:00+00:00"})
    manifest = {
        "format_version": 1,
        "generated_at": "2026-12-02T04:40:00+00:00",
        "as_of": "2026-12-02",
        "files": files,
        "skipped": skipped,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


@pytest.fixture
def accu_export(tmp_path: Path) -> Path:
    folder = tmp_path / "export"
    folder.mkdir()
    areas = gpd.GeoDataFrame(
        {
            "project_id": ["ERF1", "ERF2", "ERF3"],
            "name": ["Alpha", "Beta", "Gamma"],
            "method_family": ["environmental plantings", None, "other"],
            "changed": [True, False, False],
            "trend_class": ["rising", "not_tested", "falling"],
            "slope_per_year": [0.01, None, -0.02],
            "mk_p_value": [0.03, None, 0.2],
            "fitted_years": [6, 0, 5],
        },
        geometry=[square(115, -32), square(116, -32), square(117, -32)],
        crs="EPSG:4326",
    )
    offsets = gpd.GeoDataFrame(
        {
            "offset_id": ["101", "102"],
            "offset_type": ["Rehabilitation", "Land acquisition"],
            "statutory_part": ["Part IV", None],
            "stated_area_ha": [12.5, None],
            "computed_area_ha": [12.1, 40.0],
            "decision_year": [2015, 2019],
            "trend_class": ["rising", "no_clear_trend"],
            "slope_per_year": [0.004, 0.0],
            "mk_p_value": [0.05, 0.9],
            "fitted_years": [8, 5],
            "is_small_site": [False, None],
            "surroundings_class": ["greener", "not_compared"],
        },
        geometry=[square(118, -33), square(119, -33)],
        crs="EPSG:4326",
    )
    trend = pd.DataFrame(
        {
            "project_id": ["ERF1"] * 4,
            "year": [2020, 2021, 2022, 2023],
            "extent": ["project_area"] * 4,
            "ndvi_median": [0.31, 0.33, 0.35, 0.36],
            "ndvi_mean": [0.30, 0.32, 0.34, 0.35],
            "valid_fraction": [0.9] * 4,
            "observation_count": [10] * 4,
            "baseline_available": [True] * 4,
            "item_ids": ["a,b"] * 4,
        }
    )
    buffer = io.BytesIO()
    trend.to_parquet(buffer, index=False)
    files: dict[str, dict[str, object]] = {
        "project-areas.geojson": {
            "file": _write(folder, "project-areas", "geojson", areas.to_json().encode()),
            "rows": 3,
            "target_crs": "EPSG:4326",
        },
        "offsets": {
            "file": _write(folder, "offsets", "geojson", offsets.to_json().encode()),
            "rows": 2,
            "target_crs": "EPSG:4326",
            "licence": "CC BY-NC 4.0",
            "attribution": OFFSETS_ATTRIBUTION,
        },
        "trend.parquet": {
            "file": _write(folder, "trend", "parquet", buffer.getvalue()),
            "rows": 4,
        },
    }
    write_manifest(folder, files, {})
    return folder
```

**Step 2: Write the failing tests** (`tests/test_feed_accu.py`)

```python
"""The accu feed reads the manifest, checks the contract and shapes three layers."""

import json
from pathlib import Path

import pytest

from arcgis_hub.errors import ContractError
from arcgis_hub.feeds.accu import read_accu
from tests.conftest import OFFSETS_ATTRIBUTION, TINY_ACCU_BOUNDS


def test_reads_three_layers_in_order(accu_export: Path) -> None:
    result = read_accu(accu_export, TINY_ACCU_BOUNDS)
    assert result.feed == "accu"
    assert result.as_of == "2026-12-02"
    assert [layer.name for layer in result.layers] == [
        "accu_project_areas",
        "accu_offsets",
        "accu_trend",
    ]
    areas, offsets, trend = result.layers
    assert areas.kind == "feature" and len(areas.frame) == 3
    assert list(areas.frame["changed"]) == ["true", "false", "false"]
    assert offsets.licence == "CC BY-NC 4.0"
    assert offsets.attribution == OFFSETS_ATTRIBUTION
    assert list(offsets.frame["is_small_site"]) == ["false", None]
    assert trend.kind == "table" and "item_ids" not in trend.frame.columns
    assert str(trend.frame["year"].dtype) == "int32"


def test_source_version_is_the_manifest_hash(accu_export: Path) -> None:
    first = read_accu(accu_export, TINY_ACCU_BOUNDS).source_version
    assert first == read_accu(accu_export, TINY_ACCU_BOUNDS).source_version
    manifest = accu_export / "manifest.json"
    manifest.write_text(manifest.read_text().replace("2026-12-02T04:40", "2026-12-03T04:40"))
    assert read_accu(accu_export, TINY_ACCU_BOUNDS).source_version != first


def test_skipped_offsets_are_left_out_with_a_note(accu_export: Path) -> None:
    manifest_path = accu_export / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    del manifest["files"]["offsets"]
    manifest["skipped"] = {"offsets": "offsets row in SOURCES.md is not true"}
    manifest_path.write_text(json.dumps(manifest))
    result = read_accu(accu_export, TINY_ACCU_BOUNDS)
    assert [layer.name for layer in result.layers] == ["accu_project_areas", "accu_trend"]
    assert result.notes == ("accu: offsets skipped upstream: offsets row in SOURCES.md is not true",)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda m: m.update(format_version=2), "format_version 2"),
        (lambda m: m["files"].pop("trend.parquet"), "no entry 'trend.parquet'"),
        (lambda m: m["files"]["project-areas.geojson"].update(rows=4), "manifest says 4"),
        (
            lambda m: m["files"]["project-areas.geojson"].update(target_crs="EPSG:7844"),
            "target_crs is 'EPSG:7844'",
        ),
        (lambda m: m["files"]["offsets"].pop("licence"), "offsets entry has no licence"),
    ],
)
def test_contract_drift_fails_closed(accu_export: Path, change, message: str) -> None:  # type: ignore[no-untyped-def]
    manifest_path = accu_export / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    change(manifest)
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ContractError, match=message):
        read_accu(accu_export, TINY_ACCU_BOUNDS)


def test_row_bounds_use_the_module_default(accu_export: Path) -> None:
    with pytest.raises(ContractError, match="3 rows, expected 300 to 600"):
        read_accu(accu_export)


def test_missing_manifest_fails(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="no manifest.json"):
        read_accu(tmp_path)
```

**Step 3: Run them to see them fail**

Run: `E pytest tests/test_feed_accu.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.feeds'`.

**Step 4: Write `src/arcgis_hub/feeds/accu.py`**

```python
"""Read accu-tracker's export folder through its manifest (format_version 1).

The contract is accu-tracker's docs/data-reference.md: read manifest.json first, take each
file name from files[<logical name>].file, never build a name from a pattern.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from arcgis_hub.contract import require_columns, require_count, require_epsg
from arcgis_hub.errors import ContractError
from arcgis_hub.layers import FeedResult, Layer

FEED = "accu"
FORMAT_VERSION = 1
AREAS_KEY = "project-areas.geojson"
OFFSETS_KEY = "offsets"
TREND_KEY = "trend.parquet"
BOUNDS: dict[str, tuple[int, int]] = {
    AREAS_KEY: (300, 600),
    OFFSETS_KEY: (400, 700),
    TREND_KEY: (1000, 4000),
}
AREAS_FIELDS = (
    "project_id",
    "name",
    "method_family",
    "changed",
    "trend_class",
    "slope_per_year",
    "mk_p_value",
    "fitted_years",
)
OFFSETS_FIELDS = (
    "offset_id",
    "offset_type",
    "statutory_part",
    "stated_area_ha",
    "computed_area_ha",
    "decision_year",
    "trend_class",
    "slope_per_year",
    "mk_p_value",
    "fitted_years",
    "is_small_site",
    "surroundings_class",
)
TREND_FIELDS = (
    "project_id",
    "year",
    "extent",
    "ndvi_median",
    "ndvi_mean",
    "valid_fraction",
    "observation_count",
    "baseline_available",
)
ACCU_LICENCE = "CC BY 4.0"
ACCU_ATTRIBUTION = (
    "ACCU Scheme project register and project areas: Clean Energy Regulator (CC BY 4.0). "
    "NDVI trends derived from DEA Sentinel-2 ARD, Geoscience Australia (CC BY 4.0), "
    "by accu-tracker."
)


def _bool_text(values: pd.Series) -> pd.Series:
    """File geodatabases have no boolean type: store 'true', 'false' or null."""

    def convert(value: Any) -> str | None:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return None
        return "true" if bool(value) else "false"

    return values.map(convert).astype(object)


def _entry(export_dir: Path, files: Mapping[str, Any], key: str) -> tuple[Path, dict[str, Any]]:
    entry = files.get(key)
    if entry is None:
        raise ContractError(f"accu: manifest has no entry {key!r}")
    path = export_dir / str(entry["file"])
    if not path.is_file():
        raise ContractError(f"accu: {entry['file']} named by the manifest is missing")
    return path, dict(entry)


def _geo(
    export_dir: Path,
    files: Mapping[str, Any],
    key: str,
    fields: tuple[str, ...],
    bounds: Mapping[str, tuple[int, int]],
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    path, entry = _entry(export_dir, files, key)
    if entry.get("target_crs") != "EPSG:4326":
        raise ContractError(
            f"accu: {key} target_crs is {entry.get('target_crs')!r}, expected 'EPSG:4326'"
        )
    frame = gpd.read_file(path)
    require_epsg(frame, 4326, f"accu {key}")
    require_columns(frame, fields, f"accu {key}")
    require_count(len(frame), bounds[key], f"accu {key}")
    if len(frame) != entry["rows"]:
        raise ContractError(f"accu {key}: {len(frame)} features, manifest says {entry['rows']}")
    return frame[[*fields, "geometry"]].copy(), entry


def read_accu(
    export_dir: Path, bounds: Mapping[str, tuple[int, int]] | None = None
) -> FeedResult:
    bounds = bounds if bounds is not None else BOUNDS
    manifest_path = export_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ContractError(f"accu: no manifest.json in {export_dir}")
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    if manifest.get("format_version") != FORMAT_VERSION:
        raise ContractError(
            f"accu: manifest format_version {manifest.get('format_version')}, "
            f"expected {FORMAT_VERSION}"
        )
    as_of = str(manifest["as_of"])
    files = manifest.get("files", {})

    areas, _ = _geo(export_dir, files, AREAS_KEY, AREAS_FIELDS, bounds)
    areas["changed"] = _bool_text(areas["changed"])
    layers = [
        Layer(
            name="accu_project_areas",
            title="ACCU project areas (WA)",
            kind="feature",
            frame=areas,
            snippet="WA ACCU Scheme project areas with their NDVI trend class.",
            licence=ACCU_LICENCE,
            attribution=ACCU_ATTRIBUTION,
            as_of=as_of,
        )
    ]

    notes: list[str] = []
    if OFFSETS_KEY in files:
        offsets, entry = _geo(export_dir, files, OFFSETS_KEY, OFFSETS_FIELDS, bounds)
        for field in ("licence", "attribution"):
            if not entry.get(field):
                raise ContractError(f"accu: offsets entry has no {field}")
        offsets["is_small_site"] = _bool_text(offsets["is_small_site"])
        layers.append(
            Layer(
                name="accu_offsets",
                title="WA environmental offsets",
                kind="feature",
                frame=offsets,
                snippet="WA Offsets Register sites with NDVI trend and surroundings class.",
                licence=str(entry["licence"]),
                attribution=str(entry["attribution"]),
                as_of=str(entry.get("offsets_as_of", as_of)),
            )
        )
    else:
        reason = manifest.get("skipped", {}).get(OFFSETS_KEY, "no reason given")
        notes.append(f"accu: offsets skipped upstream: {reason}")

    trend_path, trend_entry = _entry(export_dir, files, TREND_KEY)
    trend = pd.read_parquet(trend_path)
    require_columns(trend, TREND_FIELDS, f"accu {TREND_KEY}")
    require_count(len(trend), bounds[TREND_KEY], f"accu {TREND_KEY}")
    if len(trend) != trend_entry["rows"]:
        raise ContractError(
            f"accu {TREND_KEY}: {len(trend)} rows, manifest says {trend_entry['rows']}"
        )
    trend = trend[list(TREND_FIELDS)].copy()
    trend["year"] = trend["year"].astype("int32")
    trend["observation_count"] = trend["observation_count"].astype("int32")
    trend["baseline_available"] = _bool_text(trend["baseline_available"])
    layers.append(
        Layer(
            name="accu_trend",
            title="ACCU vegetation trend by year",
            kind="table",
            frame=trend,
            snippet="Annual median NDVI per ACCU project (1 August to 31 October window).",
            licence=ACCU_LICENCE,
            attribution=ACCU_ATTRIBUTION,
            as_of=as_of,
        )
    )
    return FeedResult(
        feed=FEED,
        source_version=hashlib.sha256(raw).hexdigest(),
        as_of=as_of,
        layers=tuple(layers),
        notes=tuple(notes),
    )
```

**Step 5: Run the tests**

Run: `E pytest tests/test_feed_accu.py -v`
Expected: 10 passed (5 parametrised drift cases).

---

### Task 5: bushfire history fetch and cache

**Files:**
- Create: `src/arcgis_hub/feeds/bushfire.py` (first part), `tests/bushfire_fixtures.py`, `tests/test_feed_bushfire_history.py`

**Step 1: Write the fixtures** (`tests/bushfire_fixtures.py`)

```python
"""A tiny bushfire-exposure site served from memory."""

from __future__ import annotations

import json

HEADER = (
    "utc_date,poa_code_2021,radius_m,buildings_exposed,hotspots,abs_dwellings_exposed,"
    "osm_buildings_per_dwelling,filter_profile,building_version_id\n"
)


def _square(x: float, y: float) -> list[list[list[float]]]:
    return [[[x, y], [x + 0.1, y], [x + 0.1, y + 0.1], [x, y + 0.1], [x, y]]]


def _collection(features: list[dict[str, object]]) -> bytes:
    return json.dumps({"type": "FeatureCollection", "features": features}).encode()


def site_files(latest: str = "2026-12-08") -> dict[str, bytes]:
    postal = [
        {"type": "Feature", "properties": {"poa_code_2021": code},
         "geometry": {"type": "Polygon", "coordinates": _square(115 + i, -32)}}
        for i, code in enumerate(["6000", "6056", "6558"])
    ]
    buffers = [
        {"type": "Feature", "properties": {"radius_m": radius, "hotspots": 2},
         "geometry": {"type": "Polygon", "coordinates": _square(116, -32)}}
        for radius in (1000, 5000, 10000)
    ]
    return {
        "status.json": json.dumps({"latest_date": latest}).encode(),
        "data/history/2026-12-06.csv": (
            HEADER
            + "2026-12-06,6000,1000,2,1,1.5,1.2,default,v1\n"
            + "2026-12-06,6000,5000,10,1,8.0,1.2,default,v1\n"
            + "2026-12-06,6000,10000,30,1,25.0,1.2,default,v1\n"
        ).encode(),
        "data/history/2026-12-08.csv": (
            HEADER
            + "2026-12-08,6056,1000,0,2,0.0,,default,v1\n"
            + "2026-12-08,6056,5000,4,2,3.0,1.3,default,v1\n"
            + "2026-12-08,6056,10000,9,2,7.0,1.3,default,v1\n"
        ).encode(),
        "data/postal_areas.geojson": _collection(postal),
        "data/buffers_latest.geojson": _collection(buffers),
    }


class FakeFetcher:
    """Serves ``files``; any other path is absent, as a 403 or 404 would be."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.requests: list[str] = []

    def get(self, path: str) -> bytes | None:
        self.requests.append(path)
        return self.files.get(path)
```

**Step 2: Write the failing tests** (`tests/test_feed_bushfire_history.py`)

```python
"""History files are cached; only new dates and the last few are fetched again."""

from datetime import date
from pathlib import Path

from arcgis_hub.feeds.bushfire import sync_history, window_dates
from tests.bushfire_fixtures import FakeFetcher, site_files

LATEST = date(2026, 12, 8)


def test_window_dates_end_on_the_latest_date() -> None:
    days = window_dates(LATEST, 3)
    assert days == [date(2026, 12, 6), date(2026, 12, 7), LATEST]


def test_first_sync_requests_every_date_and_keeps_the_present_ones(tmp_path: Path) -> None:
    fetcher = FakeFetcher(site_files())
    history = sync_history(fetcher, tmp_path, LATEST, window_days=10, refresh_days=5)
    assert len(fetcher.requests) == 10
    assert sorted(history) == [date(2026, 12, 6), LATEST]
    assert (tmp_path / "history" / "2026-12-06.csv").is_file()


def test_second_sync_refetches_only_the_refresh_window(tmp_path: Path) -> None:
    files = site_files()
    sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    fetcher = FakeFetcher(files)
    history = sync_history(fetcher, tmp_path, LATEST, window_days=10, refresh_days=5)
    assert fetcher.requests == [f"data/history/2026-12-0{d}.csv" for d in range(4, 9)]
    assert sorted(history) == [date(2026, 12, 6), LATEST]


def test_a_date_that_disappears_is_dropped_from_the_cache(tmp_path: Path) -> None:
    files = site_files()
    sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    del files["data/history/2026-12-06.csv"]
    history = sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    assert sorted(history) == [LATEST]
    assert not (tmp_path / "history" / "2026-12-06.csv").exists()


def test_dates_that_leave_the_window_are_deleted(tmp_path: Path) -> None:
    files = site_files()
    sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    history = sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=2, refresh_days=2)
    assert sorted(history) == [LATEST]
    assert not (tmp_path / "history" / "2026-12-06.csv").exists()
```

**Step 3: Run them to see them fail**

Run: `E pytest tests/test_feed_bushfire_history.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.feeds.bushfire'`.

**Step 4: Write the first part of `src/arcgis_hub/feeds/bushfire.py`**

```python
"""Read bushfire-exposure's public site files.

Contract: status.json (latest_date), data/history/YYYY-MM-DD.csv (one file per date that has
rows, columns CSV_COLUMNS), data/postal_areas.geojson (every Postal Area outline) and
data/buffers_latest.geojson (one feature per radius). See bushfire-exposure
src/fire_exposure/publish/site.py and render.py.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Protocol


class Fetcher(Protocol):
    def get(self, path: str) -> bytes | None:
        """The file's bytes, or None when the site does not have it."""
        ...


class HttpFetcher:
    """Reads the public site. CloudFront in front of a private bucket answers a missing
    file with 403, so 403 and 404 both mean absent."""

    def __init__(self, base_url: str, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def get(self, path: str) -> bytes | None:
        request = urllib.request.Request(
            f"{self.base_url}/{path}", headers={"User-Agent": "arcgis-hub"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data: bytes = response.read()
                return data
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return None
            raise


def window_dates(latest: date, window_days: int) -> list[date]:
    return [latest - timedelta(days=n) for n in range(window_days - 1, -1, -1)]


def sync_history(
    fetcher: Fetcher, cache_dir: Path, latest: date, *, window_days: int, refresh_days: int
) -> dict[date, bytes]:
    """Bring the cached history up to date and return every file in the window.

    Dates older than the refresh window are fetched once; a date with no file is remembered
    in absent.json so it is not asked for again. The last ``refresh_days`` dates are always
    fetched because bushfire-exposure revises them.
    """
    history_dir = cache_dir / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    absent_file = cache_dir / "absent.json"
    absent = set(json.loads(absent_file.read_text())) if absent_file.is_file() else set()
    days = window_dates(latest, window_days)
    refresh_from = latest - timedelta(days=refresh_days - 1)
    found: dict[date, bytes] = {}
    for day in days:
        name = day.isoformat()
        path = history_dir / f"{name}.csv"
        if day < refresh_from and (path.is_file() or name in absent):
            if path.is_file():
                found[day] = path.read_bytes()
            continue
        data = fetcher.get(f"data/history/{name}.csv")
        if data is None:
            absent.add(name)
            path.unlink(missing_ok=True)
        else:
            absent.discard(name)
            path.write_bytes(data)
            found[day] = data
    keep = {day.isoformat() for day in days}
    for old in history_dir.glob("*.csv"):
        if old.stem not in keep:
            old.unlink()
    absent_file.write_text(json.dumps(sorted(absent & keep)))
    return found
```

**Step 5: Run the tests**

Run: `E pytest tests/test_feed_bushfire_history.py -v`
Expected: 5 passed.

---

### Task 6: bushfire daily table and postal-area summary

**Files:**
- Modify: `src/arcgis_hub/feeds/bushfire.py`
- Create: `tests/test_feed_bushfire_frames.py`

**Step 1: Write the failing tests** (`tests/test_feed_bushfire_frames.py`)

```python
"""History CSVs become one typed table; postal areas get summary fields."""

from datetime import date

import geopandas as gpd
import pandas as pd
import pytest

from arcgis_hub.errors import ContractError
from arcgis_hub.feeds.bushfire import daily_frame, postal_frame
from tests.bushfire_fixtures import HEADER, site_files

LATEST = date(2026, 12, 8)


def _history() -> dict[date, bytes]:
    files = site_files()
    return {
        date(2026, 12, 6): files["data/history/2026-12-06.csv"],
        LATEST: files["data/history/2026-12-08.csv"],
    }


def test_daily_frame_types_and_drops_the_building_version() -> None:
    daily = daily_frame(_history())
    assert len(daily) == 6
    assert "building_version_id" not in daily.columns
    assert str(daily["radius_m"].dtype) == "int32"
    assert str(daily["buildings_exposed"].dtype) == "int32"
    assert daily["utc_date"].dt.tz is not None
    assert list(daily["poa_code_2021"].unique()) == ["6000", "6056"]


def test_daily_frame_rejects_changed_columns() -> None:
    bad = HEADER.replace("hotspots", "hotspot_count").encode()
    with pytest.raises(ContractError, match="columns"):
        daily_frame({LATEST: bad})


def test_daily_frame_rejects_an_unknown_radius() -> None:
    data = (HEADER + "2026-12-08,6056,2000,1,1,1.0,1.0,default,v1\n").encode()
    with pytest.raises(ContractError, match=r"radius_m values \[2000\]"):
        daily_frame({LATEST: data})


def test_daily_frame_needs_rows() -> None:
    with pytest.raises(ContractError, match="no history rows"):
        daily_frame({LATEST: HEADER.encode()})


def test_postal_frame_adds_summary_fields() -> None:
    outlines = gpd.read_file(site_files()["data/postal_areas.geojson"])
    frame = postal_frame(outlines, daily_frame(_history()), LATEST, date(2025, 12, 9))
    rows = frame.set_index("poa_code_2021")
    assert rows.loc["6000", "exposed_days"] == 1
    assert rows.loc["6000", "max_buildings_exposed"] == 30
    assert rows.loc["6000", "latest_10km"] == 0
    assert (rows.loc["6056", "latest_1km"], rows.loc["6056", "latest_5km"]) == (0, 4)
    assert rows.loc["6056", "latest_10km"] == 9
    assert rows.loc["6558"].loc[["exposed_days", "max_buildings_exposed"]].tolist() == [0, 0]
    assert set(frame["window_start"]) == {"2025-12-09"}
    assert set(frame["window_end"]) == {"2026-12-08"}
    assert isinstance(frame, gpd.GeoDataFrame) and str(frame["exposed_days"].dtype) == "int32"
    assert not frame.drop(columns="geometry").isna().any().any()
    assert isinstance(rows, pd.DataFrame)
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_feed_bushfire_frames.py -v`
Expected: FAIL with `ImportError: cannot import name 'daily_frame'`.

**Step 3: Add to `src/arcgis_hub/feeds/bushfire.py`**

Add `import io` and these imports at the top:

```python
import geopandas as gpd
import pandas as pd

from arcgis_hub.errors import ContractError
```

Then append:

```python
CSV_COLUMNS = (
    "utc_date",
    "poa_code_2021",
    "radius_m",
    "buildings_exposed",
    "hotspots",
    "abs_dwellings_exposed",
    "osm_buildings_per_dwelling",
    "filter_profile",
    "building_version_id",
)
RADII = (1000, 5000, 10000)
LATEST_COLUMNS = ("latest_1km", "latest_5km", "latest_10km")
SUMMARY_COLUMNS = ("exposed_days", "max_buildings_exposed", *LATEST_COLUMNS)


def daily_frame(history: dict[date, bytes]) -> pd.DataFrame:
    frames = []
    for day, data in sorted(history.items()):
        frame = pd.read_csv(
            io.BytesIO(data),
            dtype={"poa_code_2021": str, "filter_profile": str, "building_version_id": str},
        )
        if tuple(frame.columns) != CSV_COLUMNS:
            raise ContractError(
                f"bushfire history {day}: columns {list(frame.columns)}, "
                f"expected {list(CSV_COLUMNS)}"
            )
        frames.append(frame)
    daily = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if daily.empty:
        raise ContractError("bushfire: no history rows in the window")
    unknown = sorted(set(int(r) for r in daily["radius_m"]) - set(RADII))
    if unknown:
        raise ContractError(f"bushfire: unexpected radius_m values {unknown}")
    daily["utc_date"] = pd.to_datetime(daily["utc_date"], utc=True)
    for column in ("radius_m", "buildings_exposed", "hotspots"):
        daily[column] = daily[column].astype("int32")
    daily = daily.drop(columns=["building_version_id"])
    return daily.sort_values(["utc_date", "poa_code_2021", "radius_m"]).reset_index(drop=True)


def postal_summary(daily: pd.DataFrame, latest: date) -> pd.DataFrame:
    exposed = daily[daily["buildings_exposed"] > 0]
    days = exposed.groupby("poa_code_2021")["utc_date"].nunique().rename("exposed_days")
    peak = daily.groupby("poa_code_2021")["buildings_exposed"].max()
    on_latest = daily[daily["utc_date"].dt.date == latest]
    if on_latest.empty:
        latest_counts = pd.DataFrame(columns=list(LATEST_COLUMNS))
    else:
        latest_counts = on_latest.pivot_table(
            index="poa_code_2021", columns="radius_m", values="buildings_exposed", aggfunc="sum"
        )
        latest_counts = latest_counts.reindex(columns=list(RADII))
        latest_counts.columns = list(LATEST_COLUMNS)
    summary = pd.concat([days, peak.rename("max_buildings_exposed"), latest_counts], axis=1)
    return summary.reindex(columns=list(SUMMARY_COLUMNS))


def postal_frame(
    outlines: gpd.GeoDataFrame, daily: pd.DataFrame, latest: date, window_start: date
) -> gpd.GeoDataFrame:
    summary = postal_summary(daily, latest)
    frame = outlines[["poa_code_2021", "geometry"]].merge(
        summary, left_on="poa_code_2021", right_index=True, how="left"
    )
    for column in SUMMARY_COLUMNS:
        frame[column] = frame[column].fillna(0).astype("int32")
    frame["window_start"] = window_start.isoformat()
    frame["window_end"] = latest.isoformat()
    return frame
```

**Step 4: Run the tests**

Run: `E pytest tests/test_feed_bushfire_frames.py -v`
Expected: 5 passed.

---

### Task 7: bushfire feed end to end

**Files:**
- Modify: `src/arcgis_hub/feeds/bushfire.py`
- Create: `tests/test_feed_bushfire.py`

**Step 1: Write the failing tests** (`tests/test_feed_bushfire.py`)

```python
"""read_bushfire checks freshness and the contract, then returns three layers."""

from datetime import date
from pathlib import Path

import pytest

from arcgis_hub.errors import ContractError, StaleUpstreamError
from arcgis_hub.feeds.bushfire import read_bushfire
from tests.bushfire_fixtures import FakeFetcher, site_files

TODAY = date(2026, 12, 9)
TINY = (1, 10)


def _read(files: dict[str, bytes], tmp_path: Path, today: date = TODAY):  # type: ignore[no-untyped-def]
    return read_bushfire(
        FakeFetcher(files), tmp_path, today, window_days=10, postal_bounds=TINY
    )


def test_returns_three_layers(tmp_path: Path) -> None:
    result = _read(site_files(), tmp_path)
    assert result.feed == "bushfire" and result.as_of == "2026-12-08"
    names = [(layer.name, layer.kind, len(layer.frame)) for layer in result.layers]
    assert names == [
        ("fire_postal_areas", "feature", 3),
        ("fire_exposure_daily", "table", 6),
        ("fire_buffers_latest", "feature", 3),
    ]
    assert all(layer.licence == "ODbL 1.0" for layer in result.layers)
    assert result.notes == ()


def test_same_content_gives_the_same_version(tmp_path: Path) -> None:
    files = site_files()
    first = _read(files, tmp_path).source_version
    assert _read(files, tmp_path).source_version == first
    files["data/history/2026-12-08.csv"] = files["data/history/2026-12-08.csv"].replace(
        b",4,2,3.0", b",5,2,3.0"
    )
    assert _read(files, tmp_path).source_version != first


def test_two_days_old_is_a_note(tmp_path: Path) -> None:
    result = _read(site_files(), tmp_path, date(2026, 12, 10))
    assert result.notes == ("upstream stale: latest_date 2026-12-08 is 2 days old",)


def test_four_days_old_fails(tmp_path: Path) -> None:
    with pytest.raises(StaleUpstreamError, match="4 days old"):
        _read(site_files(), tmp_path, date(2026, 12, 12))


def test_missing_outlines_name_the_prerequisite(tmp_path: Path) -> None:
    files = site_files()
    del files["data/postal_areas.geojson"]
    with pytest.raises(ContractError, match="postal_areas.geojson is not published"):
        _read(files, tmp_path)


def test_wrong_buffer_count_fails(tmp_path: Path) -> None:
    files = site_files()
    files["data/buffers_latest.geojson"] = b'{"type": "FeatureCollection", "features": []}'
    with pytest.raises(ContractError, match="0 rows, expected 3 to 3"):
        _read(files, tmp_path)


def test_status_without_a_date_fails(tmp_path: Path) -> None:
    files = site_files()
    files["status.json"] = b'{"latest_date": null}'
    with pytest.raises(ContractError, match="no latest_date"):
        _read(files, tmp_path)
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_feed_bushfire.py -v`
Expected: FAIL with `ImportError: cannot import name 'read_bushfire'`.

**Step 3: Append to `src/arcgis_hub/feeds/bushfire.py`**

Add `import hashlib` to the imports, plus:

```python
from arcgis_hub.contract import require_columns, require_count, require_epsg
from arcgis_hub.errors import StaleUpstreamError
from arcgis_hub.layers import FeedResult, Layer
```

Then append:

```python
FEED = "bushfire"
STATUS_PATH = "status.json"
POSTAL_PATH = "data/postal_areas.geojson"
BUFFERS_PATH = "data/buffers_latest.geojson"
POSTAL_BOUNDS = (380, 390)
LICENCE = "ODbL 1.0"
ATTRIBUTION = (
    "OpenStreetMap contributors (ODbL); NASA FIRMS (LANCE/EOSDIS); Australian Bureau of "
    "Statistics (CC BY 4.0); Digital Earth Australia Hotspots, Geoscience Australia. "
    "Per-postcode aggregates by bushfire-exposure."
)


def _required(fetcher: Fetcher, path: str, missing: str) -> bytes:
    data = fetcher.get(path)
    if data is None:
        raise ContractError(missing)
    return data


def read_bushfire(
    fetcher: Fetcher,
    cache_dir: Path,
    today: date,
    *,
    window_days: int = 365,
    stale_fail_days: int = 3,
    refresh_days: int = 5,
    postal_bounds: tuple[int, int] | None = None,
) -> FeedResult:
    postal_bounds = postal_bounds if postal_bounds is not None else POSTAL_BOUNDS
    status = json.loads(_required(fetcher, STATUS_PATH, "bushfire: status.json not found"))
    if not status.get("latest_date"):
        raise ContractError("bushfire: status.json has no latest_date")
    latest = date.fromisoformat(str(status["latest_date"]))
    age = (today - latest).days
    if age > stale_fail_days:
        raise StaleUpstreamError(
            f"bushfire: latest_date {latest} is {age} days old (limit {stale_fail_days})"
        )
    notes = [f"upstream stale: latest_date {latest} is {age} days old"] if age > 1 else []

    history = sync_history(
        fetcher, cache_dir, latest, window_days=window_days, refresh_days=refresh_days
    )
    daily = daily_frame(history)

    postal_bytes = _required(
        fetcher,
        POSTAL_PATH,
        "bushfire: data/postal_areas.geojson is not published "
        "(prerequisite story on the bushfire-exposure board)",
    )
    outlines = gpd.read_file(io.BytesIO(postal_bytes))
    require_epsg(outlines, 4326, "bushfire postal_areas")
    require_columns(outlines, ["poa_code_2021"], "bushfire postal_areas")
    require_count(len(outlines), postal_bounds, "bushfire postal_areas")
    outlines["poa_code_2021"] = outlines["poa_code_2021"].astype(str)

    buffers_bytes = _required(fetcher, BUFFERS_PATH, "bushfire: buffers_latest.geojson not found")
    buffers = gpd.read_file(io.BytesIO(buffers_bytes))
    require_count(len(buffers), (len(RADII), len(RADII)), "bushfire buffers_latest")
    require_columns(buffers, ["radius_m", "hotspots"], "bushfire buffers_latest")
    buffers = buffers[["radius_m", "hotspots", "geometry"]].copy()
    buffers["radius_m"] = buffers["radius_m"].astype("int32")
    buffers["hotspots"] = buffers["hotspots"].astype("int32")

    window_start = window_dates(latest, window_days)[0]
    digest = hashlib.sha256()
    digest.update(latest.isoformat().encode())
    digest.update(daily.to_csv(index=False).encode())
    digest.update(postal_bytes)
    digest.update(buffers_bytes)

    as_of = latest.isoformat()
    common = {"licence": LICENCE, "attribution": ATTRIBUTION, "as_of": as_of}
    layers = (
        Layer(
            name="fire_postal_areas",
            title="Postal areas: building exposure to active fire",
            kind="feature",
            frame=postal_frame(outlines, daily, latest, window_start),
            snippet="WA Postal Areas with days of building exposure and the latest counts.",
            **common,
        ),
        Layer(
            name="fire_exposure_daily",
            title="Daily building exposure by postal area",
            kind="table",
            frame=daily,
            snippet="Buildings within 1, 5 and 10 km of a FIRMS hotspot, per day and postal area.",
            **common,
        ),
        Layer(
            name="fire_buffers_latest",
            title="Hotspot buffers, latest day",
            kind="feature",
            frame=buffers,
            snippet="Union of the 1, 5 and 10 km buffers around the latest day's hotspots.",
            **common,
        ),
    )
    return FeedResult(
        feed=FEED,
        source_version=digest.hexdigest(),
        as_of=as_of,
        layers=layers,
        notes=tuple(notes),
    )
```

If mypy rejects `**common` against `Layer`'s typed fields, pass `licence=LICENCE, attribution=ATTRIBUTION, as_of=as_of` explicitly in each call instead.

**Step 4: Run the tests**

Run: `E pytest tests/test_feed_bushfire.py -v`
Expected: 7 passed.

---

### Task 8: file geodatabase writer

**Files:**
- Create: `src/arcgis_hub/fgdb.py`, `tests/test_fgdb.py`

**Step 1: Write the failing tests** (`tests/test_fgdb.py`)

```python
"""Layers become zipped file geodatabases that keep long field names and 32-bit ints."""

import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely.geometry import Polygon

from arcgis_hub.fgdb import directory_bytes, write_zipped_fgdb
from arcgis_hub.layers import Layer


def _layer(name: str, frame: pd.DataFrame, kind: str) -> Layer:
    return Layer(name, name, kind, frame, "s", "CC BY 4.0", "a", "2026-12-08")  # type: ignore[arg-type]


def _unzip(zip_path: Path, into: Path) -> Path:
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(into)
    return into / f"{zip_path.stem}.gdb"


def test_feature_layer_round_trip(tmp_path: Path) -> None:
    frame = gpd.GeoDataFrame(
        {"poa_code_2021": ["6000"], "max_buildings_exposed": [30]},
        geometry=[Polygon([(115, -32), (116, -32), (116, -31)])],
        crs="EPSG:4326",
    )
    zip_path = write_zipped_fgdb(_layer("fire_postal_areas", frame, "feature"), tmp_path / "w")
    assert zip_path.name == "fire_postal_areas.zip"
    gdb = _unzip(zip_path, tmp_path / "out")
    back = pyogrio.read_dataframe(gdb, layer="fire_postal_areas")
    assert "max_buildings_exposed" in back.columns
    assert back.crs.to_epsg() == 4326


def test_table_round_trip_narrows_int64(tmp_path: Path) -> None:
    frame = pd.DataFrame(
        {"utc_date": pd.to_datetime(["2026-12-08"], utc=True), "buildings_exposed": [3]}
    )
    zip_path = write_zipped_fgdb(_layer("fire_exposure_daily", frame, "table"), tmp_path / "w")
    back = pyogrio.read_dataframe(_unzip(zip_path, tmp_path / "out"), layer="fire_exposure_daily")
    assert list(back.columns) == ["utc_date", "buildings_exposed"]
    assert str(back["buildings_exposed"].dtype) == "int32"


def test_rewrite_replaces_the_previous_output(tmp_path: Path) -> None:
    frame = pd.DataFrame({"a": [1, 2]})
    first = write_zipped_fgdb(_layer("t", frame, "table"), tmp_path)
    second = write_zipped_fgdb(_layer("t", frame.head(1), "table"), tmp_path)
    assert first == second
    assert pyogrio.read_info(tmp_path / "t.gdb", layer="t")["features"] == 1
    assert directory_bytes(tmp_path / "t.gdb") > 0
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_fgdb.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.fgdb'`.

**Step 3: Write `src/arcgis_hub/fgdb.py`**

```python
"""Write one layer to <name>.gdb and zip it as <name>.zip.

ArcGIS Online overwrites a hosted layer only from a file with the same name and type as the
one it was published from, so the zip name is fixed per layer.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

import pandas as pd
import pyogrio

from arcgis_hub.layers import Layer

INT32_MIN, INT32_MAX = -(2**31), 2**31 - 1


def _narrow_ints(frame: pd.DataFrame) -> pd.DataFrame:
    """GDAL writes Integer64 as Float64 for older ArcGIS targets; use 32-bit where it fits."""
    out = frame.copy()
    for column in out.columns:
        series = out[column]
        if str(series.dtype) == "int64" and (
            series.empty or (series.min() >= INT32_MIN and series.max() <= INT32_MAX)
        ):
            out[column] = series.astype("int32")
    return out


def write_zipped_fgdb(layer: Layer, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    gdb = out_dir / f"{layer.name}.gdb"
    zip_path = out_dir / f"{layer.name}.zip"
    shutil.rmtree(gdb, ignore_errors=True)
    zip_path.unlink(missing_ok=True)
    pyogrio.write_dataframe(
        _narrow_ints(layer.frame), gdb, layer=layer.name, driver="OpenFileGDB"
    )
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(gdb.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(out_dir).as_posix())
    return zip_path


def directory_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
```

**Step 4: Run the tests**

Run: `E pytest tests/test_fgdb.py -v`
Expected: 3 passed.

---

### Task 9: ArcGIS Online client and its in-memory fake

**Files:**
- Create: `src/arcgis_hub/agol.py`, `tests/fakes.py`, `tests/test_agol.py`

**Step 1: Write the failing tests** (`tests/test_agol.py`)

```python
"""agol.py imports arcgis lazily; the fake behaves like the client the publisher uses."""

import subprocess
import sys
from pathlib import Path

import pandas as pd

from arcgis_hub.fgdb import write_zipped_fgdb
from arcgis_hub.layers import Layer
from tests.fakes import FakeClient


def test_importing_agol_does_not_import_arcgis() -> None:
    code = "import sys, arcgis_hub.agol; print('arcgis' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


def test_fake_add_publish_overwrite_count(tmp_path: Path) -> None:
    layer = Layer("t", "T", "table", pd.DataFrame({"a": [1, 2]}), "s", "l", "a", "2026-12-08")
    client = FakeClient()
    zip_path = write_zipped_fgdb(layer, tmp_path)
    source = client.add_fgdb(zip_path, "T", ["arcgis-hub", "layer:t"], "folder")
    service = client.publish(source, "arcgis_hub_t")
    assert client.count(service) == 2
    write_zipped_fgdb(Layer("t", "T", "table", pd.DataFrame({"a": [1]}), "s", "l", "a", "x"), tmp_path)
    client.overwrite(service, zip_path)
    assert client.count(service) == 1
    assert {item.type for item in client.items("arcgis-hub")} == {
        "File Geodatabase",
        "Feature Service",
    }
    assert all(item.access == "private" for item in client.items("arcgis-hub"))
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_agol.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.agol'`.

**Step 3: Write `src/arcgis_hub/agol.py`**

```python
"""The only module that talks to ArcGIS Online. arcgis is imported inside methods, so the
offline suite never loads it. Covered by the live tests (tests/test_live.py)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from arcgis_hub.errors import CredentialError, PublishError

HUB_TAG = "arcgis-hub"


@dataclass(frozen=True)
class ItemInfo:
    id: str
    type: str
    title: str
    tags: tuple[str, ...]
    size: int
    access: str


class HubClient(Protocol):
    def items(self, tag: str) -> list[ItemInfo]: ...
    def add_fgdb(self, zip_path: Path, title: str, tags: Sequence[str], folder: str) -> str: ...
    def publish(self, source_item_id: str, service_name: str) -> str: ...
    def overwrite(self, service_item_id: str, zip_path: Path) -> None: ...
    def update_metadata(self, item_id: str, properties: Mapping[str, str]) -> None: ...
    def make_private(self, item_id: str) -> None: ...
    def count(self, service_item_id: str) -> int: ...
    def get_data(self, item_id: str) -> Any: ...


class ArcGISClient:
    """ArcGIS for Personal Use offers no API keys, so the client signs in with the built-in
    username and password (design section 4)."""

    def __init__(self, gis: Any) -> None:
        self._gis = gis

    @classmethod
    def sign_in(cls, url: str, username: str, password: str) -> ArcGISClient:
        from arcgis.gis import GIS

        try:
            gis = GIS(url, username, password)
        except Exception as exc:
            raise CredentialError(f"ArcGIS Online sign-in failed: {exc}") from exc
        return cls(gis)

    def _item(self, item_id: str) -> Any:
        item = self._gis.content.get(item_id)
        if item is None:
            raise PublishError(f"item {item_id} not found")
        return item

    def items(self, tag: str) -> list[ItemInfo]:
        owner = self._gis.users.me.username
        found = self._gis.content.search(query=f'tags:"{tag}" AND owner:{owner}', max_items=1000)
        return [
            ItemInfo(
                id=str(item.id),
                type=str(item.type),
                title=str(item.title),
                tags=tuple(item.tags),
                size=int(item.size or 0),
                access=str(item.access),
            )
            for item in found
            if tag in item.tags
        ]

    def add_fgdb(self, zip_path: Path, title: str, tags: Sequence[str], folder: str) -> str:
        from arcgis.gis import ItemProperties, ItemTypeEnum

        target = self._gis.content.folders.create(folder, exist_ok=True)
        properties = ItemProperties(
            title=title, item_type=ItemTypeEnum.FILE_GEODATABASE, tags=list(tags)
        )
        item = target.add(item_properties=properties, file=str(zip_path)).result()
        return str(item.id)

    def publish(self, source_item_id: str, service_name: str) -> str:
        service = self._item(source_item_id).publish(
            publish_parameters={"name": service_name}, file_type="fileGeodatabase"
        )
        return str(service.id)

    def overwrite(self, service_item_id: str, zip_path: Path) -> None:
        from arcgis.features import FeatureLayerCollection

        collection = FeatureLayerCollection.fromitem(self._item(service_item_id))
        result = collection.manager.overwrite(str(zip_path))
        if not (isinstance(result, dict) and result.get("success")):
            raise PublishError(f"overwrite of {service_item_id} failed: {result}")

    def update_metadata(self, item_id: str, properties: Mapping[str, str]) -> None:
        if not self._item(item_id).update(item_properties=dict(properties)):
            raise PublishError(f"metadata update of {item_id} failed")

    def make_private(self, item_id: str) -> None:
        from arcgis.gis import SharingLevel

        self._item(item_id).sharing.sharing_level = SharingLevel.PRIVATE

    def count(self, service_item_id: str) -> int:
        item = self._item(service_item_id)
        layers = list(item.layers or []) + list(item.tables or [])
        if len(layers) != 1:
            raise PublishError(f"{service_item_id} has {len(layers)} layers and tables, expected 1")
        return int(layers[0].query(where="1=1", return_count_only=True))

    def get_data(self, item_id: str) -> Any:
        return self._item(item_id).get_data()
```

**Step 4: Write `tests/fakes.py`**

```python
"""An in-memory ArcGIS Online that follows the HubClient protocol."""

from __future__ import annotations

import tempfile
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pyogrio

from arcgis_hub.agol import ItemInfo


def zip_rows(zip_path: Path) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(tmp)
        gdb = next(Path(tmp).glob("*.gdb"))
        layer = str(pyogrio.list_layers(gdb)[0][0])
        return int(pyogrio.read_info(gdb, layer=layer)["features"])


class FakeClient:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}
        self.overwrite_failures = 0
        self.count_offset = 0
        self.calls: list[str] = []
        self._next = 0

    def _new_id(self) -> str:
        self._next += 1
        return f"item{self._next:03d}"

    def items(self, tag: str) -> list[ItemInfo]:
        return [
            ItemInfo(i, s["type"], s["title"], tuple(s["tags"]), int(s["size"]), s["access"])
            for i, s in self.store.items()
            if tag in s["tags"]
        ]

    def add_fgdb(self, zip_path: Path, title: str, tags: Sequence[str], folder: str) -> str:
        self.calls.append(f"add {title}")
        item_id = self._new_id()
        self.store[item_id] = {
            "type": "File Geodatabase",
            "title": title,
            "tags": tuple(tags),
            "size": zip_path.stat().st_size,
            "access": "private",
            "folder": folder,
            "zip": zip_path,
        }
        return item_id

    def publish(self, source_item_id: str, service_name: str) -> str:
        self.calls.append(f"publish {service_name}")
        source = self.store[source_item_id]
        item_id = self._new_id()
        self.store[item_id] = {
            "type": "Feature Service",
            "title": source["title"],
            "tags": source["tags"],
            "size": source["size"] * 2,
            "access": "private",
            "rows": zip_rows(source["zip"]),
            "name": service_name,
        }
        return item_id

    def overwrite(self, service_item_id: str, zip_path: Path) -> None:
        self.calls.append(f"overwrite {service_item_id}")
        if self.overwrite_failures:
            self.overwrite_failures -= 1
            raise RuntimeError("simulated overwrite failure")
        service = self.store[service_item_id]
        service["rows"] = zip_rows(zip_path)
        service["size"] = zip_path.stat().st_size * 2

    def update_metadata(self, item_id: str, properties: Mapping[str, str]) -> None:
        self.store[item_id]["metadata"] = dict(properties)

    def make_private(self, item_id: str) -> None:
        self.store[item_id]["access"] = "private"

    def count(self, service_item_id: str) -> int:
        return int(self.store[service_item_id]["rows"]) + self.count_offset

    def get_data(self, item_id: str) -> Any:
        return self.store[item_id].get("data", {})
```

**Step 5: Run the tests**

Run: `E pytest tests/test_agol.py -v`
Expected: 2 passed.

---

### Task 10: item registry

**Files:**
- Create: `src/arcgis_hub/registry.py`, `tests/test_registry.py`

**Step 1: Write the failing tests** (`tests/test_registry.py`)

```python
"""The registry maps layer names to item IDs and can be rebuilt from tags."""

from pathlib import Path

import pandas as pd

from arcgis_hub.fgdb import write_zipped_fgdb
from arcgis_hub.layers import Layer
from arcgis_hub.registry import Entry, Registry
from tests.fakes import FakeClient


def test_missing_file_loads_empty(tmp_path: Path) -> None:
    registry = Registry.load(tmp_path / "registry.json")
    assert registry.entries == {} and registry.feeds == {}


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "state" / "registry.json"
    registry = Registry(entries={"t": Entry("svc", "src", 2)}, feeds={"accu": "abc"})
    registry.save(path)
    assert Registry.load(path) == registry
    assert not path.with_suffix(".tmp").exists()


def test_rebuild_from_tags(tmp_path: Path) -> None:
    client = FakeClient()
    layer = Layer("t", "T", "table", pd.DataFrame({"a": [1, 2]}), "s", "l", "a", "x")
    source = client.add_fgdb(write_zipped_fgdb(layer, tmp_path), "T", ["arcgis-hub", "layer:t"], "f")
    service = client.publish(source, "arcgis_hub_t")
    rebuilt = Registry.rebuild(client)
    assert rebuilt.entries == {"t": Entry(service, source, 2)}
    assert rebuilt.feeds == {}
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_registry.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.registry'`.

**Step 3: Write `src/arcgis_hub/registry.py`**

```python
"""Layer name to item IDs, and the source version last published per feed."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from arcgis_hub.agol import HUB_TAG, HubClient


@dataclass
class Entry:
    service_item_id: str
    source_item_id: str
    rows: int


@dataclass
class Registry:
    entries: dict[str, Entry] = field(default_factory=dict)
    feeds: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Registry:
        if not path.is_file():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            entries={name: Entry(**value) for name, value in raw.get("entries", {}).items()},
            feeds={str(k): str(v) for k, v in raw.get("feeds", {}).items()},
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "entries": {name: asdict(entry) for name, entry in sorted(self.entries.items())},
            "feeds": dict(sorted(self.feeds.items())),
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    @classmethod
    def rebuild(cls, client: HubClient) -> Registry:
        """Recover entries from item tags. Feeds stay empty, so the next run publishes."""
        services: dict[str, str] = {}
        sources: dict[str, str] = {}
        for item in client.items(HUB_TAG):
            layer = next((t[len("layer:") :] for t in item.tags if t.startswith("layer:")), None)
            if layer is None:
                continue
            if item.type == "Feature Service":
                services[layer] = item.id
            elif item.type == "File Geodatabase":
                sources[layer] = item.id
        entries = {
            name: Entry(service_id, sources.get(name, ""), client.count(service_id))
            for name, service_id in services.items()
        }
        return cls(entries=entries)
```

**Step 4: Run the tests**

Run: `E pytest tests/test_registry.py -v`
Expected: 3 passed.

---

### Task 11: credit guard

**Files:**
- Create: `src/arcgis_hub/budget.py`, `tests/test_budget.py`

**Step 1: Write the failing tests** (`tests/test_budget.py`)

```python
"""Hosted feature storage costs 2.4 credits per 10 MB per month."""

import pytest

from arcgis_hub.budget import BYTES_PER_10MB, annual_credits, check_budget
from arcgis_hub.errors import BudgetError


def test_ten_megabytes_for_a_year_is_28_8_credits() -> None:
    assert annual_credits(BYTES_PER_10MB, 2.4) == pytest.approx(28.8)


def test_replaced_items_do_not_count_twice() -> None:
    current = {"a": BYTES_PER_10MB, "b": BYTES_PER_10MB}
    projected = check_budget(
        current, {"b"}, [BYTES_PER_10MB], factor=1.0, rate=2.4, ceiling=150
    )
    assert projected == pytest.approx(57.6)


def test_over_the_ceiling_refuses() -> None:
    with pytest.raises(BudgetError, match="exceeds the ceiling of 150"):
        check_budget({}, set(), [6 * BYTES_PER_10MB], factor=1.0, rate=2.4, ceiling=150)
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_budget.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.budget'`.

**Step 3: Write `src/arcgis_hub/budget.py`**

```python
"""Projected yearly credit burn of hosted feature storage."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence

from arcgis_hub.errors import BudgetError

BYTES_PER_10MB = 10 * 1024 * 1024


def annual_credits(total_bytes: int, rate: float) -> float:
    return total_bytes / BYTES_PER_10MB * rate * 12


def check_budget(
    current: Mapping[str, int],
    replacing: Collection[str],
    new_bytes: Sequence[int],
    *,
    factor: float,
    rate: float,
    ceiling: float,
) -> float:
    kept = sum(size for item_id, size in current.items() if item_id not in replacing)
    projected = annual_credits(kept + int(sum(new_bytes) * factor), rate)
    if projected > ceiling:
        raise BudgetError(
            f"projected {projected:.1f} credits a year exceeds the ceiling of {ceiling:.0f}"
        )
    return projected
```

**Step 4: Run the tests**

Run: `E pytest tests/test_budget.py -v`
Expected: 3 passed.

---

### Task 12: publish a feed

**Files:**
- Create: `src/arcgis_hub/publish.py`, `tests/test_publish.py`

**Step 1: Write the failing tests** (`tests/test_publish.py`)

```python
"""publish_feed creates, overwrites, verifies and records; it never publishes half a feed."""

from pathlib import Path

import pandas as pd
import pytest

from arcgis_hub.config import Settings
from arcgis_hub.errors import BudgetError, PublishError
from arcgis_hub.layers import FeedResult, Layer
from arcgis_hub.publish import publish_feed
from arcgis_hub.registry import Registry
from tests.fakes import FakeClient


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        org_url="https://example.invalid",
        credit_ceiling=150,
        credits_per_10mb_month=2.4,
        size_factor=1.5,
        folders={"accu": "accu-tracker", "bushfire": "bushfire-exposure"},
        accu_export_dir=tmp_path / "export",
        bushfire_site_url="https://example.invalid",
        window_days=365,
        stale_fail_days=3,
        refresh_days=5,
    )


def feed(version: str, rows: int = 2) -> FeedResult:
    frame = pd.DataFrame({"project_id": [f"ERF{i}" for i in range(rows)], "year": [2024] * rows})
    layer = Layer("accu_trend", "ACCU trend", "table", frame, "snip", "CC BY 4.0", "CER", "2026-12-02")
    return FeedResult("accu", version, "2026-12-02", (layer,))


def run(result: FeedResult, client: FakeClient, tmp_path: Path, settings: Settings, **kw):  # type: ignore[no-untyped-def]
    registry = Registry.load(tmp_path / "registry.json")
    sleeps: list[float] = []
    outcome = publish_feed(
        result, client, registry, tmp_path / "registry.json", settings, tmp_path / "work",
        sleep=sleeps.append, **kw,
    )
    return outcome, sleeps


def test_first_publish_creates_tags_and_metadata(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    outcome, _ = run(feed("v1"), client, tmp_path, settings)
    assert outcome.result == "published" and outcome.layers == ["accu_trend"]
    registry = Registry.load(tmp_path / "registry.json")
    entry = registry.entries["accu_trend"]
    assert registry.feeds == {"accu": "v1"} and entry.rows == 2
    service = client.store[entry.service_item_id]
    assert service["tags"] == ("arcgis-hub", "source:accu", "layer:accu_trend")
    assert service["metadata"]["licenseInfo"] == "CC BY 4.0"
    assert service["metadata"]["accessInformation"] == "CER"
    assert client.store[entry.source_item_id]["folder"] == "accu-tracker"


def test_same_version_is_unchanged(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    calls = len(client.calls)
    outcome, _ = run(feed("v1"), client, tmp_path, settings)
    assert outcome.result == "unchanged" and len(client.calls) == calls


def test_new_version_overwrites_and_keeps_the_item(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    first = Registry.load(tmp_path / "registry.json").entries["accu_trend"]
    run(feed("v2", rows=3), client, tmp_path, settings)
    second = Registry.load(tmp_path / "registry.json").entries["accu_trend"]
    assert second.service_item_id == first.service_item_id and second.rows == 3
    assert client.calls[-1] == f"overwrite {first.service_item_id}"


def test_overwrite_retries_once_after_60_seconds(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    client.overwrite_failures = 1
    outcome, sleeps = run(feed("v2"), client, tmp_path, settings)
    assert outcome.result == "published" and sleeps == [60.0]


def test_second_overwrite_failure_propagates(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    client.overwrite_failures = 2
    with pytest.raises(RuntimeError, match="simulated"):
        run(feed("v2"), client, tmp_path, settings)
    assert Registry.load(tmp_path / "registry.json").feeds == {"accu": "v1"}


def test_count_mismatch_fails(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    client.count_offset = 1
    with pytest.raises(PublishError, match="3 hosted rows, 2 in the source"):
        run(feed("v1"), client, tmp_path, settings)


def test_budget_refusal_adds_nothing(tmp_path: Path, settings: Settings) -> None:
    tight = Settings(**{**settings.__dict__, "credit_ceiling": 0.0})
    client = FakeClient()
    with pytest.raises(BudgetError):
        run(feed("v1"), client, tmp_path, tight)
    assert client.store == {}


def test_dry_run_adds_nothing(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    outcome, _ = run(feed("v1"), client, tmp_path, settings, dry_run=True)
    assert outcome.result == "dry-run" and outcome.projected_credits is not None
    assert client.store == {}
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_publish.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.publish'`.

**Step 3: Write `src/arcgis_hub/publish.py`**

```python
"""Turn a validated FeedResult into hosted layers."""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from arcgis_hub.agol import HUB_TAG, HubClient
from arcgis_hub.budget import check_budget
from arcgis_hub.config import Settings
from arcgis_hub.errors import PrivacyError, PublishError
from arcgis_hub.fgdb import directory_bytes, write_zipped_fgdb
from arcgis_hub.layers import FeedResult, Layer
from arcgis_hub.registry import Entry, Registry

RETRY_DELAY_S = 60.0


@dataclass
class Outcome:
    feed: str
    result: str
    source_version: str
    as_of: str
    layers: list[str] = field(default_factory=list)
    projected_credits: float | None = None
    sizes_before: dict[str, int] = field(default_factory=dict)
    sizes_after: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def hub_tags(feed: str, layer: str) -> list[str]:
    return [HUB_TAG, f"source:{feed}", f"layer:{layer}"]


def item_properties(layer: Layer, result: FeedResult) -> dict[str, str]:
    return {
        "snippet": layer.snippet,
        "description": (
            f"{layer.snippet}\n\nAs of {layer.as_of}. Source version "
            f"{result.source_version[:12]}. Published by arcgis-hub."
        ),
        "licenseInfo": layer.licence,
        "accessInformation": layer.attribution,
    }


def service_sizes(client: HubClient) -> dict[str, int]:
    return {i.id: i.size for i in client.items(HUB_TAG) if i.type == "Feature Service"}


def with_retry(action: Callable[[], None], sleep: Callable[[float], None]) -> None:
    try:
        action()
    except Exception:
        sleep(RETRY_DELAY_S)
        action()


def publish_feed(
    result: FeedResult,
    client: HubClient,
    registry: Registry,
    registry_path: Path,
    settings: Settings,
    work_dir: Path,
    *,
    dry_run: bool = False,
    sleep: Callable[[float], None] = time.sleep,
) -> Outcome:
    base = {
        "feed": result.feed,
        "source_version": result.source_version,
        "as_of": result.as_of,
        "notes": list(result.notes),
    }
    if registry.feeds.get(result.feed) == result.source_version:
        return Outcome(result="unchanged", **base)  # type: ignore[arg-type]

    zips = {layer.name: write_zipped_fgdb(layer, work_dir) for layer in result.layers}
    new_bytes = [directory_bytes(work_dir / f"{name}.gdb") for name in zips]
    before = service_sizes(client)
    replacing = {registry.entries[n].service_item_id for n in zips if n in registry.entries}
    projected = check_budget(
        before,
        replacing,
        new_bytes,
        factor=settings.size_factor,
        rate=settings.credits_per_10mb_month,
        ceiling=settings.credit_ceiling,
    )
    if dry_run:
        return Outcome(  # type: ignore[arg-type]
            result="dry-run",
            layers=list(zips),
            projected_credits=projected,
            sizes_before=before,
            sizes_after=before,
            **base,
        )

    folder = settings.folders[result.feed]
    for layer in result.layers:
        zip_path = zips[layer.name]
        existing = registry.entries.get(layer.name)
        if existing is None:
            source_id = client.add_fgdb(
                zip_path, layer.title, hub_tags(result.feed, layer.name), folder
            )
            service_id = client.publish(source_id, f"arcgis_hub_{layer.name}")
            entry = Entry(service_id, source_id, len(layer.frame))
        else:
            with_retry(
                functools.partial(client.overwrite, existing.service_item_id, zip_path), sleep
            )
            entry = Entry(existing.service_item_id, existing.source_item_id, len(layer.frame))
        registry.entries[layer.name] = entry
        registry.save(registry_path)
        client.update_metadata(entry.service_item_id, item_properties(layer, result))
        hosted = client.count(entry.service_item_id)
        if hosted != len(layer.frame):
            raise PublishError(
                f"{layer.name}: {hosted} hosted rows, {len(layer.frame)} in the source"
            )

    registry.feeds[result.feed] = result.source_version
    registry.save(registry_path)
    return Outcome(  # type: ignore[arg-type]
        result="published",
        layers=list(zips),
        projected_credits=projected,
        sizes_before=before,
        sizes_after=service_sizes(client),
        **base,
    )


def privacy_sweep(client: HubClient) -> None:
    offenders = [item for item in client.items(HUB_TAG) if item.access != "private"]
    for item in offenders:
        client.make_private(item.id)
    if offenders:
        names = ", ".join(f"{i.title} ({i.id}, was {i.access})" for i in offenders)
        raise PrivacyError(f"reset to private: {names}")


def check_hosted(client: HubClient, registry: Registry) -> list[str]:
    problems = []
    for name, entry in sorted(registry.entries.items()):
        hosted = client.count(entry.service_item_id)
        if hosted != entry.rows:
            problems.append(f"{name}: {hosted} hosted rows, registry says {entry.rows}")
    return problems
```

If mypy accepts the `**base` calls without the `type: ignore` comments, remove the comments (mypy strict reports unused ignores).

**Step 4: Run the tests**

Run: `E pytest tests/test_publish.py -v`
Expected: 8 passed.

**Step 5: Add the privacy and check tests** (append to `tests/test_publish.py`)

```python
from arcgis_hub.errors import PrivacyError  # noqa: E402
from arcgis_hub.publish import check_hosted, privacy_sweep  # noqa: E402


def test_privacy_sweep_resets_and_fails(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    service_id = Registry.load(tmp_path / "registry.json").entries["accu_trend"].service_item_id
    client.store[service_id]["access"] = "public"
    with pytest.raises(PrivacyError, match="was public"):
        privacy_sweep(client)
    assert client.store[service_id]["access"] == "private"
    privacy_sweep(client)


def test_check_hosted_reports_drift(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    registry = Registry.load(tmp_path / "registry.json")
    assert check_hosted(client, registry) == []
    client.count_offset = 1
    assert check_hosted(client, registry) == ["accu_trend: 3 hosted rows, registry says 2"]
```

Move the two imports to the top of the file with the others and drop the `noqa` comments.

**Step 6: Run the tests**

Run: `E pytest tests/test_publish.py -v`
Expected: 10 passed.

---

### Task 13: run records and content backup

**Files:**
- Create: `src/arcgis_hub/runs.py`, `src/arcgis_hub/content.py`, `tests/test_runs_content.py`

**Step 1: Write the failing tests** (`tests/test_runs_content.py`)

```python
"""Each run leaves a JSON record; web content definitions back up to content/."""

import json
from datetime import UTC, datetime
from pathlib import Path

from arcgis_hub.content import backup_content
from arcgis_hub.errors import ContractError
from arcgis_hub.publish import Outcome
from arcgis_hub.runs import latest_runs, write_run
from tests.fakes import FakeClient

START = datetime(2026, 12, 9, 4, 30, tzinfo=UTC)
END = datetime(2026, 12, 9, 4, 31, 30, tzinfo=UTC)


def test_published_run_record(tmp_path: Path) -> None:
    outcome = Outcome("accu", "published", "abc", "2026-12-02", layers=["accu_trend"])
    path = write_run(tmp_path, "accu", START, END, outcome, None)
    assert path.name == "20261209T043000Z-accu.json"
    record = json.loads(path.read_text())
    assert record["result"] == "published" and record["duration_s"] == 90.0
    assert record["error"] is None and record["layers"] == ["accu_trend"]


def test_failed_run_record_names_the_error(tmp_path: Path) -> None:
    path = write_run(tmp_path, "bushfire", START, END, None, ContractError("bad columns"))
    record = json.loads(path.read_text())
    assert record["result"] == "failed"
    assert record["error"] == "ContractError: bad columns"


def test_latest_runs_takes_the_newest_per_feed(tmp_path: Path) -> None:
    write_run(tmp_path, "accu", START, END, None, ContractError("old"))
    later = datetime(2026, 12, 10, 4, 30, tzinfo=UTC)
    write_run(tmp_path, "accu", later, later, Outcome("accu", "unchanged", "abc", "x"), None)
    assert latest_runs(tmp_path)["accu"]["result"] == "unchanged"
    assert latest_runs(tmp_path / "absent") == {}


def test_backup_content_writes_sorted_json(tmp_path: Path) -> None:
    client = FakeClient()
    client.store["m1"] = {
        "type": "Web Map", "title": "Fire exposure: WA", "tags": ("arcgis-hub",),
        "size": 1, "access": "private", "data": {"b": 1, "a": 2},
    }
    client.store["x1"] = {
        "type": "PDF", "title": "ignored", "tags": ("arcgis-hub",), "size": 1, "access": "private",
    }
    written = backup_content(client, tmp_path)
    assert written == [tmp_path / "web-maps" / "fire-exposure-wa.json"]
    assert written[0].read_text() == '{\n  "a": 2,\n  "b": 1\n}\n'
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_runs_content.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.runs'`.

**Step 3: Write `src/arcgis_hub/runs.py`**

```python
"""One JSON record per run in <data root>/runs/."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from arcgis_hub.publish import Outcome


def write_run(
    runs_dir: Path,
    feed: str,
    started: datetime,
    finished: datetime,
    outcome: Outcome | None,
    error: BaseException | None,
) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = asdict(outcome) if outcome is not None else {"feed": feed}
    record.update(
        {
            "started_at": started.isoformat(),
            "finished_at": finished.isoformat(),
            "duration_s": round((finished - started).total_seconds(), 1),
            "result": outcome.result if outcome is not None and error is None else "failed",
            "error": f"{type(error).__name__}: {error}" if error is not None else None,
        }
    )
    path = runs_dir / f"{started:%Y%m%dT%H%M%SZ}-{feed}.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def latest_runs(runs_dir: Path) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    if not runs_dir.is_dir():
        return latest
    for path in sorted(runs_dir.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        latest[str(record["feed"])] = record
    return latest
```

**Step 4: Write `src/arcgis_hub/content.py`**

```python
"""Back up web map, Dashboard and Experience Builder definitions tagged arcgis-hub."""

from __future__ import annotations

import json
import re
from pathlib import Path

from arcgis_hub.agol import HUB_TAG, HubClient

CONTENT_FOLDERS = {
    "Web Map": "web-maps",
    "Dashboard": "dashboards",
    "Web Experience": "experiences",
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def backup_content(client: HubClient, out_dir: Path) -> list[Path]:
    written = []
    for item in sorted(client.items(HUB_TAG), key=lambda i: (i.type, i.title)):
        folder = CONTENT_FOLDERS.get(item.type)
        if folder is None:
            continue
        path = out_dir / folder / f"{slug(item.title)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(client.get_data(item.id), indent=2, sort_keys=True) + "\n"
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written
```

**Step 5: Run the tests**

Run: `E pytest tests/test_runs_content.py -v`
Expected: 4 passed.

---

### Task 14: the `hub` command

**Files:**
- Create: `src/arcgis_hub/cli.py`, `tests/test_cli.py`

**Step 1: Write the failing tests** (`tests/test_cli.py`)

```python
"""The hub command: exit codes, lock, run records."""

import fcntl
import json
from datetime import date
from pathlib import Path

import pytest

from arcgis_hub import cli
from arcgis_hub.config import Paths, Settings
from arcgis_hub.feeds import accu
from tests.conftest import TINY_ACCU_BOUNDS
from tests.fakes import FakeClient


@pytest.fixture
def setup(tmp_path: Path, accu_export: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(accu, "BOUNDS", TINY_ACCU_BOUNDS)
    settings = Settings(
        org_url="https://example.invalid", credit_ceiling=150, credits_per_10mb_month=2.4,
        size_factor=1.5, folders={"accu": "accu-tracker", "bushfire": "bushfire-exposure"},
        accu_export_dir=accu_export, bushfire_site_url="https://example.invalid",
        window_days=365, stale_fail_days=3, refresh_days=5,
    )
    client = FakeClient()
    kwargs = {
        "settings": settings,
        "paths": Paths(root=tmp_path / "data"),
        "client_factory": lambda s: client,
        "today": date(2026, 12, 9),
    }
    return kwargs, client


def _records(kwargs) -> list[dict[str, object]]:  # type: ignore[no-untyped-def]
    runs = kwargs["paths"].runs
    return [json.loads(p.read_text()) for p in sorted(runs.glob("*.json"))]


def test_publish_then_unchanged(setup, capsys: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    kwargs, client = setup
    assert cli.main(["publish", "accu"], **kwargs) == 0
    assert cli.main(["publish", "accu"], **kwargs) == 0
    assert [r["result"] for r in _records(kwargs)][-1] == "unchanged"
    assert len([s for s in client.store.values() if s["type"] == "Feature Service"]) == 3
    assert "accu: unchanged" in capsys.readouterr().out


def test_contract_error_exits_1_and_records_it(setup) -> None:  # type: ignore[no-untyped-def]
    kwargs, _ = setup
    (kwargs["settings"].accu_export_dir / "manifest.json").unlink()
    assert cli.main(["publish", "accu"], **kwargs) == 1
    record = _records(kwargs)[-1]
    assert record["result"] == "failed" and "ContractError" in str(record["error"])


def test_unexpected_error_exits_1_and_records_it(setup) -> None:  # type: ignore[no-untyped-def]
    kwargs, _ = setup

    def broken(settings):  # type: ignore[no-untyped-def]
        raise RuntimeError("service unavailable")

    kwargs["client_factory"] = broken
    assert cli.main(["publish", "accu"], **kwargs) == 1
    assert _records(kwargs)[-1]["error"] == "RuntimeError: service unavailable"


def test_missing_credentials_exit_3(setup, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    kwargs, _ = setup
    monkeypatch.delenv(cli.USER_ENV, raising=False)
    monkeypatch.delenv(cli.PASSWORD_ENV, raising=False)
    kwargs["client_factory"] = cli.connect
    assert cli.main(["publish", "accu"], **kwargs) == 3


def test_held_lock_exits_0_without_a_run(setup) -> None:  # type: ignore[no-untyped-def]
    kwargs, client = setup
    lock = kwargs["paths"].lock_file
    lock.parent.mkdir(parents=True)
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        assert cli.main(["publish", "accu"], **kwargs) == 0
    assert client.store == {}


def test_check_and_status(setup, capsys: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    kwargs, client = setup
    cli.main(["publish", "accu"], **kwargs)
    assert cli.main(["check"], **kwargs) == 0
    assert cli.main(["status"], **kwargs) == 0
    out = capsys.readouterr().out
    assert "check passed" in out and "projected credits a year" in out
    client.count_offset = 1
    assert cli.main(["check"], **kwargs) == 1


def test_backup_content_writes_to_the_given_folder(setup, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    kwargs, client = setup
    client.store["m1"] = {
        "type": "Web Map", "title": "ACCU", "tags": ("arcgis-hub",), "size": 1,
        "access": "private", "data": {},
    }
    assert cli.main(["backup-content", "--out", str(tmp_path / "content")], **kwargs) == 0
    assert (tmp_path / "content" / "web-maps" / "accu.json").is_file()
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_cli.py -v`
Expected: FAIL with `ImportError: cannot import name 'cli'`.

**Step 3: Write `src/arcgis_hub/cli.py`**

```python
"""The hub command. Exit codes: 0 ok or nothing to do, 1 a HubError, 3 credentials."""

from __future__ import annotations

import argparse
import fcntl
import os
import sys
import traceback
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from arcgis_hub.agol import HUB_TAG, ArcGISClient, HubClient
from arcgis_hub.budget import annual_credits
from arcgis_hub.config import Paths, Settings
from arcgis_hub.content import backup_content
from arcgis_hub.errors import CredentialError, HubError
from arcgis_hub.feeds.accu import read_accu
from arcgis_hub.feeds.bushfire import HttpFetcher, read_bushfire
from arcgis_hub.layers import FeedResult
from arcgis_hub.publish import Outcome, check_hosted, privacy_sweep, publish_feed
from arcgis_hub.registry import Registry
from arcgis_hub.runs import latest_runs, write_run

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_CREDENTIAL = 3
USER_ENV = "ARCGIS_HUB_USERNAME"
PASSWORD_ENV = "ARCGIS_HUB_PASSWORD"
FEEDS = ("accu", "bushfire")
REPO_CONTENT = Path(__file__).resolve().parents[2] / "content"

ClientFactory = Callable[[Settings], HubClient]


def connect(settings: Settings) -> HubClient:
    username = os.environ.get(USER_ENV)
    password = os.environ.get(PASSWORD_ENV)
    if not username or not password:
        raise CredentialError(
            f"{USER_ENV} and {PASSWORD_ENV} must be set; run under op run --env-file .env.tpl"
        )
    return ArcGISClient.sign_in(settings.org_url, username, password)


def read_feed(feed: str, settings: Settings, paths: Paths, today: date) -> FeedResult:
    if feed == "accu":
        return read_accu(settings.accu_export_dir)
    return read_bushfire(
        HttpFetcher(settings.bushfire_site_url),
        paths.cache / "bushfire",
        today,
        window_days=settings.window_days,
        stale_fail_days=settings.stale_fail_days,
        refresh_days=settings.refresh_days,
    )


@contextmanager
def hub_lock(path: Path) -> Iterator[bool]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hub", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    publish = sub.add_parser("publish", help="publish one feed")
    publish.add_argument("feed", choices=FEEDS)
    publish.add_argument("--dry-run", action="store_true", help="validate and project credits")
    sub.add_parser("status", help="items, sizes, credit projection, last runs")
    sub.add_parser("check", help="items private, hosted row counts match the registry")
    backup = sub.add_parser("backup-content", help="save web content definitions")
    backup.add_argument("--out", type=Path, default=REPO_CONTENT)
    return parser


def _publish(
    feed: str,
    dry_run: bool,
    settings: Settings,
    paths: Paths,
    client_factory: ClientFactory,
    today: date,
) -> int:
    started = datetime.now(UTC)
    with hub_lock(paths.lock_file) as acquired:
        if not acquired:
            print("another arcgis-hub publish is running; nothing to do")
            return EXIT_OK
        paths.ensure_layout()
        outcome: Outcome | None = None
        error: BaseException | None = None
        code = EXIT_OK
        try:
            result = read_feed(feed, settings, paths, today)
            client = client_factory(settings)
            registry = Registry.load(paths.registry_file)
            outcome = publish_feed(
                result, client, registry, paths.registry_file, settings, paths.work,
                dry_run=dry_run,
            )
            privacy_sweep(client)
        except CredentialError as exc:
            error, code = exc, EXIT_CREDENTIAL
            print(f"credential: {exc}", file=sys.stderr)
        except HubError as exc:
            error, code = exc, EXIT_FAIL
            print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        except Exception as exc:  # an arcgis or network failure: record it, then fail the unit
            error, code = exc, EXIT_FAIL
            traceback.print_exc()
        finally:
            record = write_run(paths.runs, feed, started, datetime.now(UTC), outcome, error)
        if outcome is not None and error is None:
            print(f"{feed}: {outcome.result} (as of {outcome.as_of}); run record {record.name}")
            for note in outcome.notes:
                print(f"note: {note}")
        return code


def _status(settings: Settings, paths: Paths, client: HubClient) -> int:
    registry = Registry.load(paths.registry_file)
    sizes = {i.id: i.size for i in client.items(HUB_TAG) if i.type == "Feature Service"}
    for name, entry in sorted(registry.entries.items()):
        megabytes = sizes.get(entry.service_item_id, 0) / 1_048_576
        print(f"{name}: item {entry.service_item_id}, {entry.rows} rows, {megabytes:.1f} MB")
    projected = annual_credits(sum(sizes.values()), settings.credits_per_10mb_month)
    print(f"projected credits a year: {projected:.1f} (ceiling {settings.credit_ceiling:.0f})")
    for feed, run in sorted(latest_runs(paths.runs).items()):
        print(f"last {feed} run: {run['result']} at {run['finished_at']}")
    return EXIT_OK


def _check(paths: Paths, client: HubClient) -> int:
    problems = check_hosted(client, Registry.load(paths.registry_file))
    try:
        privacy_sweep(client)
    except HubError as exc:
        problems.append(str(exc))
    for problem in problems:
        print(problem, file=sys.stderr)
    print("check passed" if not problems else f"check failed: {len(problems)} problem(s)")
    return EXIT_OK if not problems else EXIT_FAIL


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    paths: Paths | None = None,
    client_factory: ClientFactory = connect,
    today: date | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    settings = settings or Settings.load()
    paths = paths or Paths.from_env()
    today = today or datetime.now(UTC).date()
    if args.command == "publish":
        return _publish(args.feed, args.dry_run, settings, paths, client_factory, today)
    try:
        client = client_factory(settings)
    except CredentialError as exc:
        print(f"credential: {exc}", file=sys.stderr)
        return EXIT_CREDENTIAL
    if args.command == "status":
        return _status(settings, paths, client)
    if args.command == "check":
        return _check(paths, client)
    for path in backup_content(client, args.out):
        print(f"wrote {path}")
    return EXIT_OK
```

**Step 4: Run the tests**

Run: `E pytest tests/test_cli.py -v`
Expected: 7 passed.

**Step 5: Run the full suite and the lint gate**

```bash
E pytest -q
E ruff check src tests pro
E ruff format --check src tests pro
E mypy src
```

Expected: all tests pass; ruff and mypy print no errors. Fix formatting with `E ruff format src tests pro` if needed.

---

### Task 15: map book script for ArcGIS Pro

**Files:**
- Create: `src/arcgis_hub/mapbook.py`, `pro/make_map_book.py`, `tests/test_mapbook.py`
- Delete: `pro/.gitkeep`
- Modify: `.github/workflows/ci.yml` (mypy line becomes `mypy src pro`)

**Step 1: Write the failing tests** (`tests/test_mapbook.py`)

```python
"""The map book script, run against a fake arcpy."""

import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from arcgis_hub.mapbook import INDEX_QUERY, SignInError, map_book_filename, require_licence

SCRIPT = Path(__file__).resolve().parents[1] / "pro" / "make_map_book.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_map_book", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeSeries:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self.indexLayer = SimpleNamespace(definitionQuery="")
        self.refreshed = False

    def refresh(self) -> None:
        self.refreshed = True

    def exportToPDF(self, path: str, page_range_type: str = "ALL") -> None:
        Path(path).write_bytes(b"%PDF-1.7\n")


class FakeCursor:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows

    def __enter__(self) -> Any:
        return iter(self.rows)

    def __exit__(self, *exc: object) -> bool:
        return False


def fake_arcpy(series: FakeSeries, product: str = "ArcView", rows: Any = None) -> Any:
    layouts = [SimpleNamespace(mapSeries=series)]
    project = SimpleNamespace(listLayouts=lambda name: layouts if name == "Map book" else [])
    return SimpleNamespace(
        ProductInfo=lambda: product,
        mp=SimpleNamespace(ArcGISProject=lambda path: project),
        da=SimpleNamespace(SearchCursor=lambda layer, fields: FakeCursor(rows or [("2026-12-08",)])),
    )


def test_filename_needs_an_iso_date() -> None:
    assert map_book_filename("2026-12-08") == "fire-exposure-map-book-2026-12-08.pdf"
    with pytest.raises(ValueError):
        map_book_filename("8 Dec")


def test_require_licence() -> None:
    require_licence("ArcView")
    with pytest.raises(SignInError, match="Sign me in automatically"):
        require_licence("NotInitialized")


def test_export_sets_the_query_refreshes_and_writes(tmp_path: Path) -> None:
    script = load_script()
    series = FakeSeries()
    assert script.main(["--out-dir", str(tmp_path)], arcpy=fake_arcpy(series)) == 0
    assert series.indexLayer.definitionQuery == INDEX_QUERY and series.refreshed
    assert (tmp_path / "fire-exposure-map-book-2026-12-08.pdf").is_file()


def test_unlicensed_pro_exits_3(tmp_path: Path) -> None:
    script = load_script()
    assert script.main(["--out-dir", str(tmp_path)], arcpy=fake_arcpy(FakeSeries(), "NotInitialized")) == 3


def test_disabled_map_series_stops(tmp_path: Path) -> None:
    script = load_script()
    with pytest.raises(SystemExit, match="no enabled map series"):
        script.main(["--out-dir", str(tmp_path)], arcpy=fake_arcpy(FakeSeries(enabled=False)))
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_mapbook.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arcgis_hub.mapbook'`.

**Step 3: Write `src/arcgis_hub/mapbook.py`** (standard library only: it also runs in ArcGIS Pro's Python)

```python
"""Map book rules shared by pro/make_map_book.py and its tests."""

from __future__ import annotations

from datetime import date

INDEX_QUERY = "exposed_days > 0"
LAYOUT = "Map book"
LICENSED = frozenset({"ArcView", "ArcEditor", "ArcInfo"})
SIGN_IN_HELP = (
    "ArcGIS Pro is not signed in or not licensed on this machine. Open ArcGIS Pro, sign in "
    "to the arcgis-hub organisation with 'Sign me in automatically' ticked, close Pro, then "
    "run this script again."
)


class SignInError(Exception):
    """Pro's Named User sign-in is missing or has lapsed."""


def require_licence(product_info: str) -> None:
    if product_info not in LICENSED:
        raise SignInError(f"{SIGN_IN_HELP} (arcpy.ProductInfo() returned {product_info!r})")


def map_book_filename(window_end: str) -> str:
    date.fromisoformat(window_end)
    return f"fire-exposure-map-book-{window_end}.pdf"
```

**Step 4: Write `pro/make_map_book.py`**

```python
"""Export the bushfire-exposure map book from ArcGIS Pro on susanna.

Run it with Pro's Python while no scheduled task is running (docs/runbook.md):

    "%PROGRAMFILES%\\ArcGIS\\Pro\\bin\\Python\\scripts\\propy.bat" pro\\make_map_book.py ^
        --out-dir "%USERPROFILE%\\data\\arcgis-hub\\reports"
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from arcgis_hub.mapbook import (  # noqa: E402
    INDEX_QUERY,
    LAYOUT,
    SIGN_IN_HELP,
    SignInError,
    map_book_filename,
    require_licence,
)


def _import_arcpy() -> Any:
    try:
        import arcpy
    except (ImportError, RuntimeError) as exc:
        raise SignInError(f"{SIGN_IN_HELP} ({exc})") from exc
    return arcpy


def export_map_book(arcpy: Any, aprx_path: Path, out_dir: Path) -> Path:
    require_licence(str(arcpy.ProductInfo()))
    project = arcpy.mp.ArcGISProject(str(aprx_path))
    layouts = project.listLayouts(LAYOUT)
    if not layouts:
        raise SystemExit(f"{aprx_path} has no layout named {LAYOUT!r}; see docs/runbook.md")
    series = layouts[0].mapSeries
    if series is None or not series.enabled:
        raise SystemExit("the layout has no enabled map series; see docs/runbook.md")
    series.indexLayer.definitionQuery = INDEX_QUERY
    series.refresh()
    with arcpy.da.SearchCursor(series.indexLayer, ["window_end"]) as cursor:
        row = next(iter(cursor), None)
    if row is None:
        raise SystemExit("no postal area has exposure in the window; nothing to export")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / map_book_filename(str(row[0]))
    if hasattr(arcpy.mp, "CreateExportFormat"):
        series.export(arcpy.mp.CreateExportFormat("PDF", str(out)))
    else:
        series.exportToPDF(str(out), "ALL")
    return out


def main(argv: Sequence[str] | None = None, arcpy: Any = None) -> int:
    parser = argparse.ArgumentParser(description="Export the bushfire-exposure map book.")
    parser.add_argument("--aprx", type=Path, default=REPO / "pro" / "arcgis-hub.aprx")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        module = arcpy if arcpy is not None else _import_arcpy()
        out = export_map_book(module, args.aprx, args.out_dir)
    except SignInError as exc:
        print(exc, file=sys.stderr)
        return 3
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Then `rm pro/.gitkeep` and change the CI line `- run: mypy src` to `- run: mypy src pro`.

**Step 5: Run the tests and the gate**

```bash
E pytest tests/test_mapbook.py -v
E ruff check src tests pro && E ruff format --check src tests pro && E mypy src pro
```

Expected: 5 passed; no lint or type errors.

---

### Task 16: systemd units, installer and secret template

**Files:**
- Create: `system/arcgis-hub-feed.service.in`, `system/arcgis-hub-alert@.service`, `system/arcgis-hub-accu.timer`, `system/arcgis-hub-bushfire.timer`, `system/install.sh`, `.env.tpl`, `tests/test_system.py`
- Modify: `.gitignore` (add `!.env.tpl` after `.env.*`)

**Step 1: Write the failing tests** (`tests/test_system.py`)

```python
"""Unit templates alert, read credentials and persist; install.sh renders one service per feed.

The feed services are not systemd template units: a unit name with an instance after an at
sign matches the email pattern of the STANDARDS section 5 identity scan.
"""

import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SYSTEM = REPO / "system"


def test_feed_service_alerts_reads_credentials_and_pings_kuma() -> None:
    text = (SYSTEM / "arcgis-hub-feed.service.in").read_text()
    assert "OnFailure=arcgis-hub-alert@%n.service" in text
    assert "LoadCredential=op-service-account-token:" in text
    assert "LoadCredential=kuma-push-url:%h/.config/credstore/arcgis-hub-@FEED@-kuma-push-url" in text
    assert "op run --env-file .env.tpl -- @ENV_PREFIX@/bin/hub publish @FEED@" in text
    assert "ExecStartPost=" in text


def test_timers_are_persistent_and_start_their_feed() -> None:
    for feed, calendar in (("accu", "*-*-03 06:00:00 UTC"), ("bushfire", "*-*-* 04:30:00 UTC")):
        text = (SYSTEM / f"arcgis-hub-{feed}.timer").read_text()
        assert f"OnCalendar={calendar}" in text
        assert "Persistent=true" in text
        assert f"Unit=arcgis-hub-{feed}.service" in text


PATHS = (
    "--env-prefix", "/opt/envs/arcgis-hub",
    "--data-root", "/mnt/data/arcgis-hub",
    "--repo-dir", "/srv/arcgis-hub",
)


def _install(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SYSTEM / "install.sh"), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "HOME": str(tmp_path), "SYSTEMCTL": "true"},
        check=False,
    )


def test_install_dry_run_writes_nothing(tmp_path: Path) -> None:
    result = _install(tmp_path, "--dry-run", *PATHS)
    assert result.returncode == 0, result.stderr
    assert "would write" in result.stdout and "arcgis-hub-bushfire.service" in result.stdout
    assert "enable --now arcgis-hub-accu.timer arcgis-hub-bushfire.timer" in result.stdout
    assert not (tmp_path / ".config").exists()


def test_install_renders_one_service_per_feed(tmp_path: Path) -> None:
    result = _install(tmp_path, *PATHS)
    assert result.returncode == 0, result.stderr
    unit_dir = tmp_path / ".config" / "systemd" / "user"
    assert sorted(p.name for p in unit_dir.iterdir()) == [
        "arcgis-hub-accu.service",
        "arcgis-hub-accu.timer",
        "arcgis-hub-alert@.service",
        "arcgis-hub-bushfire.service",
        "arcgis-hub-bushfire.timer",
    ]
    service = (unit_dir / "arcgis-hub-bushfire.service").read_text()
    assert "/opt/envs/arcgis-hub/bin/hub publish bushfire" in service
    assert "arcgis-hub-bushfire-kuma-push-url" in service
    assert "WorkingDirectory=/srv/arcgis-hub" in service
    assert "@FEED@" not in service and "@ENV_PREFIX@" not in service


def test_install_rejects_a_relative_path(tmp_path: Path) -> None:
    assert _install(tmp_path, "--dry-run", "--data-root", "relative/path").returncode == 2


def test_env_template_holds_only_secret_references() -> None:
    lines = [
        line for line in (REPO / ".env.tpl").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert {line.split("=", 1)[0] for line in lines} == {
        "ARCGIS_HUB_USERNAME", "ARCGIS_HUB_PASSWORD", "DISCORD_WEBHOOK_URL",
    }
    assert all(line.split("=", 1)[1].startswith("op://luminosity/arcgis-hub/") for line in lines)
```

**Step 2: Run them to see them fail**

Run: `E pytest tests/test_system.py -v`
Expected: FAIL with `FileNotFoundError` for `system/arcgis-hub-feed.service.in`.

**Step 3: Write the units**

`system/arcgis-hub-feed.service.in` (install.sh renders it as `arcgis-hub-accu.service` and `arcgis-hub-bushfire.service`):

```ini
# Template for install.sh, which writes arcgis-hub-<feed>.service with @FEED@ replaced.
# Adapted from accu-tracker/system/accu-tracker.service and bushfire-exposure's units.
[Unit]
Description=arcgis-hub publish @FEED@
After=network-online.target
Wants=network-online.target
OnFailure=arcgis-hub-alert@%n.service

[Service]
Type=oneshot
WorkingDirectory=@REPO_DIR@
Environment=ARCGIS_HUB_DATA=@DATA_ROOT@
Environment=PATH=@ENV_PREFIX@/bin:%h/.local/bin:/usr/local/bin:/usr/bin:/bin
StandardOutput=append:%h/logs/arcgis-hub/@FEED@.log
StandardError=inherit
LoadCredential=op-service-account-token:%h/.config/credstore/op-service-account-token
LoadCredential=kuma-push-url:%h/.config/credstore/arcgis-hub-@FEED@-kuma-push-url
ExecStart=/bin/sh -ec 'OP_SERVICE_ACCOUNT_TOKEN="$$(cat "$$CREDENTIALS_DIRECTORY/op-service-account-token")"; \
    export OP_SERVICE_ACCOUNT_TOKEN; \
    exec op run --env-file .env.tpl -- @ENV_PREFIX@/bin/hub publish @FEED@'
# Runs only after ExecStart succeeds, so a missed run alerts through the Kuma push monitor.
ExecStartPost=/bin/sh -c 'curl -fsS -m 10 -o /dev/null "$$(cat "$$CREDENTIALS_DIRECTORY/kuma-push-url")?status=up&msg=OK"'
```

`system/arcgis-hub-alert@.service`:

```ini
# Adapted from bushfire-exposure/deploy/systemd/fire-exposure-alert@.service.
[Unit]
Description=Post a Discord alert that %i failed

[Service]
Type=oneshot
WorkingDirectory=@REPO_DIR@
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
LoadCredential=op-service-account-token:%h/.config/credstore/op-service-account-token
ExecStart=/bin/sh -ec 'OP_SERVICE_ACCOUNT_TOKEN="$$(cat "$$CREDENTIALS_DIRECTORY/op-service-account-token")"; \
    export OP_SERVICE_ACCOUNT_TOKEN; \
    url="$$(op run --no-masking --env-file .env.tpl -- printenv DISCORD_WEBHOOK_URL)"; \
    echo "url = $$url" | curl -fsS -m 10 -o /dev/null -K - \
    --form-string "content=arcgis-hub: %i failed on %H; see journalctl --user -u %i and the run records"'
```

`system/arcgis-hub-accu.timer`:

```ini
[Unit]
Description=Monthly arcgis-hub accu publish (3rd at 06:00 UTC, a day after accu-tracker)

[Timer]
OnCalendar=*-*-03 06:00:00 UTC
Persistent=true
Unit=arcgis-hub-accu.service

[Install]
WantedBy=timers.target
```

`system/arcgis-hub-bushfire.timer`:

```ini
[Unit]
Description=Daily arcgis-hub bushfire publish (04:30 UTC, after bushfire-exposure's site publish)

[Timer]
OnCalendar=*-*-* 04:30:00 UTC
Persistent=true
Unit=arcgis-hub-bushfire.service

[Install]
WantedBy=timers.target
```

**Step 4: Write `system/install.sh`** and `chmod +x system/install.sh`

```bash
#!/usr/bin/env bash
# Render the arcgis-hub user systemd units into ~/.config/systemd/user and enable the timers.
# Adapted from accu-tracker/system/install.sh.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYSTEMCTL="${SYSTEMCTL:-systemctl}"
ENV_PREFIX="$HOME/micromamba/envs/arcgis-hub"
DATA_ROOT="/mnt/data/arcgis-hub"
REPO_DIR="$HOME/projects/arcgis-hub"
DRY_RUN=0
TARGET_DIR="$HOME/.config/systemd/user"
LOG_DIR="$HOME/logs/arcgis-hub"
PATH_PATTERN='^/[A-Za-z0-9._/+-]+$'
FEEDS=(accu bushfire)
FEED_TEMPLATE=arcgis-hub-feed.service.in
STATIC_UNITS=(arcgis-hub-alert@.service arcgis-hub-accu.timer arcgis-hub-bushfire.timer)
TIMERS=(arcgis-hub-accu.timer arcgis-hub-bushfire.timer)

usage() {
    cat <<'USAGE'
Usage: system/install.sh [--dry-run] [--env-prefix DIR] [--data-root DIR] [--repo-dir DIR] [-h|--help]

Writes the arcgis-hub units to ~/.config/systemd/user, then runs systemctl --user
daemon-reload and enable --now for both timers.

  --dry-run          print the actions without writing or running anything
  --env-prefix DIR   conda/micromamba env prefix (default: $HOME/micromamba/envs/arcgis-hub)
  --data-root DIR    data root (default: /mnt/data/arcgis-hub)
  --repo-dir DIR     repo checkout holding .env.tpl (default: $HOME/projects/arcgis-hub)
USAGE
}

fail_usage() {
    echo "install.sh: $1" >&2
    usage >&2
    exit 2
}

while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        --env-prefix | --data-root | --repo-dir)
            [ $# -ge 2 ] || fail_usage "$1 needs a value"
            case "$1" in
                --env-prefix) ENV_PREFIX="$2" ;;
                --data-root) DATA_ROOT="$2" ;;
                --repo-dir) REPO_DIR="$2" ;;
            esac
            shift 2
            ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            fail_usage "unknown option: $1"
            ;;
    esac
done

for pair in "env prefix:$ENV_PREFIX" "data root:$DATA_ROOT" "repo dir:$REPO_DIR"; do
    if ! [[ ${pair#*:} =~ $PATH_PATTERN ]]; then
        echo "install.sh: ${pair%%:*} must be an absolute path of [A-Za-z0-9._/+-]: ${pair#*:}" >&2
        exit 2
    fi
done

# render TEMPLATE [FEED]: print the template with every placeholder replaced.
render() {
    local content
    [ -f "$1" ] || { echo "install.sh: missing template $1" >&2; exit 1; }
    content="$(cat "$1")"
    content=${content//@ENV_PREFIX@/$ENV_PREFIX}
    content=${content//@DATA_ROOT@/$DATA_ROOT}
    content=${content//@REPO_DIR@/$REPO_DIR}
    content=${content//@FEED@/${2:-}}
    if [[ $content =~ @[A-Z_]+@ ]]; then
        echo "install.sh: unresolved placeholder ${BASH_REMATCH[0]} in $1" >&2
        exit 1
    fi
    printf '%s\n' "$content"
}

# Render everything before writing anything, so a bad template leaves the old units in place.
UNITS=()
RENDERED=()
for feed in "${FEEDS[@]}"; do
    UNITS+=("arcgis-hub-$feed.service")
    RENDERED+=("$(render "$SCRIPT_DIR/$FEED_TEMPLATE" "$feed")")
done
for unit in "${STATIC_UNITS[@]}"; do
    UNITS+=("$unit")
    RENDERED+=("$(render "$SCRIPT_DIR/$unit")")
done

if [ "$DRY_RUN" -eq 1 ]; then
    echo "would mkdir -p $TARGET_DIR $LOG_DIR"
    for unit in "${UNITS[@]}"; do
        echo "would write $TARGET_DIR/$unit (env prefix $ENV_PREFIX, data root $DATA_ROOT, repo $REPO_DIR)"
    done
    echo "would run $SYSTEMCTL --user daemon-reload"
    echo "would run $SYSTEMCTL --user enable --now ${TIMERS[*]}"
    exit 0
fi

mkdir -p "$TARGET_DIR" "$LOG_DIR"
i=0
for unit in "${UNITS[@]}"; do
    printf '%s\n' "${RENDERED[$i]}" >"$TARGET_DIR/$unit"
    chmod 0644 "$TARGET_DIR/$unit"
    echo "wrote $TARGET_DIR/$unit"
    i=$((i + 1))
done

if [ ! -x "$ENV_PREFIX/bin/hub" ]; then
    echo "warning: $ENV_PREFIX/bin/hub is not executable; install the package before the first run" >&2
fi

"$SYSTEMCTL" --user daemon-reload
"$SYSTEMCTL" --user enable --now "${TIMERS[@]}"
```

**Step 5: Write `.env.tpl`** and add `!.env.tpl` to `.gitignore` directly after the `.env.*` line

```bash
# Secret references for `op run --env-file .env.tpl`. Every value is a 1Password secret
# reference; no secret is ever written to this file. Item arcgis-hub in the luminosity vault
# has one field per variable, named exactly like the variable's last path segment.
ARCGIS_HUB_USERNAME=op://luminosity/arcgis-hub/username
ARCGIS_HUB_PASSWORD=op://luminosity/arcgis-hub/password
DISCORD_WEBHOOK_URL=op://luminosity/arcgis-hub/DISCORD_WEBHOOK_URL
```

**Step 6: Run the tests**

```bash
E pytest tests/test_system.py -v
git check-ignore -q .env.tpl && echo ignored || echo tracked
```

Expected: 6 passed; `tracked`.

---

### Task 17: live tests (run by hand, never in gates)

**Files:**
- Create: `tests/test_live.py`

**Step 1: Write `tests/test_live.py`**

```python
"""Live checks. Run by hand from lux:

    ARCGIS_HUB_LIVE=1 op run --env-file .env.tpl -- conda run -n arcgis-hub pytest -m live -v
    ACCU_EXPORT_DIR=<copy of the export> conda run -n arcgis-hub pytest -m live_contract -v
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from arcgis_hub.cli import connect
from arcgis_hub.config import Settings
from arcgis_hub.feeds.accu import read_accu
from arcgis_hub.feeds.bushfire import HttpFetcher, read_bushfire
from arcgis_hub.fgdb import write_zipped_fgdb
from arcgis_hub.layers import Layer


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("ARCGIS_HUB_LIVE") != "1", reason="set ARCGIS_HUB_LIVE=1")
def test_publish_overwrite_count_private_in_a_scratch_folder(tmp_path: Path) -> None:
    client = connect(Settings.load())
    name = f"live_check_{datetime.now(UTC):%Y%m%d%H%M%S}"
    tags = ["arcgis-hub-scratch", f"layer:{name}"]
    layer = Layer(name, name, "table", pd.DataFrame({"a": [1, 2]}), "s", "l", "a", "x")
    source = client.add_fgdb(write_zipped_fgdb(layer, tmp_path), name, tags, "arcgis-hub-scratch")
    service = client.publish(source, name)
    try:
        assert client.count(service) == 2
        smaller = Layer(name, name, "table", pd.DataFrame({"a": [1]}), "s", "l", "a", "x")
        client.overwrite(service, write_zipped_fgdb(smaller, tmp_path))
        assert client.count(service) == 1
        assert all(i.access == "private" for i in client.items("arcgis-hub-scratch"))
    finally:
        gis = client._gis
        for item_id in (service, source):
            gis.content.get(item_id).delete(permanent=True)


@pytest.mark.live_contract
def test_real_accu_export_meets_the_contract() -> None:
    export = Path(os.environ.get("ACCU_EXPORT_DIR", "/mnt/data/accu-tracker/reports/export"))
    if not (export / "manifest.json").is_file():
        pytest.skip(f"no export at {export}")
    assert len(read_accu(export).layers) >= 2


@pytest.mark.live_contract
def test_real_bushfire_site_meets_the_contract(tmp_path: Path) -> None:
    settings = Settings.load()
    result = read_bushfire(
        HttpFetcher(settings.bushfire_site_url), tmp_path, datetime.now(UTC).date(),
        window_days=30,
    )
    assert [layer.name for layer in result.layers][0] == "fire_postal_areas"
```

`item.delete(permanent=True)` empties the recycle bin entry as well; if the installed `arcgis` rejects `permanent`, call `delete()` with no argument.

**Step 2: Confirm the default run skips them**

Run: `E pytest -q`
Expected: every offline test passes and the summary shows 3 deselected.

---

### Task 18: documents, decision record and story config

**Files:**
- Create: `docs/runbook.md`, `docs/decisions/0001-private-personal-use-hub-on-luminosity.md`, `.agents/shousper-stories/config.json`
- Modify: `AGENTS.md`, `README.md`, `data/SOURCES.md`

**Step 1: Write `docs/decisions/0001-private-personal-use-hub-on-luminosity.md`**

```markdown
# 0001 A private Personal Use hub, published from luminosity

Status: accepted, 2026-12-09.

## Context

Jarrod wants Esri-platform evidence that ties the geospatial projects together. WA job ads
name Esri in 37 of 52 (geospatial-framework research note 2026-10-30). The brainstorm of
2026-12-09 compared scheduled ArcGIS Online Notebooks, an all-ArcPy build on susanna and a
Python publisher on luminosity.

## Decision

- Licence: ArcGIS for Personal Use, for career evidence only (non-commercial).
- Every ArcGIS Online item is private. The code repo is public; the README shows the work.
- A Python publisher on luminosity reads each project's published export and creates or
  overwrites hosted layers. ArcGIS Pro on susanna only exports the map book, by hand.
- Version 1 feeds: accu-tracker and bushfire-exposure.

## Consequences

- The job signs in with a username and password (Personal Use has no API keys), so
  multi-factor sign-in stays off on that account.
- Business or client use needs a commercial Esri licence and a new decision.
- Map books are produced on demand, not on a schedule.
```

**Step 2: Write `docs/runbook.md`**

````markdown
# arcgis-hub runbook

Human steps, in order. Nothing here runs in the test gates.

## 1. ArcGIS Online

1. Buy ArcGIS for Personal Use (Esri Australia) when the code is ready for its first live
   test: the licence year starts at the order date.
2. Activate the org. Keep multi-factor sign-in off for this account (decision 0001).
3. In 1Password, vault `luminosity`, create item `arcgis-hub` with fields `username`,
   `password` and `DISCORD_WEBHOOK_URL` (copy the login from the `Dev` vault).
4. From lux: `ARCGIS_HUB_LIVE=1 op run --env-file .env.tpl -- conda run -n arcgis-hub pytest -m live -v`.
   This answers the design's open questions 1 and 3 (sign-in, overwrite from a file geodatabase).

## 2. luminosity

Follow the ops profile: write an ops-log entry and take backups before touching units.

```bash
uname -m                      # must be x86_64 (arcgis-geometry wheels)
git clone https://github.com/jazzdos/arcgis-hub.git ~/projects/arcgis-hub
cd ~/projects/arcgis-hub
micromamba env create -f environment.yml
micromamba run -n arcgis-hub pip install -e . --no-deps --no-build-isolation
micromamba run -n arcgis-hub pytest -q
```

Create two Uptime Kuma push monitors (`arcgis-hub-bushfire`, heartbeat 25 hours;
`arcgis-hub-accu`, heartbeat 32 days) and store each push URL, mode 600, in
`~/.config/credstore/arcgis-hub-bushfire-kuma-push-url` and
`~/.config/credstore/arcgis-hub-accu-kuma-push-url`.

```bash
system/install.sh --dry-run
system/install.sh
systemctl --user start arcgis-hub-accu.service
journalctl --user -u arcgis-hub-accu.service -n 50
ARCGIS_HUB_DATA=/mnt/data/arcgis-hub op run --env-file .env.tpl -- micromamba run -n arcgis-hub hub status
```

The bushfire feed fails its contract check until bushfire-exposure publishes
`data/postal_areas.geojson`. Update the standards repo's `inventory/luminosity.md` in the
same change.

## 3. susanna (ArcGIS Pro)

1. `ssh susanna "schtasks /query /fo list"`: continue only if no task is Running.
2. Read RAM, Windows build and free disk read-only; record them in the standards repo's
   `inventory/susanna.md`. Install ArcGIS Pro only after Jarrod approves, in an idle window.
3. Open Pro, sign in to the org with "Sign me in automatically" ticked.
4. Clone the repo to `%USERPROFILE%\Projects\arcgis-hub`.
5. Author `pro\arcgis-hub.aprx`: a map with the hosted `fire_postal_areas` layer and
   `fire_buffers_latest`; a layout named `Map book` with a map frame, a title bound to
   `poa_code_2021`, dynamic text for `exposed_days`, `max_buildings_exposed`,
   `latest_1km`, `latest_5km`, `latest_10km`, `window_start` and `window_end`, and the
   attribution text; enable a spatial map series on `fire_postal_areas`, name field
   `poa_code_2021`, sorted by `max_buildings_exposed` descending.
6. Run, while no task is Running:
   `"%PROGRAMFILES%\ArcGIS\Pro\bin\Python\scripts\propy.bat" pro\make_map_book.py --out-dir "%USERPROFILE%\data\arcgis-hub\reports"`
7. Copy the PDF to lux `~/data/arcgis-hub/reports/`. Export page 1 as PNG to
   `docs/img/map-book-sample.png` for the README.

## 4. Web content

In the ArcGIS Online browser editor, make two web maps (ACCU, bushfire), a Dashboard for
bushfire (latest exposure, top postal areas, daily trend from `fire_exposure_daily`) and an
Experience Builder app with a page per project. Tag every item `arcgis-hub`. If Personal
Use lacks Dashboards or Experience Builder, use Instant Apps on the web maps.

Then from lux: `op run --env-file .env.tpl -- conda run -n arcgis-hub hub backup-content`,
run the identity scan from STANDARDS section 5 on `content/`, and commit.

## 5. README evidence

Screenshots go in `docs/img/`; link a short screen recording from the README.
````

**Step 3: Rewrite `AGENTS.md`** (keep the existing purpose paragraph and Hard rules; replace Status and add the rest)

```markdown
## Status

Version 1 code complete on branch feature/arcgis-hub: accu and bushfire feeds, publisher,
`hub` CLI, map book script, systemd units. Not yet deployed. Next: docs/runbook.md
sections 1 to 4. The bushfire feed waits for bushfire-exposure's `data/postal_areas.geojson`.

## Verification

Run in this order, one command per line, so a failure names its step:

    conda activate arcgis-hub
    ruff check src tests pro
    ruff format --check src tests pro
    mypy src pro
    pytest -q

Live tests are opt-in: `pytest -m live` (needs credentials, see docs/runbook.md) and
`pytest -m live_contract`.

After changing `environment.yml`, recreate the environment and rewrite the lock:

    conda env export --no-builds | grep -v -E '^prefix:|^ +- (arcgis-hub|geoframe)==' | sed '${/^  - pip:$/d;}' > environment.lock.yml

## Layout

    config/hub.toml          settings (no secrets)
    src/arcgis_hub/          feeds/, fgdb, agol (only arcgis importer), publish, registry,
                             budget, runs, content, mapbook, cli
    pro/make_map_book.py     run in ArcGIS Pro's Python on susanna
    system/                  systemd units and install.sh for luminosity
    .env.tpl                 1Password references
    content/                 backed-up web content definitions
    docs/runbook.md          human steps

Data root: `~/data/arcgis-hub` (lux), `/mnt/data/arcgis-hub` (luminosity), with
`registry.json`, `runs/`, `cache/` and `interim/fgdb/`.

## Locked decisions

- 0001: private ArcGIS for Personal Use org, career use only; Python publisher on luminosity;
  Pro on susanna for the map book only; v1 feeds accu-tracker and bushfire-exposure.
```

**Step 4: Rewrite `README.md`**

```markdown
# arcgis-hub

One private ArcGIS Online organisation that brings together outputs from several Western
Australian geospatial projects:

- accu-tracker: ACCU project areas and WA environmental offsets with NDVI trend classes,
  refreshed monthly.
- bushfire-exposure: buildings exposed to active fire by postal area, refreshed daily.

A Python publisher on a home server reads each project's published export, checks it
against a contract, and creates or overwrites hosted layers so item IDs and web maps stay
fixed. A credit guard, a privacy sweep and a run record protect the org. ArcGIS Pro exports
a map book of postal areas with fire exposure.

Setup: `conda env create -f environment.yml`, then
`pip install -e . --no-deps --no-build-isolation` inside it. Commands: `hub publish accu`,
`hub publish bushfire`, `hub status`, `hub check`, `hub backup-content`.

- Design: `docs/plans/2026-12-09-arcgis-hub-design.md`
- Runbook: `docs/runbook.md`
- Decisions: `docs/decisions/`
- Source manifest: `data/SOURCES.md`

Data: accu-tracker layers are CC BY 4.0 (offsets CC BY-NC 4.0); bushfire-exposure layers
are ODbL 1.0. Every hosted item is private; the licence is non-commercial (decision 0001).
```

**Step 5: Add rows to `data/SOURCES.md`**

```markdown
| accu-tracker export (manifest format_version 1) | luminosity: /mnt/data/accu-tracker/reports/export/manifest.json | CC BY 4.0; offsets CC BY-NC 4.0 (from each manifest entry) | each run | manifest SHA-256 in the run record | EPSG:4326 | false | Read on the same host. Hosted only in the private org; offset free-text and party fields are never exported upstream. |
| bushfire-exposure public site | https://dezbazxl8aqhc.cloudfront.net/status.json and data/ | ODbL 1.0 (bushfire-exposure ADR 0004) | each run | content digest in the run record | EPSG:4326 | true | Attribution: OpenStreetMap contributors; NASA FIRMS; ABS (CC BY 4.0); DEA Hotspots. Sample map book pages may appear in the README with this attribution. |
```

**Step 6: Write `.agents/shousper-stories/config.json`**

```json
{
  "version": 1,
  "storiesDir": "stories",
  "merge": "self",
  "gates": {
    "test": {
      "kind": "command",
      "run": "conda run -n arcgis-hub pytest -q"
    },
    "lint": {
      "kind": "command",
      "run": "conda run -n arcgis-hub sh -c 'ruff check src tests pro && ruff format --check src tests pro && mypy src pro'"
    }
  },
  "defaults": {
    "feature": ["test", "lint"],
    "bug": ["test", "lint"],
    "chore": ["test", "lint"],
    "task": ["test", "lint"]
  },
  "gateLock": true,
  "budgets": {
    "maxStalls": 3,
    "maxFixRoundsPerStory": 3
  }
}
```

---

### Task 19: final verification

**Step 1: Run the gate in order**

```bash
E ruff check src tests pro
E ruff format --check src tests pro
E mypy src pro
E pytest -q
```

Expected: no lint or type errors; every offline test passes, 3 deselected.

**Step 2: Run the identity scan from STANDARDS section 5**

```bash
git add -A -n . >/dev/null
git ls-files -z --others --cached --exclude-standard -- . ':!*.lock' ':!*.lockb' ':!environment.lock.yml' | xargs -0 grep -HnoE '/Users/[A-Za-z0-9._<>-]*|/home/|([0-9]{1,3}\.){3}[0-9]{1,3}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}' | grep -vE 'users\.noreply\.github\.com$|:(/Users/(<name>)?|noreply@anthropic\.com)$'
```

Expected: no output. Dotted version strings with four parts count as matches; rewrite them.

**Step 3: Confirm nothing secret is tracked**

```bash
git status --short
git check-ignore -q data/raw && echo "data ignored"
```

Expected: `.env.tpl` is listed as new, no `.env`, no zip, gdb or parquet files; `data ignored`.

Then kit:verify, kit:finish-branch. Pushing and creating the GitHub repo wait for Jarrod's ask.
