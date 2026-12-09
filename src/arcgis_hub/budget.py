"""Projected yearly credit burn of hosted feature storage."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence

from arcgis_hub.errors import BudgetError

BYTES_PER_10MB = 10 * 1024 * 1024


def annual_credits(total_bytes: int, rate: float) -> float:
    return total_bytes / BYTES_PER_10MB * rate * 12


def check_budget(
    current: Mapping[str, int],
    replacing: Collection[str],
    new_bytes: Sequence[int],
    *,
    factor: float,
    rate: float,
    ceiling: float,
) -> float:
    kept = sum(size for item_id, size in current.items() if item_id not in replacing)
    projected = annual_credits(kept + int(sum(new_bytes) * factor), rate)
    if projected > ceiling:
        raise BudgetError(
            f"projected {projected:.1f} credits a year exceeds the ceiling of {ceiling:.0f}"
        )
    return projected
