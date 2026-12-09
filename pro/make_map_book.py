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
