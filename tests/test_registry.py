"""The registry maps layer names to item IDs and can be rebuilt from tags."""

from pathlib import Path

import pandas as pd

from arcgis_hub.fgdb import write_zipped_fgdb
from arcgis_hub.layers import Layer
from arcgis_hub.registry import Entry, Registry
from tests.fakes import FakeClient


def test_missing_file_loads_empty(tmp_path: Path) -> None:
    registry = Registry.load(tmp_path / "registry.json")
    assert registry.entries == {} and registry.feeds == {}


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "state" / "registry.json"
    registry = Registry(entries={"t": Entry("svc", "src", 2)}, feeds={"accu": "abc"})
    registry.save(path)
    assert Registry.load(path) == registry
    assert not path.with_suffix(".tmp").exists()


def test_rebuild_from_tags(tmp_path: Path) -> None:
    client = FakeClient()
    layer = Layer("t", "T", "table", pd.DataFrame({"a": [1, 2]}), "s", "l", "a", "x")
    source = client.add_fgdb(
        write_zipped_fgdb(layer, tmp_path), "T", ["arcgis-hub", "layer:t"], "f"
    )
    service = client.publish(source, "arcgis_hub_t")
    client.update_metadata(service, {"tags": "arcgis-hub,layer:t"})
    rebuilt = Registry.rebuild(client)
    assert rebuilt.entries == {"t": Entry(service, source, 2)}
    assert rebuilt.feeds == {}
