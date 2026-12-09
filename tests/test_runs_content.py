"""Each run leaves a JSON record; web content definitions back up to content/."""

import json
from datetime import UTC, datetime
from pathlib import Path

from arcgis_hub.content import backup_content
from arcgis_hub.errors import ContractError
from arcgis_hub.publish import Outcome
from arcgis_hub.runs import latest_runs, write_run
from tests.fakes import FakeClient

START = datetime(2026, 12, 9, 4, 30, tzinfo=UTC)
END = datetime(2026, 12, 9, 4, 31, 30, tzinfo=UTC)


def test_published_run_record(tmp_path: Path) -> None:
    outcome = Outcome("accu", "published", "abc", "2026-12-02", layers=["accu_trend"])
    path = write_run(tmp_path, "accu", START, END, outcome, None)
    assert path.name == "20261209T043000Z-accu.json"
    record = json.loads(path.read_text())
    assert record["result"] == "published" and record["duration_s"] == 90.0
    assert record["error"] is None and record["layers"] == ["accu_trend"]


def test_failed_run_record_names_the_error(tmp_path: Path) -> None:
    path = write_run(tmp_path, "bushfire", START, END, None, ContractError("bad columns"))
    record = json.loads(path.read_text())
    assert record["result"] == "failed"
    assert record["error"] == "ContractError: bad columns"


def test_latest_runs_takes_the_newest_per_feed(tmp_path: Path) -> None:
    write_run(tmp_path, "accu", START, END, None, ContractError("old"))
    later = datetime(2026, 12, 10, 4, 30, tzinfo=UTC)
    write_run(tmp_path, "accu", later, later, Outcome("accu", "unchanged", "abc", "x"), None)
    assert latest_runs(tmp_path)["accu"]["result"] == "unchanged"
    assert latest_runs(tmp_path / "absent") == {}


def test_backup_content_writes_sorted_json(tmp_path: Path) -> None:
    client = FakeClient()
    client.store["m1"] = {
        "type": "Web Map",
        "title": "Fire exposure: WA",
        "tags": ("arcgis-hub",),
        "size": 1,
        "access": "private",
        "data": {"b": 1, "a": 2},
    }
    client.store["x1"] = {
        "type": "PDF",
        "title": "ignored",
        "tags": ("arcgis-hub",),
        "size": 1,
        "access": "private",
    }
    written = backup_content(client, tmp_path)
    assert written == [tmp_path / "web-maps" / "fire-exposure-wa.json"]
    assert written[0].read_text() == '{\n  "a": 2,\n  "b": 1\n}\n'
