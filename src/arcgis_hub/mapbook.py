"""Map book rules shared by pro/make_map_book.py and its tests."""

from __future__ import annotations

from datetime import date

INDEX_QUERY = "exposed_days > 0"
LAYOUT = "Map book"
LICENSED = frozenset({"ArcView", "ArcEditor", "ArcInfo"})
SIGN_IN_HELP = (
    "ArcGIS Pro is not signed in or not licensed on this machine. Open ArcGIS Pro, sign in "
    "to the arcgis-hub organisation with 'Sign me in automatically' ticked, close Pro, then "
    "run this script again."
)


class SignInError(Exception):
    """Pro's Named User sign-in is missing or has lapsed."""


def require_licence(product_info: str) -> None:
    if product_info not in LICENSED:
        raise SignInError(f"{SIGN_IN_HELP} (arcpy.ProductInfo() returned {product_info!r})")


def map_book_filename(window_end: str) -> str:
    date.fromisoformat(window_end)
    return f"fire-exposure-map-book-{window_end}.pdf"
