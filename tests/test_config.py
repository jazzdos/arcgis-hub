"""``Paths`` finds the data root, makes the layout and lists dated snapshots."""

from pathlib import Path

import pytest

from arcgis_hub.config import DATA_ENV, DEFAULT_DATA_ROOT, OUTPUT_DIR, SUBDIRS, Paths


def test_from_env_prefers_the_argument_then_the_variable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv(DATA_ENV, raising=False)
    assert Paths.from_env().root == DEFAULT_DATA_ROOT.expanduser()
    monkeypatch.setenv(DATA_ENV, str(tmp_path / "from-env"))
    assert Paths.from_env().root == tmp_path / "from-env"
    assert Paths.from_env(tmp_path / "argument").root == tmp_path / "argument"


def test_from_env_treats_an_empty_variable_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(DATA_ENV, "")
    assert Paths.from_env().root == DEFAULT_DATA_ROOT.expanduser()


def test_output_dir_is_at_the_repo_root() -> None:
    assert OUTPUT_DIR == Path(__file__).resolve().parents[1] / "outputs"


def test_ensure_layout_makes_every_subdir(tmp_path: Path) -> None:
    Paths(root=tmp_path).ensure_layout()
    assert {child.name for child in tmp_path.iterdir()} == set(SUBDIRS)


def test_manifest_is_the_fetch_log_folder_that_ensure_layout_makes(tmp_path: Path) -> None:
    paths = Paths(root=tmp_path)
    paths.ensure_layout()
    assert paths.manifest == tmp_path / "manifest"
    assert paths.manifest.is_dir()


def test_snapshots_are_oldest_first_and_skip_folders_without_the_file(tmp_path: Path) -> None:
    paths = Paths(root=tmp_path)
    for as_of in ("2026-02-01", "2026-01-01"):
        folder = paths.raw / "register" / as_of
        folder.mkdir(parents=True)
        (folder / "register.csv").write_text("id\n")
    (paths.raw / "register" / "2026-03-01").mkdir()
    assert [as_of for as_of, _ in paths.snapshots("register", "register.csv")] == [
        "2026-01-01",
        "2026-02-01",
    ]
    assert paths.snapshots("absent", "register.csv") == []


def test_snapshots_skip_folders_that_are_not_iso_dates(tmp_path: Path) -> None:
    paths = Paths(root=tmp_path)
    for name in ("2026-01-01", "backup", "20260102"):
        folder = paths.raw / "register" / name
        folder.mkdir(parents=True)
        (folder / "register.csv").write_text("id\n")
    assert [as_of for as_of, _ in paths.snapshots("register", "register.csv")] == ["2026-01-01"]
