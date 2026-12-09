"""Back up web map, Dashboard and Experience Builder definitions tagged arcgis-hub."""

from __future__ import annotations

import json
import re
from pathlib import Path

from arcgis_hub.agol import HUB_TAG, HubClient

CONTENT_FOLDERS = {
    "Web Map": "web-maps",
    "Dashboard": "dashboards",
    "Web Experience": "experiences",
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def backup_content(client: HubClient, out_dir: Path) -> list[Path]:
    written = []
    for item in sorted(client.items(HUB_TAG), key=lambda i: (i.type, i.title)):
        folder = CONTENT_FOLDERS.get(item.type)
        if folder is None:
            continue
        path = out_dir / folder / f"{slug(item.title)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(client.get_data(item.id), indent=2, sort_keys=True) + "\n"
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written
