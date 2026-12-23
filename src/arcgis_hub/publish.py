"""Turn a validated FeedResult into hosted layers."""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from arcgis_hub.agol import HUB_TAG, HubClient
from arcgis_hub.budget import check_budget
from arcgis_hub.config import Settings
from arcgis_hub.errors import PrivacyError, PublishError
from arcgis_hub.fgdb import directory_bytes, write_zipped_fgdb
from arcgis_hub.layers import FeedResult, Layer
from arcgis_hub.registry import Entry, Registry

RETRY_DELAY_S = 60.0


@dataclass
class Outcome:
    feed: str
    result: str
    source_version: str
    as_of: str
    layers: list[str] = field(default_factory=list)
    projected_credits: float | None = None
    sizes_before: dict[str, int] = field(default_factory=dict)
    sizes_after: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def hub_tags(feed: str, layer: str) -> list[str]:
    return [HUB_TAG, f"source:{feed}", f"layer:{layer}"]


def item_properties(layer: Layer, result: FeedResult) -> dict[str, str]:
    return {
        "snippet": layer.snippet,
        "description": (
            f"{layer.snippet}\n\nAs of {layer.as_of}. Source version "
            f"{result.source_version[:12]}. Published by arcgis-hub."
        ),
        "licenseInfo": layer.licence,
        "accessInformation": layer.attribution,
        "tags": ",".join(hub_tags(result.feed, layer.name)),
    }


def service_sizes(client: HubClient) -> dict[str, int]:
    return {i.id: i.size for i in client.items(HUB_TAG) if i.type == "Feature Service"}


def with_retry(action: Callable[[], None], sleep: Callable[[float], None]) -> None:
    try:
        action()
    except Exception:
        sleep(RETRY_DELAY_S)
        action()


def publish_feed(
    result: FeedResult,
    client: HubClient,
    registry: Registry,
    registry_path: Path,
    settings: Settings,
    work_dir: Path,
    *,
    dry_run: bool = False,
    sleep: Callable[[float], None] = time.sleep,
) -> Outcome:
    base = Outcome(
        feed=result.feed,
        result="",
        source_version=result.source_version,
        as_of=result.as_of,
        notes=list(result.notes),
    )
    if registry.feeds.get(result.feed) == result.source_version:
        return replace(base, result="unchanged")

    zips = {layer.name: write_zipped_fgdb(layer, work_dir) for layer in result.layers}
    new_bytes = [directory_bytes(work_dir / f"{name}.gdb") for name in zips]
    before = service_sizes(client)
    replacing = {registry.entries[n].service_item_id for n in zips if n in registry.entries}
    projected = check_budget(
        before,
        replacing,
        new_bytes,
        factor=settings.size_factor,
        rate=settings.credits_per_10mb_month,
        ceiling=settings.credit_ceiling,
    )
    if dry_run:
        return replace(
            base,
            result="dry-run",
            layers=list(zips),
            projected_credits=projected,
            sizes_before=before,
            sizes_after=before,
        )

    folder = settings.folders[result.feed]
    for layer in result.layers:
        zip_path = zips[layer.name]
        existing = registry.entries.get(layer.name)
        if existing is None:
            source_id = client.add_fgdb(
                zip_path, layer.title, hub_tags(result.feed, layer.name), folder
            )
            service_id = client.publish(source_id, f"arcgis_hub_{layer.name}")
            entry = Entry(service_id, source_id, len(layer.frame))
        else:
            with_retry(
                functools.partial(client.overwrite, existing.service_item_id, zip_path), sleep
            )
            entry = Entry(existing.service_item_id, existing.source_item_id, len(layer.frame))
        registry.entries[layer.name] = entry
        registry.save(registry_path)
        client.update_metadata(entry.service_item_id, item_properties(layer, result))
        # Read by ID, not through items(): the search index can lag behind a new item.
        tags = client.item(entry.service_item_id).tags
        missing = [tag for tag in hub_tags(result.feed, layer.name) if tag not in tags]
        if missing:
            raise PublishError(
                f"{layer.name}: hosted layer lacks tags {', '.join(missing)}; "
                "the privacy and credit checks find layers by tag"
            )
        hosted = client.count(entry.service_item_id)
        if hosted != len(layer.frame):
            raise PublishError(
                f"{layer.name}: {hosted} hosted rows, {len(layer.frame)} in the source"
            )

    registry.feeds[result.feed] = result.source_version
    registry.save(registry_path)
    return replace(
        base,
        result="published",
        layers=list(zips),
        projected_credits=projected,
        sizes_before=before,
        sizes_after=service_sizes(client),
    )


def privacy_sweep(client: HubClient) -> None:
    offenders = [item for item in client.items(HUB_TAG) if item.access != "private"]
    for item in offenders:
        client.make_private(item.id)
    if offenders:
        names = ", ".join(f"{i.title} ({i.id}, was {i.access})" for i in offenders)
        raise PrivacyError(f"reset to private: {names}")


def check_hosted(client: HubClient, registry: Registry) -> list[str]:
    problems = []
    for name, entry in sorted(registry.entries.items()):
        hosted = client.count(entry.service_item_id)
        if hosted != entry.rows:
            problems.append(f"{name}: {hosted} hosted rows, registry says {entry.rows}")
    return problems
