"""History files are cached; missing dates and the last few are requested again."""

from datetime import date
from pathlib import Path

from arcgis_hub.feeds.bushfire import sync_history, window_dates
from tests.bushfire_fixtures import HEADER, FakeFetcher, site_files

LATEST = date(2026, 12, 8)
OLD_PATH = "data/history/2026-12-01.csv"
OLD_CSV = (HEADER + "2026-12-01,6000,1000,2,1,1.5,1.2,default,v1\n").encode()


def test_window_dates_end_on_the_latest_date() -> None:
    days = window_dates(LATEST, 3)
    assert days == [date(2026, 12, 6), date(2026, 12, 7), LATEST]


def test_first_sync_requests_every_date_and_keeps_the_present_ones(tmp_path: Path) -> None:
    fetcher = FakeFetcher(site_files())
    history = sync_history(fetcher, tmp_path, LATEST, window_days=10, refresh_days=5)
    assert len(fetcher.requests) == 10
    assert sorted(history) == [date(2026, 12, 6), LATEST]
    assert (tmp_path / "history" / "2026-12-06.csv").is_file()


def test_second_sync_skips_only_cached_dates_older_than_the_refresh_window(
    tmp_path: Path,
) -> None:
    files = site_files() | {OLD_PATH: OLD_CSV}
    sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    fetcher = FakeFetcher(files)
    history = sync_history(fetcher, tmp_path, LATEST, window_days=10, refresh_days=5)
    missing = [f"data/history/{day}.csv" for day in ("2026-11-29", "2026-11-30")]
    missing += [f"data/history/2026-12-0{d}.csv" for d in (2, 3)]
    refresh = [f"data/history/2026-12-0{d}.csv" for d in range(4, 9)]
    assert fetcher.requests == missing + refresh
    assert history[date(2026, 12, 1)] == OLD_CSV
    assert sorted(history) == [date(2026, 12, 1), date(2026, 12, 6), LATEST]


def test_a_backfilled_date_is_picked_up(tmp_path: Path) -> None:
    files = site_files()
    sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    files[OLD_PATH] = OLD_CSV
    history = sync_history(FakeFetcher(files), tmp_path, LATEST, window_days=10, refresh_days=5)
    assert history[date(2026, 12, 1)] == OLD_CSV
    assert (tmp_path / "history" / "2026-12-01.csv").read_bytes() == OLD_CSV
    assert not (tmp_path / "absent.json").exists()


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
