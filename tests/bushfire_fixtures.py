"""A tiny bushfire-exposure site served from memory."""

from __future__ import annotations

import json

HEADER = (
    "utc_date,poa_code_2021,radius_m,buildings_exposed,hotspots,abs_dwellings_exposed,"
    "osm_buildings_per_dwelling,filter_profile,building_version_id\n"
)


def _square(x: float, y: float) -> list[list[list[float]]]:
    return [[[x, y], [x + 0.1, y], [x + 0.1, y + 0.1], [x, y + 0.1], [x, y]]]


def _outline(code: str, x: float) -> dict[str, object]:
    """6056 has two parts, so the layer mixes Polygon and MultiPolygon as the real one does."""
    if code == "6056":
        parts = [_square(x, -32), _square(x + 0.2, -32)]
        return {"type": "MultiPolygon", "coordinates": parts}
    return {"type": "Polygon", "coordinates": _square(x, -32)}


def _collection(features: list[dict[str, object]]) -> bytes:
    return json.dumps({"type": "FeatureCollection", "features": features}).encode()


def site_files(latest: str = "2026-12-08") -> dict[str, bytes]:
    postal = [
        {
            "type": "Feature",
            "properties": {"poa_code_2021": code},
            "geometry": _outline(code, 115 + i),
        }
        for i, code in enumerate(["6000", "6056", "6558"])
    ]
    buffers = [
        {
            "type": "Feature",
            "properties": {"radius_m": radius, "hotspots": 2},
            "geometry": {"type": "Polygon", "coordinates": _square(116, -32)},
        }
        for radius in (1000, 5000, 10000)
    ]
    return {
        "status.json": json.dumps({"latest_date": latest}).encode(),
        "data/history/2026-12-06.csv": (
            HEADER
            + "2026-12-06,6000,1000,2,1,1.5,1.2,default,v1\n"
            + "2026-12-06,6000,5000,10,1,8.0,1.2,default,v1\n"
            + "2026-12-06,6000,10000,30,1,25.0,1.2,default,v1\n"
        ).encode(),
        "data/history/2026-12-08.csv": (
            HEADER
            + "2026-12-08,6056,1000,0,2,0.0,,default,v1\n"
            + "2026-12-08,6056,5000,4,2,3.0,1.3,default,v1\n"
            + "2026-12-08,6056,10000,9,2,7.0,1.3,default,v1\n"
        ).encode(),
        "data/postal_areas.geojson": _collection(postal),
        "data/buffers_latest.geojson": _collection(buffers),
    }


class FakeFetcher:
    """Serves ``files``; any other path is absent, as a 403 or 404 would be."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.requests: list[str] = []

    def get(self, path: str) -> bytes | None:
        self.requests.append(path)
        return self.files.get(path)
