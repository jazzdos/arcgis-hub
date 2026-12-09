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
