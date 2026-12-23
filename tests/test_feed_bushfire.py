"""read_bushfire checks freshness and the contract, then returns three layers."""

from datetime import date
from pathlib import Path

import pyogrio
import pytest

from arcgis_hub.errors import ContractError, StaleUpstreamError
from arcgis_hub.feeds.bushfire import read_bushfire
from arcgis_hub.fgdb import write_zipped_fgdb
from tests.bushfire_fixtures import HEADER, FakeFetcher, site_files

TODAY = date(2026, 12, 9)
TINY = (1, 10)


def _read(files: dict[str, bytes], tmp_path: Path, today: date = TODAY):  # type: ignore[no-untyped-def]
    return read_bushfire(FakeFetcher(files), tmp_path, today, window_days=10, postal_bounds=TINY)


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


def _window(files: dict[str, bytes], tmp_path: Path) -> tuple[set[str], set[str]]:
    frame = _read(files, tmp_path).layers[0].frame
    return set(frame["window_start"]), set(frame["window_end"])


def test_window_start_is_the_first_date_with_rows(tmp_path: Path) -> None:
    assert _window(site_files(), tmp_path) == ({"2026-12-06"}, {"2026-12-08"})


def test_history_before_the_window_does_not_move_window_start(tmp_path: Path) -> None:
    files = site_files()
    files["data/history/2026-11-20.csv"] = (
        HEADER + "2026-11-20,6000,1000,2,1,1.5,1.2,default,v1\n"
    ).encode()
    assert _window(files, tmp_path) == ({"2026-12-06"}, {"2026-12-08"})


def test_every_layer_writes_to_a_geodatabase(tmp_path: Path) -> None:
    for layer in _read(site_files(), tmp_path).layers:
        write_zipped_fgdb(layer, tmp_path / "fgdb")
        gdb = tmp_path / "fgdb" / f"{layer.name}.gdb"
        assert pyogrio.read_info(gdb, layer=layer.name)["features"] == len(layer.frame)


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
