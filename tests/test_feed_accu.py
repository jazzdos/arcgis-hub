"""The accu feed reads the manifest, checks the contract and shapes three layers."""

import json
from pathlib import Path

import pytest

from arcgis_hub.errors import ContractError
from arcgis_hub.feeds.accu import read_accu
from tests.conftest import OFFSETS_ATTRIBUTION, TINY_ACCU_BOUNDS


def test_reads_three_layers_in_order(accu_export: Path) -> None:
    result = read_accu(accu_export, TINY_ACCU_BOUNDS)
    assert result.feed == "accu"
    assert result.as_of == "2026-12-02"
    assert [layer.name for layer in result.layers] == [
        "accu_project_areas",
        "accu_offsets",
        "accu_trend",
    ]
    areas, offsets, trend = result.layers
    assert areas.kind == "feature" and len(areas.frame) == 3
    assert list(areas.frame["changed"]) == ["true", "false", "false"]
    assert offsets.licence == "CC BY-NC 4.0"
    assert offsets.attribution == OFFSETS_ATTRIBUTION
    assert list(offsets.frame["is_small_site"]) == ["false", None]
    assert trend.kind == "table" and "item_ids" not in trend.frame.columns
    assert str(trend.frame["year"].dtype) == "int32"


def test_source_version_is_the_manifest_hash(accu_export: Path) -> None:
    first = read_accu(accu_export, TINY_ACCU_BOUNDS).source_version
    assert first == read_accu(accu_export, TINY_ACCU_BOUNDS).source_version
    manifest = accu_export / "manifest.json"
    manifest.write_text(manifest.read_text().replace("2026-12-02T04:40", "2026-12-03T04:40"))
    assert read_accu(accu_export, TINY_ACCU_BOUNDS).source_version != first


def test_skipped_offsets_are_left_out_with_a_note(accu_export: Path) -> None:
    manifest_path = accu_export / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    del manifest["files"]["offsets"]
    manifest["skipped"] = {"offsets": "offsets row in SOURCES.md is not true"}
    manifest_path.write_text(json.dumps(manifest))
    result = read_accu(accu_export, TINY_ACCU_BOUNDS)
    assert [layer.name for layer in result.layers] == ["accu_project_areas", "accu_trend"]
    assert result.notes == (
        "accu: offsets skipped upstream: offsets row in SOURCES.md is not true",
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda m: m.update(format_version=2), "format_version 2"),
        (lambda m: m["files"].pop("trend.parquet"), "no entry 'trend.parquet'"),
        (lambda m: m["files"]["project-areas.geojson"].update(rows=4), "manifest says 4"),
        (
            lambda m: m["files"]["project-areas.geojson"].update(target_crs="EPSG:7844"),
            "target_crs is 'EPSG:7844'",
        ),
        (lambda m: m["files"]["offsets"].pop("licence"), "offsets entry has no licence"),
    ],
)
def test_contract_drift_fails_closed(accu_export: Path, change, message: str) -> None:  # type: ignore[no-untyped-def]
    manifest_path = accu_export / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    change(manifest)
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ContractError, match=message):
        read_accu(accu_export, TINY_ACCU_BOUNDS)


def test_row_bounds_use_the_module_default(accu_export: Path) -> None:
    with pytest.raises(ContractError, match="3 rows, expected 300 to 600"):
        read_accu(accu_export)


def test_missing_manifest_fails(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="no manifest.json"):
        read_accu(tmp_path)
