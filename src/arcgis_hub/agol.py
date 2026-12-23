"""The only module that talks to ArcGIS Online. arcgis is imported inside methods, so the
offline suite never loads it. Covered by the live tests (tests/test_live.py)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from arcgis_hub.errors import CredentialError, PublishError

HUB_TAG = "arcgis-hub"


@dataclass(frozen=True)
class ItemInfo:
    id: str
    type: str
    title: str
    tags: tuple[str, ...]
    size: int
    access: str


def _item_info(item: Any) -> ItemInfo:
    return ItemInfo(
        id=str(item.id),
        type=str(item.type),
        title=str(item.title),
        tags=tuple(item.tags),
        size=int(item.size or 0),
        access=str(item.access),
    )


class HubClient(Protocol):
    def items(self, tag: str) -> list[ItemInfo]: ...
    def item(self, item_id: str) -> ItemInfo: ...
    def add_fgdb(self, zip_path: Path, title: str, tags: Sequence[str], folder: str) -> str: ...
    def publish(self, source_item_id: str, service_name: str) -> str: ...
    def overwrite(self, service_item_id: str, zip_path: Path) -> None: ...
    def update_metadata(self, item_id: str, properties: Mapping[str, str]) -> None: ...
    def make_private(self, item_id: str) -> None: ...
    def count(self, service_item_id: str) -> int: ...
    def get_data(self, item_id: str) -> Any: ...


class ArcGISClient:
    """ArcGIS for Personal Use offers no API keys, so the client signs in with the built-in
    username and password (design section 4)."""

    def __init__(self, gis: Any) -> None:
        self._gis = gis

    @classmethod
    def sign_in(cls, url: str, username: str, password: str) -> ArcGISClient:
        from arcgis.gis import GIS

        try:
            gis = GIS(url, username, password)
        except Exception as exc:
            raise CredentialError(f"ArcGIS Online sign-in failed: {exc}") from exc
        return cls(gis)

    def _item(self, item_id: str) -> Any:
        item = self._gis.content.get(item_id)
        if item is None:
            raise PublishError(f"item {item_id} not found")
        return item

    def items(self, tag: str) -> list[ItemInfo]:
        owner = self._gis.users.me.username
        found = self._gis.content.search(query=f'tags:"{tag}" AND owner:{owner}', max_items=1000)
        return [_item_info(item) for item in found if tag in item.tags]

    def item(self, item_id: str) -> ItemInfo:
        return _item_info(self._item(item_id))

    def add_fgdb(self, zip_path: Path, title: str, tags: Sequence[str], folder: str) -> str:
        from arcgis.gis import ItemProperties, ItemTypeEnum

        target = self._gis.content.folders.create(folder, exist_ok=True)
        properties = ItemProperties(
            title=title, item_type=ItemTypeEnum.FILE_GEODATABASE, tags=list(tags)
        )
        item = target.add(item_properties=properties, file=str(zip_path)).result()
        return str(item.id)

    def publish(self, source_item_id: str, service_name: str) -> str:
        service = self._item(source_item_id).publish(
            publish_parameters={"name": service_name}, file_type="fileGeodatabase"
        )
        return str(service.id)

    def overwrite(self, service_item_id: str, zip_path: Path) -> None:
        from arcgis.features import FeatureLayerCollection

        collection = FeatureLayerCollection.fromitem(self._item(service_item_id))
        result = collection.manager.overwrite(str(zip_path))
        if not (isinstance(result, dict) and result.get("success")):
            raise PublishError(f"overwrite of {service_item_id} failed: {result}")

    def update_metadata(self, item_id: str, properties: Mapping[str, str]) -> None:
        if not self._item(item_id).update(item_properties=dict(properties)):
            raise PublishError(f"metadata update of {item_id} failed")

    def make_private(self, item_id: str) -> None:
        from arcgis.gis import SharingLevel

        self._item(item_id).sharing.sharing_level = SharingLevel.PRIVATE

    def count(self, service_item_id: str) -> int:
        item = self._item(service_item_id)
        layers = list(item.layers or []) + list(item.tables or [])
        if len(layers) != 1:
            raise PublishError(f"{service_item_id} has {len(layers)} layers and tables, expected 1")
        return int(layers[0].query(where="1=1", return_count_only=True))

    def get_data(self, item_id: str) -> Any:
        return self._item(item_id).get_data()
