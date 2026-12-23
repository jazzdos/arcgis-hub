"""Small fixtures that match the real export formats."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import MultiPolygon, Polygon

TINY_ACCU_BOUNDS = {"project-areas.geojson": (1, 10), "offsets": (1, 10), "trend.parquet": (1, 10)}
OFFSETS_ATTRIBUTION = "WA Offsets Register (DWER-078), Government of Western Australia."


def square(x: float, y: float) -> Polygon:
    return Polygon([(x, y), (x + 0.1, y), (x + 0.1, y + 0.1), (x, y + 0.1)])


def _write(folder: Path, stem: str, ext: str, data: bytes) -> str:
    name = f"{stem}-{hashlib.sha256(data).hexdigest()[:8]}.{ext}"
    (folder / name).write_bytes(data)
    return name


def write_manifest(
    folder: Path, files: dict[str, dict[str, object]], skipped: dict[str, str]
) -> None:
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
        geometry=[
            square(115, -32),
            square(116, -32),
            MultiPolygon([square(117, -32), square(117.2, -32)]),
        ],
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
        geometry=[square(118, -33), MultiPolygon([square(119, -33), square(119.2, -33)])],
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
