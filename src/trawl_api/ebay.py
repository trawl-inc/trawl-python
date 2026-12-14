"""The eBay API: sold listings, one listing in full, and category lookup."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import TYPE_CHECKING

from ._models import CategoriesResponse, Item, SoldResponse
from ._params import (
    AttrFilter,
    Condition,
    Grade,
    Params,
    Site,
    filter_params,
    joined,
    optional,
    seller_params,
)

if TYPE_CHECKING:
    from ._client import AsyncTrawl, Trawl

__all__ = ["AsyncEbay", "AttrFilter", "Condition", "Ebay", "Grade", "Site"]

_PREFIX = "/ebay/v1"


def _sold_params(
    query: str | None,
    exclude: str | Sequence[str] | None,
    site: Site | None,
    category: str | int | None,
    seller: str | Sequence[str] | None,
    exclude_seller: str | Sequence[str] | None,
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
    # A category or a seller alone is a search (every matching sale, newest first), so an
    # empty query is left out rather than sent; the API says when one is required.
    params: Params = optional("query", query)
    if exclude:
        params.append(("exclude", joined(exclude)))
    if site:
        params.append(("site", site))
    if category is not None:
        params.append(("category", str(category)))
    searches = bool(query) or (category is not None and category != "")
    params.extend(seller_params(seller, exclude_seller, searches))
    params.extend(
        filter_params(
            condition,
            attr,
            grader,
            grade,
            graded,
            min_price,
            max_price,
            date_from,
            date_to,
            max_pages,
            details,
            cursor,
        )  # fmt: skip
    )
    return params


def _item_params(item_id: str | int, site: Site | None) -> Params:
    params: Params = [("item_id", str(item_id))]
    if site:
        params.append(("site", site))
    return params


def _categories_params(query: str | int, site: Site | None) -> Params:
    params: Params = [("query", str(query))]
    if site:
        params.append(("site", site))
    return params


class Ebay:
    def __init__(self, client: Trawl) -> None:
        self._client = client

    def sold(
        self,
        query: str | None = None,
        *,
        exclude: str | Sequence[str] | None = None,
        site: Site | None = None,
        category: str | int | None = None,
        seller: str | Sequence[str] | None = None,
        exclude_seller: str | Sequence[str] | None = None,
        condition: Condition | Sequence[Condition] | None = None,
        attr: AttrFilter | None = None,
        grader: str | Sequence[str] | None = None,
        grade: Grade | Sequence[Grade] | None = None,
        graded: bool | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
        date_from: date | str | None = None,
        date_to: date | str | None = None,
        max_pages: int | None = None,
        details: bool = False,
        cursor: str | None = None,
    ) -> SoldResponse:
        """Sold listings whose title contains every word of `query`, newest first.

        Args:
            query: Words that must all appear in the listing title, in any order. May be
                None with a `category` or `seller`: every sale in the category or by
                those sellers, newest first.
            exclude: Words that must not appear in the title.
            site: Marketplace: "EBAY_US" (the default), "EBAY_GB", "EBAY_FR", "EBAY_DE"
                or "EBAY_ES".
            category: An eBay leaf category id; find ids with `categories()`.
            seller: Sales by any of these eBay sellers: one username or up to 10 (a list
                or a comma-separated string), matched whole and case-insensitively. May
                stand on its own (with `query=None`) or narrow a query or category.
            exclude_seller: Leaves out sales by any of these eBay sellers, up to 10, as
                `seller` names them. Narrows a search, so a query, a category or
                `seller` is still required.
            condition: One or several of "new", "used", "parts", "other".
            attr: Item specifics to match, e.g. `{"Brand": "Apple", "Grade": ["9", "10"]}`.
                Different keys must all match; several values for one key match any.
            grader: Trading cards and coins: the slab's grading company, one or several
                (`["PSA", "CGC"]` matches either). Read from the listing page, so it
                narrows to sales whose details are available. Implies a graded item.
            grade: The grade as printed on the slab, one or several: `10`, `[9.5, 10]`,
                `"Authentic"`.
            graded: True for slabs only, False for raw (ungraded) items only.
            min_price: Minimum sale price in the marketplace's own currency.
            max_price: Maximum sale price in the marketplace's own currency.
            date_from: Earliest sale date, inclusive (a `date` or "YYYY-MM-DD").
            date_to: Latest sale date, inclusive.
            max_pages: Pages of 100 results to return in this one response, 1-20
                (1 when omitted). Also the most credits the call can cost.
            details: Include each result's full listing details (`listing.details`).
            cursor: The `next_cursor` of a previous response, to continue that search
                from where it stopped. The search must be the same; only `max_pages`
                may change. None, the value that ends a walk, sends nothing.

        Costs 1 credit per page of results returned, 2 with `details=True`;
        a search that matches nothing is free. A full response (`count` equals
        `max_pages` x 100) carries `next_cursor` for the next pages.

        Raises `TrawlError` before anything is sent for a `seller` or `exclude_seller`
        list the API would refuse: more than 10 names, a name with a space or over 64
        characters, a name in both lists, or `exclude_seller` with no query, category or
        `seller`.
        """
        params = _sold_params(
            query, exclude, site, category, seller, exclude_seller, condition, attr,
            grader, grade, graded, min_price, max_price, date_from, date_to, max_pages,
            details, cursor,
        )  # fmt: skip
        return self._client._get(f"{_PREFIX}/sold", params, SoldResponse)

    def item(self, item_id: str | int, *, site: Site | None = None) -> Item:
        """One sold listing in full, by the `item_id` of any `sold()` result.

        Costs 1 credit. Details become available a few minutes after a sale;
        until then the call raises `NotFoundError`, which is never billed. A
        listing eBay has removed answers free, with `item.is_removed` true.
        """
        return self._client._get(f"{_PREFIX}/item", _item_params(item_id, site), Item)

    def categories(self, query: str | int, *, site: Site | None = None) -> CategoriesResponse:
        """eBay leaf categories by name, busiest first; a numeric query looks up that id.

        Costs 1 credit, nothing if no category matches. Category ids differ per
        marketplace, so pass the same `site` you will search with.
        """
        return self._client._get(
            f"{_PREFIX}/categories", _categories_params(query, site), CategoriesResponse
        )


class AsyncEbay:
    def __init__(self, client: AsyncTrawl) -> None:
        self._client = client

    async def sold(
        self,
        query: str | None = None,
        *,
        exclude: str | Sequence[str] | None = None,
        site: Site | None = None,
        category: str | int | None = None,
        seller: str | Sequence[str] | None = None,
        exclude_seller: str | Sequence[str] | None = None,
        condition: Condition | Sequence[Condition] | None = None,
        attr: AttrFilter | None = None,
        grader: str | Sequence[str] | None = None,
        grade: Grade | Sequence[Grade] | None = None,
        graded: bool | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
        date_from: date | str | None = None,
        date_to: date | str | None = None,
        max_pages: int | None = None,
        details: bool = False,
        cursor: str | None = None,
    ) -> SoldResponse:
        """Sold listings matching `query`, newest first. See `Ebay.sold`."""
        params = _sold_params(
            query, exclude, site, category, seller, exclude_seller, condition, attr,
            grader, grade, graded, min_price, max_price, date_from, date_to, max_pages,
            details, cursor,
        )  # fmt: skip
        return await self._client._get(f"{_PREFIX}/sold", params, SoldResponse)

    async def item(self, item_id: str | int, *, site: Site | None = None) -> Item:
        """One sold listing in full. See `Ebay.item`."""
        return await self._client._get(f"{_PREFIX}/item", _item_params(item_id, site), Item)

    async def categories(self, query: str | int, *, site: Site | None = None) -> CategoriesResponse:
        """eBay leaf categories by name or id. See `Ebay.categories`."""
        return await self._client._get(
            f"{_PREFIX}/categories", _categories_params(query, site), CategoriesResponse
        )
