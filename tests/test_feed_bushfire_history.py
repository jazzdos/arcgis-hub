"""History files are cached; only new dates and the last few are fetched again."""

from datetime import date
from pathlib import Path

from arcgis_hub.feeds.bushfire import sync_history, window_dates
from tests.bushfire_fixtures import FakeFetcher, site_files

LATEST = date(2026, 12, 8)


def test_window_dates_end_on_the_latest_date() -> None:
    days = window_dates(LATEST, 3)
    assert days == [date(2026, 12, 6), date(2026, 12, 7), LATEST]


def test_first_sync_requests_every_date_and_keeps_the_present_ones(tmp_path: Path) -> None:
    fetcher = FakeFetcher(site_files())
    history = sync_history(fetcher, tmp_path, LATEST, window_days=10, refresh_days=5)
    assert len(fetcher.requests) == 10
    assert sorted(history) == [date(2026, 12, 6), LATEST]
    assert (tmp_path / "history" / "2026-12-06.csv").is_file()


def test_second_sync_refetches_only_the_refresh_window(tmp_path: Path) -> None:
    files = site_files()
    sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    fetcher = FakeFetcher(files)
    history = sync_history(fetcher, tmp_path, LATEST, window_days=10, refresh_days=5)
    assert fetcher.requests == [f"data/history/2026-12-0{d}.csv" for d in range(4, 9)]
    assert sorted(history) == [date(2026, 12, 6), LATEST]


def test_a_date_that_disappears_is_dropped_from_the_cache(tmp_path: Path) -> None:
    files = site_files()
    sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    del files["data/history/2026-12-06.csv"]
    history = sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    assert sorted(history) == [LATEST]
    assert not (tmp_path / "history" / "2026-12-06.csv").exists()


def test_dates_that_leave_the_window_are_deleted(tmp_path: Path) -> None:
    files = site_files()
    sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    history = sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=2, refresh_days=2)
    assert sorted(history) == [LATEST]
    assert not (tmp_path / "history" / "2026-12-06.csv").exists()
