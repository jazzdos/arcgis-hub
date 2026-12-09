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

    return pd.Series([convert(v) for v in values], index=values.index, dtype=object)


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


def read_accu(export_dir: Path, bounds: Mapping[str, tuple[int, int]] | None = None) -> FeedResult:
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
