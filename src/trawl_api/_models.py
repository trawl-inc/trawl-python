from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    ValidationError,
    ValidationInfo,
    ValidatorFunctionWrapHandler,
    field_validator,
)


@dataclass(frozen=True)
class RateLimit:
    """The account's allowance, read from the response's X-RateLimit-* headers."""

    limit: int | None
    """Credits included in the plan per month."""
    remaining: int | None
    """Credits left in this billing window."""
    reset: datetime | None
    """When the window resets (the billing period's end)."""


def rate_limit_from_headers(headers: Mapping[str, str]) -> RateLimit | None:
    def number(name: str) -> int | None:
        try:
            return int(headers[name])
        except (KeyError, ValueError):
            return None

    limit = number("x-ratelimit-limit")
    remaining = number("x-ratelimit-remaining")
    reset_at = number("x-ratelimit-reset")
    if limit is None and remaining is None and reset_at is None:
        return None
    reset = None
    if reset_at is not None:
        # A Unix timestamp; read milliseconds as well as seconds.
        seconds = reset_at / 1000 if reset_at > 100_000_000_000 else reset_at
        reset = datetime.fromtimestamp(seconds, tz=timezone.utc)
    return RateLimit(limit=limit, remaining=remaining, reset=reset)


class _Model(BaseModel):
    # extra="allow": a field the API adds later is kept on the object instead of
    # breaking every installed version of the package.
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class APIResponse(_Model):
    credits_charged: int = 0
    """Credits this call cost. 0 for a search that matched nothing."""

    _rate_limit: RateLimit | None = PrivateAttr(default=None)

    @property
    def rate_limit(self) -> RateLimit | None:
        """The account's allowance after this call, when the API sent it."""
        return self._rate_limit


class Grading(_Model):
    """Trading cards and coins: a slab's grader and grade, or a raw card's declared
    condition, read from the listing page's condition line, or from the sale's title on a
    `cards.sold()` result whose page was not read (`source == "title"`)."""

    graded: bool | None = None
    """A professionally graded slab, or not."""
    grader: str | None = None
    """The grading company, e.g. "PSA", "CGC", "BGS". Graded only."""
    grader_name: str | None = None
    """The company's full name, when the listing gave it. On item details only."""
    grade: str | None = None
    """The grade as printed, e.g. "10", "9.5", "Authentic". Graded only."""
    condition: str | None = None
    """A raw card's declared condition, e.g. "Near mint or better". On item details only."""
    source: str | None = None
    """"title" when the grading was read from the sale's title, not the listing page: the
    seller's words, not eBay's condition line. None when it came from the page."""


class Attribute(_Model):
    key: str
    value: str
    values: list[str] = Field(default_factory=list)


class Seller(_Model):
    username: str
    feedback_percent: float | None = None
    feedback_count: int | None = None
    items_sold: int | None = None


class Feedback(_Model):
    username: str | None = None
    rating: str | None = None
    comment: str | None = None
    age_text: str | None = None


class Sale(_Model):
    date_sold: datetime
    sale_price: float
    shipping_price: float | None = None
    currency: str | None = None
    condition: str | None = None


class Item(APIResponse):
    """One listing in full, as GET /item answers it.

    A listing eBay has removed carries only `site`, `item_id` and
    `listing_state == "removed"`; every other field is then empty.
    """

    site: str | None = None
    item_id: str | None = None
    title: str | None = None
    condition: str | None = None
    condition_raw: str | None = None
    condition_description: str | None = None
    grading: Grading | None = None
    listing_state: str | None = None
    sold_at: datetime | None = None
    last_updated: datetime | None = None
    sale_price: float | None = None
    currency: str | None = None
    list_price: float | None = None
    """The higher asking price `sale_price` was bargained or marked down from: the ask
    of an accepted offer, or a markdown's "was". None when there is none."""
    buying_format: str | None = None
    bids: int | None = None
    best_offer_available: bool | None = None
    best_offer_accepted: bool | None = None
    shipping_service: str | None = None
    returns_text: str | None = None
    seller_accepts_returns: bool | None = None
    location: str | None = None
    location_country: str | None = None
    epid: str | None = None
    category_id: str | None = Field(default=None, alias="categoryId")
    item_link: str | None = None
    images: list[str] = Field(default_factory=list)
    attributes: list[Attribute] = Field(default_factory=list)
    description_url: str | None = None
    description_text: str | None = None
    seller: Seller | None = None
    feedback: list[Feedback] = Field(default_factory=list)
    sales: list[Sale] = Field(default_factory=list)

    @property
    def is_removed(self) -> bool:
        return self.listing_state == "removed"

    @property
    def specifics(self) -> dict[str, str]:
        """The item specifics as a dict: `item.specifics["Brand"]`."""
        return {attribute.key: attribute.value for attribute in self.attributes}


