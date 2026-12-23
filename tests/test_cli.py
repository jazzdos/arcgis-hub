"""The hub command: exit codes, lock, run records."""

import fcntl
import json
from datetime import date
from pathlib import Path

import pytest

from arcgis_hub import cli
from arcgis_hub.config import Paths, Settings
from arcgis_hub.feeds import accu
from tests.conftest import TINY_ACCU_BOUNDS
from tests.fakes import FakeClient


@pytest.fixture
def setup(tmp_path: Path, accu_export: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(accu, "BOUNDS", TINY_ACCU_BOUNDS)
    settings = Settings(
        org_url="https://example.invalid",
        credit_ceiling=150,
        credits_per_10mb_month=2.4,
        size_factor=1.5,
        folders={"accu": "accu-tracker", "bushfire": "bushfire-exposure"},
        accu_export_dir=accu_export,
        bushfire_site_url="https://example.invalid",
        window_days=365,
        stale_fail_days=3,
        refresh_days=5,
    )
    client = FakeClient()
    kwargs = {
        "settings": settings,
        "paths": Paths(root=tmp_path / "data"),
        "client_factory": lambda s: client,
        "today": date(2026, 12, 9),
    }
    return kwargs, client


def _records(kwargs) -> list[dict[str, object]]:  # type: ignore[no-untyped-def]
    runs = kwargs["paths"].runs
    return [json.loads(p.read_text()) for p in sorted(runs.glob("*.json"))]


def test_publish_then_unchanged(setup, capsys: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    kwargs, client = setup
    assert cli.main(["publish", "accu"], **kwargs) == 0
    assert cli.main(["publish", "accu"], **kwargs) == 0
    assert [r["result"] for r in _records(kwargs)][-1] == "unchanged"
    assert len([s for s in client.store.values() if s["type"] == "Feature Service"]) == 3
    assert "accu: unchanged" in capsys.readouterr().out


def test_contract_error_exits_1_and_records_it(setup) -> None:  # type: ignore[no-untyped-def]
    kwargs, _ = setup
    (kwargs["settings"].accu_export_dir / "manifest.json").unlink()
    assert cli.main(["publish", "accu"], **kwargs) == 1
    record = _records(kwargs)[-1]
    assert record["result"] == "failed" and "ContractError" in str(record["error"])


def test_unexpected_error_exits_1_and_records_it(setup) -> None:  # type: ignore[no-untyped-def]
    kwargs, _ = setup

    def broken(settings):  # type: ignore[no-untyped-def]
        raise RuntimeError("service unavailable")

    kwargs["client_factory"] = broken
    assert cli.main(["publish", "accu"], **kwargs) == 1
    assert _records(kwargs)[-1]["error"] == "RuntimeError: service unavailable"


def test_missing_credentials_exit_3(setup, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    kwargs, _ = setup
    monkeypatch.delenv(cli.USER_ENV, raising=False)
    monkeypatch.delenv(cli.PASSWORD_ENV, raising=False)
    kwargs["client_factory"] = cli.connect
    assert cli.main(["publish", "accu"], **kwargs) == 3


def test_lock_held_for_the_whole_wait_exits_1_and_records_it(  # type: ignore[no-untyped-def]
    setup, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    kwargs, client = setup
    monkeypatch.setattr(cli, "LOCK_WAIT_S", 0.0)
    monkeypatch.setattr(cli, "LOCK_POLL_S", 0.0)
    lock = kwargs["paths"].lock_file
    lock.parent.mkdir(parents=True)
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        assert cli.main(["publish", "accu"], **kwargs) == 1
    [record] = _records(kwargs)
    assert record["result"] == "failed" and "LockTimeoutError" in str(record["error"])
    assert "LockTimeoutError: another publish held the lock" in capsys.readouterr().err
    assert client.store == {}


def test_lock_released_during_the_wait_publishes(  # type: ignore[no-untyped-def]
    setup, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    kwargs, client = setup
    lock = kwargs["paths"].lock_file
    lock.parent.mkdir(parents=True)
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        sleeps: list[float] = []

        def release(seconds: float) -> None:
            sleeps.append(seconds)
            fcntl.flock(handle, fcntl.LOCK_UN)

        monkeypatch.setattr(cli.time, "sleep", release)
        assert cli.main(["publish", "accu"], **kwargs) == 0
    assert sleeps == [cli.LOCK_POLL_S]
    [record] = _records(kwargs)
    assert record["result"] == "published"
    assert len([s for s in client.store.values() if s["type"] == "Feature Service"]) == 3
    assert capsys.readouterr().out.count("waiting for it to finish") == 1


def test_check_and_status(setup, capsys: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    kwargs, client = setup
    cli.main(["publish", "accu"], **kwargs)
    assert cli.main(["check"], **kwargs) == 0
    assert cli.main(["status"], **kwargs) == 0
    out = capsys.readouterr().out
    assert "check passed" in out and "projected credits a year" in out
    client.count_offset = 1
    assert cli.main(["check"], **kwargs) == 1


def test_backup_content_writes_to_the_given_folder(setup, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    kwargs, client = setup
    client.store["m1"] = {
        "type": "Web Map",
        "title": "ACCU",
        "tags": ("arcgis-hub",),
        "size": 1,
        "access": "private",
        "data": {},
    }
    assert cli.main(["backup-content", "--out", str(tmp_path / "content")], **kwargs) == 0
    assert (tmp_path / "content" / "web-maps" / "accu.json").is_file()
