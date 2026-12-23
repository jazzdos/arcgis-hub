"""An in-memory ArcGIS Online that follows the HubClient protocol."""

from __future__ import annotations

import tempfile
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pyogrio

from arcgis_hub.agol import ItemInfo


def zip_rows(zip_path: Path) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(tmp)
        gdb = next(Path(tmp).glob("*.gdb"))
        layer = str(pyogrio.list_layers(gdb)[0][0])
        return int(pyogrio.read_info(gdb, layer=layer)["features"])


class FakeClient:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}
        self.overwrite_failures = 0
        self.count_offset = 0
        self.calls: list[str] = []
        self._next = 0

    def _new_id(self) -> str:
        self._next += 1
        return f"item{self._next:03d}"

    def items(self, tag: str) -> list[ItemInfo]:
        return [self.item(i) for i, s in self.store.items() if tag in s["tags"]]

    def item(self, item_id: str) -> ItemInfo:
        s = self.store[item_id]
        tags = tuple(s["tags"])
        return ItemInfo(item_id, s["type"], s["title"], tags, int(s["size"]), s["access"])

    def add_fgdb(self, zip_path: Path, title: str, tags: Sequence[str], folder: str) -> str:
        self.calls.append(f"add {title}")
        item_id = self._new_id()
        self.store[item_id] = {
            "type": "File Geodatabase",
            "title": title,
            "tags": tuple(tags),
            "size": zip_path.stat().st_size,
            "access": "private",
            "folder": folder,
            "zip": zip_path,
        }
        return item_id

    def publish(self, source_item_id: str, service_name: str) -> str:
        self.calls.append(f"publish {service_name}")
        source = self.store[source_item_id]
        item_id = self._new_id()
        self.store[item_id] = {
            "type": "Feature Service",
            "title": source["title"],
            "tags": (),  # the hub must set them: AGOL is not relied on to copy them
            "size": source["size"] * 2,
            "access": "private",
            "rows": zip_rows(source["zip"]),
            "name": service_name,
        }
        return item_id

    def overwrite(self, service_item_id: str, zip_path: Path) -> None:
        self.calls.append(f"overwrite {service_item_id}")
        if self.overwrite_failures:
            self.overwrite_failures -= 1
            raise RuntimeError("simulated overwrite failure")
        service = self.store[service_item_id]
        service["rows"] = zip_rows(zip_path)
        service["size"] = zip_path.stat().st_size * 2

    def update_metadata(self, item_id: str, properties: Mapping[str, str]) -> None:
        self.store[item_id]["metadata"] = dict(properties)
        if "tags" in properties:
            self.store[item_id]["tags"] = tuple(properties["tags"].split(","))

    def make_private(self, item_id: str) -> None:
        self.store[item_id]["access"] = "private"

    def count(self, service_item_id: str) -> int:
        return int(self.store[service_item_id]["rows"]) + self.count_offset

    def get_data(self, item_id: str) -> Any:
        return self.store[item_id].get("data", {})
