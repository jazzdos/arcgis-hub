"""publish_feed creates, overwrites, verifies and records; it never publishes half a feed."""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pytest

from arcgis_hub.config import Settings
from arcgis_hub.errors import BudgetError, PrivacyError, PublishError
from arcgis_hub.layers import FeedResult, Layer
from arcgis_hub.publish import check_hosted, privacy_sweep, publish_feed
from arcgis_hub.registry import Registry
from tests.fakes import FakeClient


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        org_url="https://example.invalid",
        credit_ceiling=150,
        credits_per_10mb_month=2.4,
        size_factor=1.5,
        folders={"accu": "accu-tracker", "bushfire": "bushfire-exposure"},
        accu_export_dir=tmp_path / "export",
        bushfire_site_url="https://example.invalid",
        window_days=365,
        stale_fail_days=3,
        refresh_days=5,
    )


def feed(version: str, rows: int = 2) -> FeedResult:
    frame = pd.DataFrame({"project_id": [f"ERF{i}" for i in range(rows)], "year": [2024] * rows})
    layer = Layer(
        "accu_trend", "ACCU trend", "table", frame, "snip", "CC BY 4.0", "CER", "2026-12-02"
    )
    return FeedResult("accu", version, "2026-12-02", (layer,))


def run(result: FeedResult, client: FakeClient, tmp_path: Path, settings: Settings, **kw):  # type: ignore[no-untyped-def]
    registry = Registry.load(tmp_path / "registry.json")
    sleeps: list[float] = []
    outcome = publish_feed(
        result,
        client,
        registry,
        tmp_path / "registry.json",
        settings,
        tmp_path / "work",
        sleep=sleeps.append,
        **kw,
    )
    return outcome, sleeps


def test_first_publish_creates_tags_and_metadata(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    outcome, _ = run(feed("v1"), client, tmp_path, settings)
    assert outcome.result == "published" and outcome.layers == ["accu_trend"]
    registry = Registry.load(tmp_path / "registry.json")
    entry = registry.entries["accu_trend"]
    assert registry.feeds == {"accu": "v1"} and entry.rows == 2
    service = client.store[entry.service_item_id]
    assert service["tags"] == ("arcgis-hub", "source:accu", "layer:accu_trend")
    assert service["metadata"]["licenseInfo"] == "CC BY 4.0"
    assert service["metadata"]["accessInformation"] == "CER"
    assert client.store[entry.source_item_id]["folder"] == "accu-tracker"


class TagDroppingClient(FakeClient):
    def update_metadata(self, item_id: str, properties: Mapping[str, str]) -> None:
        super().update_metadata(item_id, {k: v for k, v in properties.items() if k != "tags"})


def test_missing_tags_fail_the_publish(tmp_path: Path, settings: Settings) -> None:
    with pytest.raises(PublishError, match="accu_trend: .*source:accu"):
        run(feed("v1"), TagDroppingClient(), tmp_path, settings)
    assert Registry.load(tmp_path / "registry.json").feeds == {}


def test_overwrite_restores_lost_tags(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    service_id = Registry.load(tmp_path / "registry.json").entries["accu_trend"].service_item_id
    client.store[service_id]["tags"] = ()
    run(feed("v2"), client, tmp_path, settings)
    assert client.store[service_id]["tags"] == ("arcgis-hub", "source:accu", "layer:accu_trend")


def test_same_version_is_unchanged(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    calls = len(client.calls)
    outcome, _ = run(feed("v1"), client, tmp_path, settings)
    assert outcome.result == "unchanged" and len(client.calls) == calls


def test_new_version_overwrites_and_keeps_the_item(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    first = Registry.load(tmp_path / "registry.json").entries["accu_trend"]
    run(feed("v2", rows=3), client, tmp_path, settings)
    second = Registry.load(tmp_path / "registry.json").entries["accu_trend"]
    assert second.service_item_id == first.service_item_id and second.rows == 3
    assert client.calls[-1] == f"overwrite {first.service_item_id}"


def test_overwrite_retries_once_after_60_seconds(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    client.overwrite_failures = 1
    outcome, sleeps = run(feed("v2"), client, tmp_path, settings)
    assert outcome.result == "published" and sleeps == [60.0]


def test_second_overwrite_failure_propagates(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    client.overwrite_failures = 2
    with pytest.raises(RuntimeError, match="simulated"):
        run(feed("v2"), client, tmp_path, settings)
    assert Registry.load(tmp_path / "registry.json").feeds == {"accu": "v1"}


def test_count_mismatch_fails(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    client.count_offset = 1
    with pytest.raises(PublishError, match="3 hosted rows, 2 in the source"):
        run(feed("v1"), client, tmp_path, settings)


def test_budget_refusal_adds_nothing(tmp_path: Path, settings: Settings) -> None:
    tight = Settings(**{**settings.__dict__, "credit_ceiling": 0.0})
    client = FakeClient()
    with pytest.raises(BudgetError):
        run(feed("v1"), client, tmp_path, tight)
    assert client.store == {}


def test_dry_run_adds_nothing(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    outcome, _ = run(feed("v1"), client, tmp_path, settings, dry_run=True)
    assert outcome.result == "dry-run" and outcome.projected_credits is not None
    assert client.store == {}


def test_privacy_sweep_resets_and_fails(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    service_id = Registry.load(tmp_path / "registry.json").entries["accu_trend"].service_item_id
    client.store[service_id]["access"] = "public"
    with pytest.raises(PrivacyError, match="was public"):
        privacy_sweep(client)
    assert client.store[service_id]["access"] == "private"
    privacy_sweep(client)


def test_check_hosted_reports_drift(tmp_path: Path, settings: Settings) -> None:
    client = FakeClient()
    run(feed("v1"), client, tmp_path, settings)
    registry = Registry.load(tmp_path / "registry.json")
    assert check_hosted(client, registry) == []
    client.count_offset = 1
    assert check_hosted(client, registry) == ["accu_trend: 3 hosted rows, registry says 2"]
