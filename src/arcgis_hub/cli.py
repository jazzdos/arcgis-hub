"""The hub command. Exit codes: 0 ok or nothing to do, 1 a HubError, 3 credentials."""

from __future__ import annotations

import argparse
import fcntl
import os
import sys
import time
import traceback
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from arcgis_hub.agol import HUB_TAG, ArcGISClient, HubClient
from arcgis_hub.budget import annual_credits
from arcgis_hub.config import Paths, Settings
from arcgis_hub.content import backup_content
from arcgis_hub.errors import CredentialError, HubError, LockTimeoutError
from arcgis_hub.feeds.accu import read_accu
from arcgis_hub.feeds.bushfire import HttpFetcher, read_bushfire
from arcgis_hub.layers import FeedResult
from arcgis_hub.publish import Outcome, check_hosted, privacy_sweep, publish_feed
from arcgis_hub.registry import Registry
from arcgis_hub.runs import latest_runs, write_run

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_CREDENTIAL = 3
USER_ENV = "ARCGIS_HUB_USERNAME"
PASSWORD_ENV = "ARCGIS_HUB_PASSWORD"
FEEDS = ("accu", "bushfire")
LOCK_WAIT_S = 900.0
LOCK_POLL_S = 5.0
REPO_CONTENT = Path(__file__).resolve().parents[2] / "content"

ClientFactory = Callable[[Settings], HubClient]


def connect(settings: Settings) -> HubClient:
    username = os.environ.get(USER_ENV)
    password = os.environ.get(PASSWORD_ENV)
    if not username or not password:
        raise CredentialError(
            f"{USER_ENV} and {PASSWORD_ENV} must be set; run under op run --env-file .env.tpl"
        )
    return ArcGISClient.sign_in(settings.org_url, username, password)


def read_feed(feed: str, settings: Settings, paths: Paths, today: date) -> FeedResult:
    if feed == "accu":
        return read_accu(settings.accu_export_dir)
    return read_bushfire(
        HttpFetcher(settings.bushfire_site_url),
        paths.cache / "bushfire",
        today,
        window_days=settings.window_days,
        stale_fail_days=settings.stale_fail_days,
        refresh_days=settings.refresh_days,
    )


@contextmanager
def hub_lock(path: Path, wait_s: float, poll_s: float) -> Iterator[bool]:
    """Yield True with the lock held, or False if another process keeps it for wait_s."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        deadline = time.monotonic() + wait_s
        waiting = False
        acquired = False
        while not acquired:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    break
                if not waiting:
                    print(
                        "another arcgis-hub publish is running; waiting for it to finish",
                        flush=True,
                    )
                    waiting = True
                time.sleep(poll_s)
        try:
            yield acquired
        finally:
            if acquired:
                fcntl.flock(handle, fcntl.LOCK_UN)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hub", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    publish = sub.add_parser("publish", help="publish one feed")
    publish.add_argument("feed", choices=FEEDS)
    publish.add_argument("--dry-run", action="store_true", help="validate and project credits")
    sub.add_parser("status", help="items, sizes, credit projection, last runs")
    sub.add_parser("check", help="items private, hosted row counts match the registry")
    backup = sub.add_parser("backup-content", help="save web content definitions")
    backup.add_argument("--out", type=Path, default=REPO_CONTENT)
    return parser


def _publish(
    feed: str,
    dry_run: bool,
    settings: Settings,
    paths: Paths,
    client_factory: ClientFactory,
    today: date,
) -> int:
    started = datetime.now(UTC)
    with hub_lock(paths.lock_file, LOCK_WAIT_S, LOCK_POLL_S) as acquired:
        paths.ensure_layout()
        if not acquired:
            timeout = LockTimeoutError(
                f"another publish held the lock for {LOCK_WAIT_S:.0f} seconds"
            )
            print(f"{type(timeout).__name__}: {timeout}", file=sys.stderr)
            write_run(paths.runs, feed, started, datetime.now(UTC), None, timeout)
            return EXIT_FAIL
        outcome: Outcome | None = None
        error: BaseException | None = None
        code = EXIT_OK
        try:
            result = read_feed(feed, settings, paths, today)
            client = client_factory(settings)
            registry = Registry.load(paths.registry_file)
            outcome = publish_feed(
                result,
                client,
                registry,
                paths.registry_file,
                settings,
                paths.work,
                dry_run=dry_run,
            )
            privacy_sweep(client)
        except CredentialError as exc:
            error, code = exc, EXIT_CREDENTIAL
            print(f"credential: {exc}", file=sys.stderr)
        except HubError as exc:
            error, code = exc, EXIT_FAIL
            print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        except Exception as exc:  # an arcgis or network failure: record it, then fail the unit
            error, code = exc, EXIT_FAIL
            traceback.print_exc()
        finally:
            record = write_run(paths.runs, feed, started, datetime.now(UTC), outcome, error)
        if outcome is not None and error is None:
            print(f"{feed}: {outcome.result} (as of {outcome.as_of}); run record {record.name}")
            for note in outcome.notes:
                print(f"note: {note}")
        return code


def _status(settings: Settings, paths: Paths, client: HubClient) -> int:
    registry = Registry.load(paths.registry_file)
    sizes = {i.id: i.size for i in client.items(HUB_TAG) if i.type == "Feature Service"}
    for name, entry in sorted(registry.entries.items()):
        megabytes = sizes.get(entry.service_item_id, 0) / 1_048_576
        print(f"{name}: item {entry.service_item_id}, {entry.rows} rows, {megabytes:.1f} MB")
    projected = annual_credits(sum(sizes.values()), settings.credits_per_10mb_month)
    print(f"projected credits a year: {projected:.1f} (ceiling {settings.credit_ceiling:.0f})")
    for feed, run in sorted(latest_runs(paths.runs).items()):
        print(f"last {feed} run: {run['result']} at {run['finished_at']}")
    return EXIT_OK


def _check(paths: Paths, client: HubClient) -> int:
    problems = check_hosted(client, Registry.load(paths.registry_file))
    try:
        privacy_sweep(client)
    except HubError as exc:
        problems.append(str(exc))
    for problem in problems:
        print(problem, file=sys.stderr)
    print("check passed" if not problems else f"check failed: {len(problems)} problem(s)")
    return EXIT_OK if not problems else EXIT_FAIL


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    paths: Paths | None = None,
    client_factory: ClientFactory = connect,
    today: date | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    settings = settings or Settings.load()
    paths = paths or Paths.from_env()
    today = today or datetime.now(UTC).date()
    if args.command == "publish":
        return _publish(args.feed, args.dry_run, settings, paths, client_factory, today)
    try:
        client = client_factory(settings)
    except CredentialError as exc:
        print(f"credential: {exc}", file=sys.stderr)
        return EXIT_CREDENTIAL
    if args.command == "status":
        return _status(settings, paths, client)
    if args.command == "check":
        return _check(paths, client)
    for path in backup_content(client, args.out):
        print(f"wrote {path}")
    return EXIT_OK
