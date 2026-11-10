"""The Cards API: the trading-card catalog, its sets, and one card's sales."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import TYPE_CHECKING

from ._models import CardSearchResponse, CardSetsResponse, CardSoldResponse
from ._params import (
    AttrFilter,
    Condition,
    Grade,
    Params,
    Site,
    filter_params,
    joined,
    optional,
)

if TYPE_CHECKING:
    from ._client import AsyncTrawl, Trawl

__all__ = ["AsyncCards", "Cards"]

_PREFIX = "/cards/v1"


def _catalog_params(game: str | None, lang: str | None) -> Params:
    return [*optional("game", game), *optional("lang", lang)]


def _search_params(
    query: str | None,
    set: str | None,
    number: str | int | None,
    id: str | None,
    game: str | None,
    lang: str | None,
) -> Params:
    return [
        *optional("query", query),
        *optional("set", set),
        *optional("number", number),
        *optional("id", id),
        *_catalog_params(game, lang),
    ]


def _sold_params(
    card: str,
    site: Site | None,
    game: str | None,
    lang: str | None,
    exclude: str | Sequence[str] | None,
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
    params: Params = [("card", card)]
    if site:
        params.append(("site", site))
    params.extend(_catalog_params(game, lang))
    if exclude:
        params.append(("exclude", joined(exclude)))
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


class Cards:
    def __init__(self, client: Trawl) -> None:
        self._client = client

    def search(
        self,
        query: str | None = None,
        *,
        set: str | None = None,
        number: str | int | None = None,
        id: str | None = None,
        game: str | None = None,
        lang: str | None = None,
    ) -> CardSearchResponse:
        """Catalogued cards matching the words of their name, newest set first.

        A word of `query` that is only digits is the card's number, and "4/102" is the
        number with the set's printed size, so `search("charizard 4/102")` is one card.

        Args:
            query: Words of the card's name, and its number.
            set: A set id ("base1") or words of the set's name ("base set").
            number: The number printed on the card, in any spelling: 4, "004", "SWSH248".
            id: One card by its id ("base1-4"): the exact lookup.
            game: "pokemon", the default and the only game catalogued so far.
            lang: "en", the default and the only language catalogued so far.

        At most 50 cards; `total` counts them all. Costs 1 credit, nothing if no card
        matches. Each card's `id` is what `sold()` takes.
        """
        params = _search_params(query, set, number, id, game, lang)
        return self._client._get(f"{_PREFIX}/search", params, CardSearchResponse)

    def sets(
        self, query: str | None = None, *, game: str | None = None, lang: str | None = None
    ) -> CardSetsResponse:
        """The catalog's sets, newest first, each with its printed size and card count.

        With no `query`, every set in one answer; with one, the sets whose name has every
        word of it, or the set with that id. A set's `id` is the `set` of `search()`.
        Costs 1 credit, nothing if no set matches.
        """
        params = [*optional("query", query), *_catalog_params(game, lang)]
        return self._client._get(f"{_PREFIX}/sets", params, CardSetsResponse)

    def sold(
        self,
        card: str,
        *,
        site: Site | None = None,
        game: str | None = None,
        lang: str | None = None,
        exclude: str | Sequence[str] | None = None,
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
    ) -> CardSoldResponse:
        """One card's eBay sales, newest first, by its `id` from `search()`.

        The same search as `client.ebay.sold()`, with the same filters, paging, `details`
        and `cursor`, written from the catalog instead of a query and category.
        `grader="PSA", grade=10` is the card's PSA 10 history. The answer's `match` says
        which titles counted as the card; narrow it with `exclude`.

        Costs 1 credit per page of results returned, 2 with `details=True`; nothing
        when nothing matched. An id the catalog does not have raises `NotFoundError`,
        which is never billed.
        """
        params = _sold_params(
            card, site, game, lang, exclude, condition, attr, grader, grade, graded,
            min_price, max_price, date_from, date_to, max_pages, details, cursor,
        )  # fmt: skip
        return self._client._get(f"{_PREFIX}/sold", params, CardSoldResponse)


class AsyncCards:
    def __init__(self, client: AsyncTrawl) -> None:
        self._client = client

    async def search(
        self,
        query: str | None = None,
        *,
        set: str | None = None,
        number: str | int | None = None,
        id: str | None = None,
        game: str | None = None,
        lang: str | None = None,
    ) -> CardSearchResponse:
        """Catalogued cards by name, number or set. See `Cards.search`."""
        params = _search_params(query, set, number, id, game, lang)
        return await self._client._get(f"{_PREFIX}/search", params, CardSearchResponse)

    async def sets(
        self, query: str | None = None, *, game: str | None = None, lang: str | None = None
    ) -> CardSetsResponse:
        """The catalog's sets, newest first. See `Cards.sets`."""
        params = [*optional("query", query), *_catalog_params(game, lang)]
        return await self._client._get(f"{_PREFIX}/sets", params, CardSetsResponse)

    async def sold(
        self,
        card: str,
        *,
        site: Site | None = None,
        game: str | None = None,
        lang: str | None = None,
        exclude: str | Sequence[str] | None = None,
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
    ) -> CardSoldResponse:
        """One card's eBay sales by its id. See `Cards.sold`."""
        params = _sold_params(
            card, site, game, lang, exclude, condition, attr, grader, grade, graded,
            min_price, max_price, date_from, date_to, max_pages, details, cursor,
        )  # fmt: skip
        return await self._client._get(f"{_PREFIX}/sold", params, CardSoldResponse)
