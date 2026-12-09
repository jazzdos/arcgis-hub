"""What a feed adapter hands to the publisher."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd


@dataclass(frozen=True, eq=False)
class Layer:
    """One hosted layer or table. ``frame`` is a GeoDataFrame for a feature layer."""

    name: str
    title: str
    kind: Literal["feature", "table"]
    frame: pd.DataFrame
    snippet: str
    licence: str
    attribution: str
    as_of: str


@dataclass(frozen=True, eq=False)
class FeedResult:
    """Every layer of one feed, validated, with the version used for change detection."""

    feed: str
    source_version: str
    as_of: str
    layers: tuple[Layer, ...]
    notes: tuple[str, ...] = ()
