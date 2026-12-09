"""Read bushfire-exposure's public site files.

Contract: status.json (latest_date), data/history/YYYY-MM-DD.csv (one file per date that has
rows, columns CSV_COLUMNS), data/postal_areas.geojson (every Postal Area outline) and
data/buffers_latest.geojson (one feature per radius). See bushfire-exposure
src/fire_exposure/publish/site.py and render.py.
"""

from __future__ import annotations

import hashlib
import io
import json
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Protocol

import geopandas as gpd
import pandas as pd

from arcgis_hub.contract import require_columns, require_count, require_epsg
from arcgis_hub.errors import ContractError, StaleUpstreamError
from arcgis_hub.layers import FeedResult, Layer


class Fetcher(Protocol):
    def get(self, path: str) -> bytes | None:
        """The file's bytes, or None when the site does not have it."""
        ...


class HttpFetcher:
    """Reads the public site. CloudFront in front of a private bucket answers a missing
    file with 403, so 403 and 404 both mean absent."""

    def __init__(self, base_url: str, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def get(self, path: str) -> bytes | None:
        request = urllib.request.Request(
            f"{self.base_url}/{path}", headers={"User-Agent": "arcgis-hub"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data: bytes = response.read()
                return data
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return None
            raise


def window_dates(latest: date, window_days: int) -> list[date]:
    return [latest - timedelta(days=n) for n in range(window_days - 1, -1, -1)]


def sync_history(
    fetcher: Fetcher, cache_dir: Path, latest: date, *, window_days: int, refresh_days: int
) -> dict[date, bytes]:
    """Bring the cached history up to date and return every file in the window.

    Dates older than the refresh window are fetched once; a date with no file is remembered
    in absent.json so it is not asked for again. The last ``refresh_days`` dates are always
    fetched because bushfire-exposure revises them.
    """
    history_dir = cache_dir / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    absent_file = cache_dir / "absent.json"
    absent = set(json.loads(absent_file.read_text())) if absent_file.is_file() else set()
    days = window_dates(latest, window_days)
    refresh_from = latest - timedelta(days=refresh_days - 1)
    found: dict[date, bytes] = {}
    for day in days:
        name = day.isoformat()
        path = history_dir / f"{name}.csv"
        if day < refresh_from and (path.is_file() or name in absent):
            if path.is_file():
                found[day] = path.read_bytes()
            continue
        data = fetcher.get(f"data/history/{name}.csv")
        if data is None:
            absent.add(name)
            path.unlink(missing_ok=True)
        else:
            absent.discard(name)
            path.write_bytes(data)
            found[day] = data
    keep = {day.isoformat() for day in days}
    for old in history_dir.glob("*.csv"):
        if old.stem not in keep:
            old.unlink()
    absent_file.write_text(json.dumps(sorted(absent & keep)))
    return found


CSV_COLUMNS = (
    "utc_date",
    "poa_code_2021",
    "radius_m",
    "buildings_exposed",
    "hotspots",
    "abs_dwellings_exposed",
    "osm_buildings_per_dwelling",
    "filter_profile",
    "building_version_id",
)
RADII = (1000, 5000, 10000)
LATEST_COLUMNS = ("latest_1km", "latest_5km", "latest_10km")
SUMMARY_COLUMNS = ("exposed_days", "max_buildings_exposed", *LATEST_COLUMNS)


def daily_frame(history: dict[date, bytes]) -> pd.DataFrame:
    frames = []
    for day, data in sorted(history.items()):
        frame = pd.read_csv(
            io.BytesIO(data),
            dtype={"poa_code_2021": str, "filter_profile": str, "building_version_id": str},
        )
        if tuple(frame.columns) != CSV_COLUMNS:
            raise ContractError(
                f"bushfire history {day}: columns {list(frame.columns)}, "
                f"expected {list(CSV_COLUMNS)}"
            )
        frames.append(frame)
    daily = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if daily.empty:
        raise ContractError("bushfire: no history rows in the window")
    unknown = sorted(set(int(r) for r in daily["radius_m"]) - set(RADII))
    if unknown:
        raise ContractError(f"bushfire: unexpected radius_m values {unknown}")
    daily["utc_date"] = pd.to_datetime(daily["utc_date"], utc=True)
    for column in ("radius_m", "buildings_exposed", "hotspots"):
        daily[column] = daily[column].astype("int32")
    daily = daily.drop(columns=["building_version_id"])
    return daily.sort_values(["utc_date", "poa_code_2021", "radius_m"]).reset_index(drop=True)


def postal_summary(daily: pd.DataFrame, latest: date) -> pd.DataFrame:
    exposed = daily[daily["buildings_exposed"] > 0]
    days = exposed.groupby("poa_code_2021")["utc_date"].nunique().rename("exposed_days")
    peak = daily.groupby("poa_code_2021")["buildings_exposed"].max()
    on_latest = daily[daily["utc_date"].dt.date == latest]
    if on_latest.empty:
        latest_counts = pd.DataFrame(columns=list(LATEST_COLUMNS))
    else:
        latest_counts = on_latest.pivot_table(
            index="poa_code_2021", columns="radius_m", values="buildings_exposed", aggfunc="sum"
        )
        latest_counts = latest_counts.reindex(columns=list(RADII))
        latest_counts.columns = list(LATEST_COLUMNS)
    summary = pd.concat([days, peak.rename("max_buildings_exposed"), latest_counts], axis=1)
    return summary.reindex(columns=list(SUMMARY_COLUMNS))


def postal_frame(
    outlines: gpd.GeoDataFrame, daily: pd.DataFrame, latest: date, window_start: date
) -> gpd.GeoDataFrame:
    summary = postal_summary(daily, latest)
    frame = outlines[["poa_code_2021", "geometry"]].merge(
        summary, left_on="poa_code_2021", right_index=True, how="left"
    )
    for column in SUMMARY_COLUMNS:
        frame[column] = frame[column].fillna(0).astype("int32")
    frame["window_start"] = window_start.isoformat()
    frame["window_end"] = latest.isoformat()
    return frame


FEED = "bushfire"
STATUS_PATH = "status.json"
POSTAL_PATH = "data/postal_areas.geojson"
BUFFERS_PATH = "data/buffers_latest.geojson"
POSTAL_BOUNDS = (380, 390)
LICENCE = "ODbL 1.0"
ATTRIBUTION = (
    "OpenStreetMap contributors (ODbL); NASA FIRMS (LANCE/EOSDIS); Australian Bureau of "
    "Statistics (CC BY 4.0); Digital Earth Australia Hotspots, Geoscience Australia. "
    "Per-postcode aggregates by bushfire-exposure."
)


def _required(fetcher: Fetcher, path: str, missing: str) -> bytes:
    data = fetcher.get(path)
    if data is None:
        raise ContractError(missing)
    return data


def read_bushfire(
    fetcher: Fetcher,
    cache_dir: Path,
    today: date,
    *,
    window_days: int = 365,
    stale_fail_days: int = 3,
    refresh_days: int = 5,
    postal_bounds: tuple[int, int] | None = None,
) -> FeedResult:
    postal_bounds = postal_bounds if postal_bounds is not None else POSTAL_BOUNDS
    status = json.loads(_required(fetcher, STATUS_PATH, "bushfire: status.json not found"))
    if not status.get("latest_date"):
        raise ContractError("bushfire: status.json has no latest_date")
    latest = date.fromisoformat(str(status["latest_date"]))
    age = (today - latest).days
    if age > stale_fail_days:
        raise StaleUpstreamError(
            f"bushfire: latest_date {latest} is {age} days old (limit {stale_fail_days})"
        )
    notes = [f"upstream stale: latest_date {latest} is {age} days old"] if age > 1 else []

    history = sync_history(
        fetcher, cache_dir, latest, window_days=window_days, refresh_days=refresh_days
    )
    daily = daily_frame(history)

    postal_bytes = _required(
        fetcher,
        POSTAL_PATH,
        "bushfire: data/postal_areas.geojson is not published "
        "(prerequisite story on the bushfire-exposure board)",
    )
    outlines = gpd.read_file(io.BytesIO(postal_bytes))
    require_epsg(outlines, 4326, "bushfire postal_areas")
    require_columns(outlines, ["poa_code_2021"], "bushfire postal_areas")
    require_count(len(outlines), postal_bounds, "bushfire postal_areas")
    outlines["poa_code_2021"] = outlines["poa_code_2021"].astype(str)

    buffers_bytes = _required(fetcher, BUFFERS_PATH, "bushfire: buffers_latest.geojson not found")
    buffers = gpd.read_file(io.BytesIO(buffers_bytes))
    require_count(len(buffers), (len(RADII), len(RADII)), "bushfire buffers_latest")
    require_columns(buffers, ["radius_m", "hotspots"], "bushfire buffers_latest")
    buffers = buffers[["radius_m", "hotspots", "geometry"]].copy()
    buffers["radius_m"] = buffers["radius_m"].astype("int32")
    buffers["hotspots"] = buffers["hotspots"].astype("int32")

    window_start = window_dates(latest, window_days)[0]
    digest = hashlib.sha256()
    digest.update(latest.isoformat().encode())
    digest.update(daily.to_csv(index=False).encode())
    digest.update(postal_bytes)
    digest.update(buffers_bytes)

    as_of = latest.isoformat()
    common = {"licence": LICENCE, "attribution": ATTRIBUTION, "as_of": as_of}
    layers = (
        Layer(
            name="fire_postal_areas",
            title="Postal areas: building exposure to active fire",
            kind="feature",
            frame=postal_frame(outlines, daily, latest, window_start),
            snippet="WA Postal Areas with days of building exposure and the latest counts.",
            **common,
        ),
        Layer(
            name="fire_exposure_daily",
            title="Daily building exposure by postal area",
            kind="table",
            frame=daily,
            snippet="Buildings within 1, 5 and 10 km of a FIRMS hotspot, per day and postal area.",
            **common,
        ),
        Layer(
            name="fire_buffers_latest",
            title="Hotspot buffers, latest day",
            kind="feature",
            frame=buffers,
            snippet="Union of the 1, 5 and 10 km buffers around the latest day's hotspots.",
            **common,
        ),
    )
    return FeedResult(
        feed=FEED,
        source_version=digest.hexdigest(),
        as_of=as_of,
        layers=layers,
        notes=tuple(notes),
    )
