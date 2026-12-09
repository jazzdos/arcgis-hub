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