class SoldListing(_Model):
    """One result of GET /sold, and of the Cards API's /sold."""

    marketplace: str | None = None
    """Where the sale happened, "ebay". On the Cards API's results only."""
    title: str
    sale_price: float
    shipping_price: float | None = None
    currency: str | None = None
    condition: str | None = None
    condition_raw: str | None = None
    grading: Grading | None = None
    """Trading cards and coins whose details are available: `graded`, `grader` and
    `grade`. None on everything else. On `cards.sold()` it is read from the listing page,
    else from the title (`source == "title"`), and is None when neither tells."""
    date_sold: datetime
    buying_format: str | None = None
    bids: int | None = None
    best_offer_available: bool | None = None
    location: str | None = None
    location_country: str | None = None
    """The country the item shipped from, in one spelling per country."""
    item_id: str
    epid: str | None = None
    category_id: str | None = Field(default=None, alias="categoryId")
    item_link: str | None = None
    image_url: str | None = None
    details: Item | None = None
    """The listing's full /item data. Only with `details=True`."""
    listing_state: str | None = None
    """"removed" when eBay has taken the listing down. Only with `details=True`."""


class SoldResponse(APIResponse):
    site: str
    currency: str | None = None
    query: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)
    """The excluded title words, as the API read them."""
    filters: dict[str, Any] = Field(default_factory=dict)
    details: bool = False
    """True when each result carries its `details`."""
    max_pages: int | None = None
    next_cursor: str | None = None
    """Continues this search when it is full (`count` equals `max_pages` x 100): pass it
    back as `cursor=`. None at the end of the data."""
    count: int = 0
    took_ms: int | None = None
    results: list[SoldListing] = Field(default_factory=list)


class Category(_Model):
    category_id: str = Field(alias="categoryId")
    name: str
    group: str | None = None


class CategoriesResponse(APIResponse):
    site: str
    total: int | None = None
    count: int = 0
    categories: list[Category] = Field(default_factory=list)


class CardSet(_Model):
    """A set in the card catalog."""

    id: str
    """The set's id ("base1"): the `set` of `cards.search()`."""
    name: str
    series: str | None = None
    release_date: str | None = Field(default=None, alias="releaseDate")
    """"YYYY-MM-DD"."""
    official: int | None = None
    """Cards in the set as printed on them: the 102 of "4/102"."""
    total: int | None = None
    """Cards in the set counting secret rares past the printed size."""
    cards: int | None = None
    """Cards the catalog holds in the set. On `cards.sets()` rows only."""


class CardVariant(_Model):
    """One printing of a card (holo, reverse, 1st edition) and its product ids elsewhere."""

    variant_id: str | None = Field(default=None, alias="variantId")
    type: str | None = None
    """holo, normal, reverse, ..."""
    subtype: str | None = None
    """unlimited, shadowless, 1999-2000-copyright, ..."""
    stamp: list[str] = Field(default_factory=list)
    """e.g. ["1st-edition"]."""
    tcgplayer: int | None = None
    """The TCGplayer product id."""
    cardmarket: int | None = None
    """The Cardmarket product id."""


class CardLegality(_Model):
    standard: bool = False
    expanded: bool = False


class Card(_Model):
    """One card in the catalog."""

    id: str
    """The card's id ("base1-4"): what `cards.sold()` takes."""
    game: str
    lang: str
    name: str
    number: str
    """The number printed on the card: "4", "SWSH248"."""
    printed_number: str | None = None
    """The number with the set's printed size, "4/102", when both are numbers."""
    set: CardSet
    rarity: str | None = None
    category: str | None = None
    """Pokemon, Trainer or Energy."""
    stage: str | None = None
    hp: int | None = None
    types: list[str] = Field(default_factory=list)
    illustrator: str | None = None
    dex_id: list[int] = Field(default_factory=list)
    image: str | None = None
    """The card's picture, a URL."""
    variants: dict[str, bool] = Field(default_factory=dict)
    """Which printings exist: `{"holo": True, "firstEdition": True, ...}`."""
    variants_detailed: list[CardVariant] = Field(default_factory=list)
    legal: CardLegality | None = None


