"""Query parameters, and the sold-search filters eBay's /sold and the Cards API's /sold share."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from typing import Literal

from ._errors import TrawlError

Params = list[tuple[str, str]]

Site = Literal["EBAY_US", "EBAY_GB", "EBAY_FR", "EBAY_DE", "EBAY_ES"]
"""The marketplace: ebay.com, ebay.co.uk, ebay.fr, ebay.de or ebay.es."""
Condition = Literal["new", "used", "parts", "other"]
AttrFilter = Mapping[str, str | int | float | Sequence[str | int | float]] | Sequence[str] | str
"""Item specifics to match: `{"Brand": "Apple", "Grade": [9, 10]}`; values may be numbers."""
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


MAX_SELLERS = 10
"""`seller` and `exclude_seller` each take at most this many usernames, as the API does."""
_MAX_SELLER_LENGTH = 64  # eBay caps a username at 64 characters; the API refuses longer.
_SPACE = re.compile(r"\s")


def _seller_names(value: str | Iterable[str] | None) -> list[str]:
    # Read the way the API reads a list: one username or several (a list, or one
    # comma-separated string), each trimmed and lower-cased (eBay usernames are not case
    # sensitive), empties dropped and duplicates folded.
    if value is None:
        return []
    given = [value] if isinstance(value, str) else list(value)
    names = (part.strip().lower() for one in given for part in str(one).split(","))
    return list(dict.fromkeys(name for name in names if name))


def _check_sellers(name: str, names: list[str]) -> None:
    # The API's own checks on one list, in its own words.
    if len(names) > MAX_SELLERS:
        raise TrawlError(f"{name} has too many sellers ({len(names)}) — the limit is {MAX_SELLERS}")
    for one in names:
        if len(one) > _MAX_SELLER_LENGTH or _SPACE.search(one):
            raise TrawlError(
                f'{name} "{one[:80]}" is not an eBay username — a username has no spaces '
                f"and at most {_MAX_SELLER_LENGTH} characters"
            )


def seller_params(
    seller: str | Iterable[str] | None,
    exclude_seller: str | Iterable[str] | None,
    searches: bool,
) -> Params:
    """The `seller` and `exclude_seller` parameters, checked as the API checks them.

    In the API's order, so a list it would refuse raises `TrawlError` before a request is
    sent. `seller` may stand on its own as a search (no query or category);
    `exclude_seller` only narrows one, so a query, a category or `seller` is still
    required. A name in both lists could match nothing, so that is refused too. Sent
    lower-cased and deduplicated, which is how the API reads them anyway.
    """
    sellers = _seller_names(seller)
    excluded = _seller_names(exclude_seller)
    if not sellers and not excluded:
        return []
    if not searches and not sellers:
        raise TrawlError(
            "seller and exclude_seller narrow a search: a query or a category is still required"
        )
    _check_sellers("seller", sellers)
    _check_sellers("exclude_seller", excluded)
    overlap = [one for one in excluded if one in sellers]
    if overlap:
        raise TrawlError(
            f"exclude_seller overlaps seller: {', '.join(overlap)} — no result could match"
        )
    params: Params = []
    if sellers:
        params.append(("seller", ",".join(sellers)))
    if excluded:
        params.append(("exclude_seller", ",".join(excluded)))
    return params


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
