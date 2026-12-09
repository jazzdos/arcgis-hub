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