class CardSearchResponse(APIResponse):
    game: str
    lang: str
    query: dict[str, Any] = Field(default_factory=dict)
    """What the search understood: name, number, set_size, set, set_id."""
    total: int = 0
    """Cards that matched in all; `cards` holds the first 50."""
    count: int = 0
    limit: int | None = None
    took_ms: int | None = None
    cards: list[Card] = Field(default_factory=list)


class CardSetsResponse(APIResponse):
    game: str
    lang: str
    query: dict[str, Any] = Field(default_factory=dict)
    count: int = 0
    took_ms: int | None = None
    sets: list[CardSet] = Field(default_factory=list)


class CardMatch(_Model):
    """How a card was turned into a search: what a title needed to count as the card."""

    name: list[str] = Field(default_factory=list)
    """Every one of these words is in the title: the card's name."""
    number: list[str] | None = None
    """The spellings of its number ("4", "04", "004")."""
    printed_total: str | None = None
    """The set's printed size beside the number ("102" of "4/102")."""
    set: list[str] = Field(default_factory=list)
    """The set's own words, accepted beside the number."""
    set_not: list[str] = Field(default_factory=list)
    """Words that name a related set instead, kept out beside the set's words."""
    attr_number: list[str] = Field(default_factory=list)
    """"Card Number" item specifics accepted on their own."""
    excluded_sets: list[str] = Field(default_factory=list)
    """Sets that reprint the card with its original number, whose words are excluded."""
    number_not: list[str] = Field(default_factory=list)
    """Numbers of other cards of the same name in the set: a title with one is that card."""
    number_as_written: bool = False
    """True when the number is matched as written ("107/107"): a set's last card."""


class CardSoldResponse(APIResponse):
    marketplace: str = "ebay"
    """Where the sales happened."""
    site: str
    currency: str | None = None
    card: Card
    match: CardMatch = Field(default_factory=CardMatch)
    exclude: list[str] = Field(default_factory=list)
    """The title words left out: the reprint sets' words and your `exclude`."""
    filters: dict[str, Any] = Field(default_factory=dict)
    details: bool = False
    max_pages: int | None = None
    next_cursor: str | None = None
    """As on `SoldResponse`: pass it back as `cursor=` for the next pages."""
    count: int = 0
    took_ms: int | None = None
    results: list[SoldListing] = Field(default_factory=list)


class ProductHealth(_Model):
    """How one product answered /health."""

    ok: bool = False
    """The product answered."""
    site: str | None = None
    """eBay: the marketplace reported on."""
    category: str | None = None
    """eBay: the leaf category reported on, when one was asked for."""
    category_name: str | None = None
    last_sale_at: datetime | None = None
    """eBay: when the newest searchable sale happened on eBay."""
    last_sale_seconds_ago: int | None = None
    last_scraped_at: datetime | None = None
    """eBay: when trawl collected that same sale."""
    last_scraped_seconds_ago: int | None = None

    @field_validator(
        "site",
        "category",
        "category_name",
        "last_sale_at",
        "last_sale_seconds_ago",
        "last_scraped_at",
        "last_scraped_seconds_ago",
        mode="wrap",
    )
    @classmethod
    def _lenient(
        cls, value: Any, handler: ValidatorFunctionWrapHandler, info: ValidationInfo
    ) -> Any:
        # A product reporting a field its own way (a numeric category, fractional seconds)
        # must never stop the health report coming back, least of all during an outage.
        # What still does not read is None here.
        if isinstance(value, float) and info.field_name and info.field_name.endswith("_ago"):
            value = int(value)
        elif isinstance(value, int) and not isinstance(value, bool):
            if info.field_name in ("site", "category", "category_name"):
                value = str(value)
        try:
            return handler(value)
        except ValidationError:
            return None


class HealthResponse(APIResponse):
    ok: bool
    """Every product answered. False names the one that did not in `products`."""
    time: datetime | None = None
    """The server's time."""
    products: dict[str, ProductHealth]
    """Each product by its slug: `products["ebay"]`, `products["cards"]`."""
