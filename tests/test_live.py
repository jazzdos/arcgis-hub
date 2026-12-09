"""Live checks. Run by hand from lux:

ARCGIS_HUB_LIVE=1 op run --env-file .env.tpl -- conda run -n arcgis-hub pytest -m live -v
ACCU_EXPORT_DIR=<copy of the export> conda run -n arcgis-hub pytest -m live_contract -v
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from arcgis_hub.cli import connect
from arcgis_hub.config import Settings
from arcgis_hub.feeds.accu import read_accu
from arcgis_hub.feeds.bushfire import HttpFetcher, read_bushfire
from arcgis_hub.fgdb import write_zipped_fgdb
from arcgis_hub.layers import Layer


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("ARCGIS_HUB_LIVE") != "1", reason="set ARCGIS_HUB_LIVE=1")
def test_publish_overwrite_count_private_in_a_scratch_folder(tmp_path: Path) -> None:
    client = connect(Settings.load())
    name = f"live_check_{datetime.now(UTC):%Y%m%d%H%M%S}"
    tags = ["arcgis-hub-scratch", f"layer:{name}"]
    layer = Layer(name, name, "table", pd.DataFrame({"a": [1, 2]}), "s", "l", "a", "x")
    source = client.add_fgdb(write_zipped_fgdb(layer, tmp_path), name, tags, "arcgis-hub-scratch")
    service = client.publish(source, name)
    try:
        assert client.count(service) == 2
        smaller = Layer(name, name, "table", pd.DataFrame({"a": [1]}), "s", "l", "a", "x")
        client.overwrite(service, write_zipped_fgdb(smaller, tmp_path))
        assert client.count(service) == 1
        assert all(i.access == "private" for i in client.items("arcgis-hub-scratch"))
    finally:
        gis = client._gis
        for item_id in (service, source):
            gis.content.get(item_id).delete(permanent=True)


@pytest.mark.live_contract
def test_real_accu_export_meets_the_contract() -> None:
    export = Path(os.environ.get("ACCU_EXPORT_DIR", "/mnt/data/accu-tracker/reports/export"))
    if not (export / "manifest.json").is_file():
        pytest.skip(f"no export at {export}")
    assert len(read_accu(export).layers) >= 2


@pytest.mark.live_contract
def test_real_bushfire_site_meets_the_contract(tmp_path: Path) -> None:
    settings = Settings.load()
    result = read_bushfire(
        HttpFetcher(settings.bushfire_site_url),
        tmp_path,
        datetime.now(UTC).date(),
        window_days=30,
    )
    assert [layer.name for layer in result.layers][0] == "fire_postal_areas"
