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
