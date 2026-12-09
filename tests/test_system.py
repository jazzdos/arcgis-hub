"""Unit templates alert, read credentials and persist; install.sh renders one service per feed.

The feed services are not systemd template units: a unit name with an instance after an at
sign matches the email pattern of the STANDARDS section 5 identity scan.
"""

import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SYSTEM = REPO / "system"


def test_feed_service_alerts_reads_credentials_and_pings_kuma() -> None:
    text = (SYSTEM / "arcgis-hub-feed.service.in").read_text()
    assert "OnFailure=arcgis-hub-alert@%n.service" in text
    assert "LoadCredential=op-service-account-token:" in text
    assert (
        "LoadCredential=kuma-push-url:%h/.config/credstore/arcgis-hub-@FEED@-kuma-push-url" in text
    )
    assert "op run --env-file .env.tpl -- @ENV_PREFIX@/bin/hub publish @FEED@" in text
    assert "ExecStartPost=" in text


def test_timers_are_persistent_and_start_their_feed() -> None:
    for feed, calendar in (("accu", "*-*-03 06:00:00 UTC"), ("bushfire", "*-*-* 04:30:00 UTC")):
        text = (SYSTEM / f"arcgis-hub-{feed}.timer").read_text()
        assert f"OnCalendar={calendar}" in text
        assert "Persistent=true" in text
        assert f"Unit=arcgis-hub-{feed}.service" in text


PATHS = (
    "--env-prefix",
    "/opt/envs/arcgis-hub",
    "--data-root",
    "/mnt/data/arcgis-hub",
    "--repo-dir",
    "/srv/arcgis-hub",
)


def _install(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SYSTEM / "install.sh"), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "HOME": str(tmp_path), "SYSTEMCTL": "true"},
        check=False,
    )


def test_install_dry_run_writes_nothing(tmp_path: Path) -> None:
    result = _install(tmp_path, "--dry-run", *PATHS)
    assert result.returncode == 0, result.stderr
    assert "would write" in result.stdout and "arcgis-hub-bushfire.service" in result.stdout
    assert "enable --now arcgis-hub-accu.timer arcgis-hub-bushfire.timer" in result.stdout
    assert not (tmp_path / ".config").exists()


def test_install_renders_one_service_per_feed(tmp_path: Path) -> None:
    result = _install(tmp_path, *PATHS)
    assert result.returncode == 0, result.stderr
    unit_dir = tmp_path / ".config" / "systemd" / "user"
    assert sorted(p.name for p in unit_dir.iterdir()) == [
        "arcgis-hub-accu.service",
        "arcgis-hub-accu.timer",
        "arcgis-hub-alert@.service",
        "arcgis-hub-bushfire.service",
        "arcgis-hub-bushfire.timer",
    ]
    service = (unit_dir / "arcgis-hub-bushfire.service").read_text()
    assert "/opt/envs/arcgis-hub/bin/hub publish bushfire" in service
    assert "arcgis-hub-bushfire-kuma-push-url" in service
    assert "WorkingDirectory=/srv/arcgis-hub" in service
    assert "@FEED@" not in service and "@ENV_PREFIX@" not in service


def test_install_rejects_a_relative_path(tmp_path: Path) -> None:
    assert _install(tmp_path, "--dry-run", "--data-root", "relative/path").returncode == 2


def test_env_template_holds_only_secret_references() -> None:
    lines = [
        line
        for line in (REPO / ".env.tpl").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert {line.split("=", 1)[0] for line in lines} == {
        "ARCGIS_HUB_USERNAME",
        "ARCGIS_HUB_PASSWORD",
        "DISCORD_WEBHOOK_URL",
    }
    assert all(line.split("=", 1)[1].startswith("op://luminosity/arcgis-hub/") for line in lines)
