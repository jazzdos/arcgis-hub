"""One JSON record per run in <data root>/runs/."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from arcgis_hub.publish import Outcome


def write_run(
    runs_dir: Path,
    feed: str,
    started: datetime,
    finished: datetime,
    outcome: Outcome | None,
    error: BaseException | None,
) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = asdict(outcome) if outcome is not None else {"feed": feed}
    record.update(
        {
            "started_at": started.isoformat(),
            "finished_at": finished.isoformat(),
            "duration_s": round((finished - started).total_seconds(), 1),
            "result": outcome.result if outcome is not None and error is None else "failed",
            "error": f"{type(error).__name__}: {error}" if error is not None else None,
        }
    )
    path = runs_dir / f"{started:%Y%m%dT%H%M%SZ}-{feed}.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def latest_runs(runs_dir: Path) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    if not runs_dir.is_dir():
        return latest
    for path in sorted(runs_dir.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        latest[str(record["feed"])] = record
    return latest
