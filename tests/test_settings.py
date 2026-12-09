"""Settings come from config/hub.toml; Paths adds the hub's own files."""

from pathlib import Path

from arcgis_hub.config import Paths, Settings


def test_settings_load_reads_the_repo_config() -> None:
    settings = Settings.load()
    assert settings.org_url == "https://www.arcgis.com"
    assert settings.credit_ceiling == 150
    assert settings.credits_per_10mb_month == 2.4
    assert settings.folders == {"accu": "accu-tracker", "bushfire": "bushfire-exposure"}
    assert settings.accu_export_dir == Path("/mnt/data/accu-tracker/reports/export")
    assert settings.bushfire_site_url.startswith("https://")
    assert not settings.bushfire_site_url.endswith("/")
    assert (settings.window_days, settings.stale_fail_days, settings.refresh_days) == (365, 3, 5)


def test_hub_paths_sit_under_the_data_root(tmp_path: Path) -> None:
    paths = Paths(root=tmp_path)
    assert paths.registry_file == tmp_path / "registry.json"
    assert paths.lock_file == tmp_path / "hub.lock"
    assert paths.runs == tmp_path / "runs"
    assert paths.cache == tmp_path / "cache"
    assert paths.work == tmp_path / "interim" / "fgdb"
    paths.ensure_layout()
    assert paths.runs.is_dir() and paths.cache.is_dir()
