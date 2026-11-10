"""Query parameters, and the sold-search filters eBay's /sold and the Cards API's /sold share."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Literal

Params = list[tuple[str, str]]

Site = Literal["EBAY_US", "EBAY_GB"]
Condition = Literal["new", "used", "parts", "other"]
AttrFilter = Mapping[str, str | Sequence[str]] | Sequence[str] | str
Grade = str | int | float
"""A grade as printed on a slab: 10, 9.5, or "Authentic"."""


def day(value: date | str) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def joined(value: str | int | float | Sequence[str | int | float]) -> str:
    """One value, or several joined the way the API takes a list: comma-separated."""
    if isinstance(value, (str, int, float)):
        return str(value)
    return ",".join(str(one) for one in value)


def _attr_params(attr: AttrFilter) -> Params:
    # The API takes one attr=Key:Value per filter, the parameter repeated.
    if isinstance(attr, str):
        return [("attr", attr)]
    if isinstance(attr, Mapping):
        params: Params = []
        for key, value in attr.items():
            # A number is one value too: {"Grade": 10}.
            for one in [value] if isinstance(value, (str, int, float)) else value:
                params.append(("attr", f"{key}:{one}"))
        return params
    return [("attr", one) for one in attr]


def _flag(value: bool | str | int) -> str:
    # False is a value here, not an absence: graded=0 asks for raw items. A "1" or "0"
    # passed as a string keeps its meaning; anything else gets the API's 400.
    if value is True:
        return "1"
    if value is False:
        return "0"
    return str(value)


def _details(value: bool | str) -> Params:
    # Sent only when asked for, since it doubles the price: a "0" or "false" string is
    # truthy and must not read as yes. Any other string goes through for the API to judge.
    if value is True or value in ("1", "true"):
        return [("details", "1")]
    if not value or value in ("0", "false"):
        return []
    return [("details", str(value))]


def optional(name: str, value: str | int | None) -> Params:
    """`[(name, value)]` when the value is set, for optional single parameters."""
    return [] if value is None or value == "" else [(name, str(value))]


def filter_params(
    condition: Condition | Sequence[Condition] | None,
    attr: AttrFilter | None,
    grader: str | Sequence[str] | None,
    grade: Grade | Sequence[Grade] | None,
    graded: bool | None,
    min_price: float | None,
    max_price: float | None,
    date_from: date | str | None,
    date_to: date | str | None,
    max_pages: int | None,
    details: bool,
    cursor: str | None,
) -> Params:
    """The filters every sold search shares, after the parameters that name the search."""
    params: Params = []
    if condition:
        params.append(("condition", joined(condition)))
    if attr:
        params.extend(_attr_params(attr))
    if grader is not None:
        params.extend(optional("grader", joined(grader)))
    if grade is not None:
        params.extend(optional("grade", joined(grade)))
    if graded is not None:
        params.append(("graded", _flag(graded)))
    if min_price is not None:
        params.append(("min_price", str(min_price)))
    if max_price is not None:
        params.append(("max_price", str(max_price)))
    if date_from is not None:
        params.append(("date_from", day(date_from)))
    if date_to is not None:
        params.append(("date_to", day(date_to)))
    if max_pages is not None:
        params.append(("max_pages", str(max_pages)))
    params.extend(_details(details))
    if cursor:
        params.append(("cursor", cursor))
    return params
