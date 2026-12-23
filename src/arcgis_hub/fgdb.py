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
    # A file geodatabase layer has one geometry type, and the real exports mix Polygon and
    # MultiPolygon. Promoting every time also keeps the type the same between overwrites.
    options = {"promote_to_multi": True} if layer.kind == "feature" else {}
    pyogrio.write_dataframe(
        _narrow_ints(layer.frame), gdb, layer=layer.name, driver="OpenFileGDB", **options
    )
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(gdb.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(out_dir).as_posix())
    return zip_path


def directory_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
