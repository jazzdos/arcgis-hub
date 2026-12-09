"""Hosted feature storage costs 2.4 credits per 10 MB per month."""

import pytest

from arcgis_hub.budget import BYTES_PER_10MB, annual_credits, check_budget
from arcgis_hub.errors import BudgetError


def test_ten_megabytes_for_a_year_is_28_8_credits() -> None:
    assert annual_credits(BYTES_PER_10MB, 2.4) == pytest.approx(28.8)


def test_replaced_items_do_not_count_twice() -> None:
    current = {"a": BYTES_PER_10MB, "b": BYTES_PER_10MB}
    projected = check_budget(current, {"b"}, [BYTES_PER_10MB], factor=1.0, rate=2.4, ceiling=150)
    assert projected == pytest.approx(57.6)


def test_over_the_ceiling_refuses() -> None:
    with pytest.raises(BudgetError, match="exceeds the ceiling of 150"):
        check_budget({}, set(), [6 * BYTES_PER_10MB], factor=1.0, rate=2.4, ceiling=150)
