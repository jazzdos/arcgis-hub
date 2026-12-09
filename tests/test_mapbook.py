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
        da=SimpleNamespace(
            SearchCursor=lambda layer, fields: FakeCursor(rows or [("2026-12-08",)])
        ),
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
    assert (
        script.main(["--out-dir", str(tmp_path)], arcpy=fake_arcpy(FakeSeries(), "NotInitialized"))
        == 3
    )


def test_disabled_map_series_stops(tmp_path: Path) -> None:
    script = load_script()
    with pytest.raises(SystemExit, match="no enabled map series"):
        script.main(["--out-dir", str(tmp_path)], arcpy=fake_arcpy(FakeSeries(enabled=False)))
