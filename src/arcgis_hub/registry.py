"""Layer name to item IDs, and the source version last published per feed."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from arcgis_hub.agol import HUB_TAG, HubClient


@dataclass
class Entry:
    service_item_id: str
    source_item_id: str
    rows: int


@dataclass
class Registry:
    entries: dict[str, Entry] = field(default_factory=dict)
    feeds: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Registry:
        if not path.is_file():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            entries={name: Entry(**value) for name, value in raw.get("entries", {}).items()},
            feeds={str(k): str(v) for k, v in raw.get("feeds", {}).items()},
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "entries": {name: asdict(entry) for name, entry in sorted(self.entries.items())},
            "feeds": dict(sorted(self.feeds.items())),
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    @classmethod
    def rebuild(cls, client: HubClient) -> Registry:
        """Recover entries from item tags. Feeds stay empty, so the next run publishes."""
        services: dict[str, str] = {}
        sources: dict[str, str] = {}
        for item in client.items(HUB_TAG):
            layer = next((t[len("layer:") :] for t in item.tags if t.startswith("layer:")), None)
            if layer is None:
                continue
            if item.type == "Feature Service":
                services[layer] = item.id
            elif item.type == "File Geodatabase":
                sources[layer] = item.id
        entries = {
            name: Entry(service_id, sources.get(name, ""), client.count(service_id))
            for name, service_id in services.items()
        }
        return cls(entries=entries)
