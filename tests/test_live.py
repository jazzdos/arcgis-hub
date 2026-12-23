"""Live checks. Run by hand from lux:

ARCGIS_HUB_LIVE=1 op run --env-file .env.tpl -- conda run -n arcgis-hub pytest -m live -v
ACCU_EXPORT_DIR=<copy of the export> conda run -n arcgis-hub pytest -m live_contract -v
"""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pyogrio
import pytest

from arcgis_hub.agol import HubClient, ItemInfo
from arcgis_hub.cli import connect
from arcgis_hub.config import Settings
from arcgis_hub.feeds.accu import read_accu
from arcgis_hub.feeds.bushfire import HttpFetcher, read_bushfire
from arcgis_hub.fgdb import write_zipped_fgdb
from arcgis_hub.layers import Layer


def _assert_layers_write(layers: tuple[Layer, ...], out_dir: Path) -> None:
    for layer in layers:
        write_zipped_fgdb(layer, out_dir)
        info = pyogrio.read_info(out_dir / f"{layer.name}.gdb", layer=layer.name)
        assert info["features"] == len(layer.frame)


def _wait_for_search(client: HubClient, tag: str, item_id: str) -> list[ItemInfo]:
    """Return the search results for tag once they include item_id."""
    deadline = time.monotonic() + 120
    while True:
        found = client.items(tag)
        if any(item.id == item_id for item in found):
            return found
        if time.monotonic() >= deadline:
            pytest.fail(f"item {item_id} did not appear in the {tag} search within 120 seconds")
        time.sleep(5)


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
        client.update_metadata(service, {"tags": ",".join(tags)})
        assert set(tags) <= set(client.item(service).tags)
        assert client.count(service) == 2
        smaller = Layer(name, name, "table", pd.DataFrame({"a": [1]}), "s", "l", "a", "x")
        client.overwrite(service, write_zipped_fgdb(smaller, tmp_path))
        assert client.count(service) == 1
        assert set(tags) <= set(client.item(service).tags)
        found = _wait_for_search(client, "arcgis-hub-scratch", service)
        assert all(i.access == "private" for i in found)
    finally:
        gis = client._gis
        for item_id in (service, source):
            gis.content.get(item_id).delete(permanent=True)


@pytest.mark.live_contract
def test_real_accu_export_meets_the_contract(tmp_path: Path) -> None:
    export = Path(os.environ.get("ACCU_EXPORT_DIR", "/mnt/data/accu-tracker/reports/export"))
    if not (export / "manifest.json").is_file():
        pytest.skip(f"no export at {export}")
    result = read_accu(export)
    assert len(result.layers) >= 2
    _assert_layers_write(result.layers, tmp_path / "fgdb")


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
    _assert_layers_write(result.layers, tmp_path / "fgdb")
