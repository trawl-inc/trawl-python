from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, datetime, timezone

import httpx
import pytest
import samples

import trawl_api
from trawl_api import (
    APIConnectionError,
    APIResponseValidationError,
    AsyncTrawl,
    AuthenticationError,
    BadRequestError,
    InsufficientCreditsError,
    NotFoundError,
    RateLimitError,
    ServerError,
    Trawl,
    TrawlError,
)

Handler = Callable[[httpx.Request], httpx.Response]


def client_for(handler: Handler, **options) -> Trawl:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return Trawl("sk_test", http_client=http, **options)


def answering(*responses: httpx.Response) -> tuple[Handler, list[httpx.Request]]:
    """A handler that gives each response in turn (the last one repeats)."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return responses[min(len(seen), len(responses)) - 1]

    return handler, seen


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr("trawl_api._client.time.sleep", slept.append)
    return slept


def test_requires_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TRAWL_API_KEY", raising=False)
    with pytest.raises(TrawlError, match="TRAWL_API_KEY"):
        Trawl()


def test_reads_the_key_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRAWL_API_KEY", "sk_env")
    assert Trawl().api_key == "sk_env"


def test_sold_sends_the_documented_request() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client_for(handler).ebay.sold(
        "iphone 13 pro",
        exclude=["case", "cracked"],
        site="EBAY_GB",
        category=9355,
        condition=["new", "used"],
        attr={"Brand": "Apple", "Grade": ["9", "10"]},
        min_price=50,
        max_price=500.5,
        date_from=date(2026, 1, 1),
        date_to=datetime(2026, 6, 30, 12, 0),
        max_pages=5,
        details=True,
    )
    request = seen[0]
    assert request.method == "GET"
    assert request.url.path == "/ebay/v1/sold"
    assert request.url.host == "api.trawl.dev"
    assert request.headers["x-api-key"] == "sk_test"
    assert request.headers["user-agent"] == f"trawl-python/{trawl_api.__version__}"
    assert request.url.params.multi_items() == [
        ("query", "iphone 13 pro"),
        ("exclude", "case,cracked"),
        ("site", "EBAY_GB"),
        ("category", "9355"),
        ("condition", "new,used"),
        ("attr", "Brand:Apple"),
        ("attr", "Grade:9"),
        ("attr", "Grade:10"),
        ("min_price", "50"),
        ("max_price", "500.5"),
        ("date_from", "2026-01-01"),
        ("date_to", "2026-06-30"),
        ("max_pages", "5"),
        ("details", "1"),
    ]


def test_sold_sends_only_what_was_asked() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client_for(handler).ebay.sold("iphone 13 pro")
    assert seen[0].url.params.multi_items() == [("query", "iphone 13 pro")]


def test_sold_reads_the_answer() -> None:
    headers = {
        "X-RateLimit-Limit": "10000",
        "X-RateLimit-Remaining": "9996",
        "X-RateLimit-Reset": "1790000000",
        "X-Credits-Charged": "4",
    }
    handler, _ = answering(httpx.Response(200, json=samples.SOLD, headers=headers))
    sold = client_for(handler).ebay.sold("iphone 13 pro")

    assert sold.count == 385
    assert sold.credits_charged == 4
    assert sold.query == ["iphone", "13", "pro"]
    listing = sold.results[0]
    assert listing.sale_price == 525.0
    assert listing.date_sold == datetime(2026, 7, 18, tzinfo=timezone.utc)
    assert listing.category_id == "9355"
    assert listing.bids is None
    assert listing.details is None

    assert sold.rate_limit is not None
    assert sold.rate_limit.limit == 10000
    assert sold.rate_limit.remaining == 9996
    assert sold.rate_limit.reset == datetime.fromtimestamp(1790000000, tz=timezone.utc)


def test_sold_with_details_nests_the_item() -> None:
    row = {**samples.SOLD["results"][0], "details": samples.ITEM}
    removed = {
        **samples.SOLD["results"][0],
        "details": samples.REMOVED_ITEM,
        "listing_state": "removed",
    }
    body = {**samples.SOLD, "results": [row, removed]}
    handler, _ = answering(httpx.Response(200, json=body))
    sold = client_for(handler).ebay.sold("iphone 13 pro", details=True)

    details = sold.results[0].details
    assert details is not None
    assert details.specifics["Storage Capacity"] == "256 GB"
    assert sold.results[1].listing_state == "removed"
    assert sold.results[1].details is not None
    assert sold.results[1].details.is_removed


def test_fields_added_later_are_kept() -> None:
    row = {**samples.SOLD["results"][0], "new_field": "x"}
    body = {**samples.SOLD, "results": [row], "another": 1}
    handler, _ = answering(httpx.Response(200, json=body))
    sold = client_for(handler).ebay.sold("iphone 13 pro")
    assert sold.model_extra == {"another": 1}
    assert sold.results[0].model_extra == {"new_field": "x"}


def test_item() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.ITEM))
    item = client_for(handler).ebay.item(256637082114, site="EBAY_US")

    assert seen[0].url.path == "/ebay/v1/item"
    assert seen[0].url.params.multi_items() == [("item_id", "256637082114"), ("site", "EBAY_US")]
    assert item.title == "Apple iPhone 13 Pro 256GB Graphite Unlocked"
    assert item.sold_at == datetime(2026, 7, 18, 21, 14, tzinfo=timezone.utc)
    assert item.seller is not None and item.seller.feedback_percent == 99.6
    assert item.specifics == {
        "Brand": "Apple",
        "Model": "Apple iPhone 13 Pro",
        "Storage Capacity": "256 GB",
        "Network": "Unlocked",
    }
    assert item.sales[0].sale_price == 525.0
    assert len(item.images) == 2
    assert not item.is_removed
    assert item.credits_charged == 1


def test_a_removed_item_is_an_answer() -> None:
    handler, _ = answering(httpx.Response(200, json=samples.REMOVED_ITEM))
    item = client_for(handler).ebay.item("256637082114")
    assert item.is_removed
    assert item.title is None
    assert item.credits_charged == 0


def test_categories() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.CATEGORIES))
    found = client_for(handler).ebay.categories("trading cards", site="EBAY_GB")

    assert seen[0].url.path == "/ebay/v1/categories"
    assert seen[0].url.params.multi_items() == [("query", "trading cards"), ("site", "EBAY_GB")]
    assert found.total == 38
    assert [c.category_id for c in found.categories] == ["261328", "183050"]
    assert found.categories[0].group == "Sports Mem, Cards & Fan Shop"


@pytest.mark.parametrize(
    ("status", "error"),
    [(400, BadRequestError), (403, AuthenticationError), (404, NotFoundError)],
)
def test_client_errors_are_raised_at_once(status: int, error: type[Exception]) -> None:
    message = "min_price must be <= max_price"
    handler, seen = answering(httpx.Response(status, json={"error": message}))
    with pytest.raises(error) as raised:
        client_for(handler).ebay.sold("iphone")
    assert str(raised.value) == message
    assert raised.value.status_code == status  # type: ignore[attr-defined]
    assert len(seen) == 1


def test_spent_credits_are_not_retried() -> None:
    handler, seen = answering(httpx.Response(429, json={"error": "monthly limit reached"}))
    with pytest.raises(InsufficientCreditsError, match="monthly limit reached"):
        client_for(handler).ebay.sold("iphone")
    assert len(seen) == 1


def test_a_rate_limit_waits_and_retries(no_sleep: list[float]) -> None:
    limited = httpx.Response(429, json={"error": "rate limit"}, headers={"Retry-After": "1"})
    handler, seen = answering(limited, httpx.Response(200, json=samples.SOLD))
    sold = client_for(handler).ebay.sold("iphone")
    assert sold.count == 385
    assert len(seen) == 2
    assert len(no_sleep) == 1 and 1.0 <= no_sleep[0] <= 1.25


def test_a_rate_limit_that_outlasts_the_retries_is_raised() -> None:
    limited = httpx.Response(429, json={"error": "rate limit"}, headers={"Retry-After": "1"})
    handler, seen = answering(limited)
    with pytest.raises(RateLimitError) as raised:
        client_for(handler, max_retries=1).ebay.sold("iphone")
    assert raised.value.retry_after == 1.0
    assert len(seen) == 2


def test_server_errors_are_retried_then_raised() -> None:
    handler, seen = answering(httpx.Response(503, json={"error": "search unavailable"}))
    with pytest.raises(ServerError, match="search unavailable"):
        client_for(handler).ebay.sold("iphone")
    assert len(seen) == 3


def test_max_retries_zero_asks_once() -> None:
    handler, seen = answering(httpx.Response(503, text="bad gateway"))
    with pytest.raises(ServerError, match="bad gateway"):
        client_for(handler, max_retries=0).ebay.sold("iphone")
    assert len(seen) == 1


def test_connection_errors_are_retried_then_raised() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(APIConnectionError):
        client_for(handler).ebay.sold("iphone")
    assert calls == 3


def test_an_unreadable_answer_says_so() -> None:
    handler, _ = answering(httpx.Response(200, json={"results": "nope"}))
    with pytest.raises(APIResponseValidationError, match="SoldResponse"):
        client_for(handler).ebay.sold("iphone")


def test_base_url_can_be_changed() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client_for(handler, base_url="http://localhost:8787/").ebay.sold("iphone")
    assert str(seen[0].url).startswith("http://localhost:8787/ebay/v1/sold?")


def test_async_client() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))

    async def run():
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with AsyncTrawl("sk_test", http_client=http) as client:
            sold = await client.ebay.sold("iphone 13 pro", condition="used")
            return sold

    sold = asyncio.run(run())
    assert sold.results[0].item_id == "256637082114"
    assert seen[0].url.params.multi_items() == [("query", "iphone 13 pro"), ("condition", "used")]


def test_sold_a_category_alone_is_a_search() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    client.ebay.sold(None, category=9355, date_from="2026-10-01")
    client.ebay.sold(category="9355")
    assert seen[0].url.params.multi_items() == [("category", "9355"), ("date_from", "2026-10-01")]
    assert seen[1].url.params.multi_items() == [("category", "9355")]


def test_sold_walks_on_with_the_cursor() -> None:
    full = {**samples.SOLD, "max_pages": 1, "count": 100, "next_cursor": "c_abc"}
    handler, seen = answering(
        httpx.Response(200, json=full), httpx.Response(200, json=samples.SOLD)
    )
    client = client_for(handler)
    first = client.ebay.sold("iphone 13 pro", max_pages=1)
    assert first.next_cursor == "c_abc"
    nxt = client.ebay.sold("iphone 13 pro", max_pages=1, cursor=first.next_cursor)
    assert seen[1].url.params.multi_items() == [
        ("query", "iphone 13 pro"),
        ("max_pages", "1"),
        ("cursor", "c_abc"),
    ]
    assert nxt.next_cursor is None
    # None, the value that ends a walk, sends nothing.
    client.ebay.sold("iphone 13 pro", cursor=None)
    assert seen[2].url.params.multi_items() == [("query", "iphone 13 pro")]


def test_sold_sends_the_grading_filters() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    client.ebay.sold("charizard", grader=["PSA", "CGC"], grade=[9.5, 10], graded=True)
    client.ebay.sold("charizard", grader="PSA", grade="Authentic")
    client.ebay.sold("charizard", graded=False)
    client.ebay.sold("charizard", grader=[], grade="")
    assert seen[0].url.params.multi_items() == [
        ("query", "charizard"),
        ("grader", "PSA,CGC"),
        ("grade", "9.5,10"),
        ("graded", "1"),
    ]
    assert seen[1].url.params.multi_items() == [
        ("query", "charizard"),
        ("grader", "PSA"),
        ("grade", "Authentic"),
    ]
    # False is a value: raw cards only. Leaving it out would ask for every card.
    assert seen[2].url.params.multi_items() == [("query", "charizard"), ("graded", "0")]
    assert seen[3].url.params.multi_items() == [("query", "charizard")]


def test_sold_reads_grading_and_the_country() -> None:
    body = {**samples.SOLD, "results": [samples.GRADED_LISTING]}
    handler, _ = answering(httpx.Response(200, json=body))
    listing = client_for(handler).ebay.sold("charizard").results[0]
    assert listing.grading is not None
    assert (listing.grading.graded, listing.grading.grader, listing.grading.grade) == (
        True,
        "PSA",
        "10",
    )
    assert listing.location_country == "United States"


def test_item_reads_the_list_price_and_the_grader() -> None:
    slab = {
        **samples.ITEM,
        "list_price": 7500,
        "grading": {
            "graded": True,
            "grader": "PSA",
            "grader_name": "Professional Sports Authenticator",
            "grade": "10",
            "condition": None,
        },
    }
    handler, _ = answering(httpx.Response(200, json=slab))
    item = client_for(handler).ebay.item("336871149630")
    assert item.list_price == 7500
    assert item.grading is not None
    assert item.grading.grader_name == "Professional Sports Authenticator"


def test_cards_search() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.CARD_SEARCH))
    found = client_for(handler).cards.search(
        "charizard 4/102", set="base1", number=4, game="pokemon", lang="en"
    )
    assert seen[0].url.path == "/cards/v1/search"
    assert seen[0].url.params.multi_items() == [
        ("query", "charizard 4/102"),
        ("set", "base1"),
        ("number", "4"),
        ("game", "pokemon"),
        ("lang", "en"),
    ]
    assert found.total == 1
    card = found.cards[0]
    assert card.id == "base1-4"
    assert card.printed_number == "4/102"
    assert card.set.official == 102
    assert card.set.release_date == "1999-01-09"
    assert card.variants_detailed[1].stamp == ["1st-edition"]
    assert card.variants_detailed[1].variant_id == "mtltux8qtgdu4exu903oasum21juxbvx6lx"
    assert card.legal is not None and card.legal.standard is False
    assert found.credits_charged == 1


def test_cards_search_by_id_alone() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.CARD_SEARCH))
    client_for(handler).cards.search(id="base1-4")
    assert seen[0].url.params.multi_items() == [("id", "base1-4")]


def test_cards_sets() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.CARD_SETS))
    client = client_for(handler)
    sets = client.cards.sets()
    client.cards.sets("base")
    client.cards.sets(lang="en")
    assert seen[0].url.path == "/cards/v1/sets"
    assert seen[0].url.params.multi_items() == []
    assert seen[1].url.params.multi_items() == [("query", "base")]
    assert seen[2].url.params.multi_items() == [("lang", "en")]
    assert [(s.id, s.cards) for s in sets.sets] == [("base4", 130), ("base1", 102)]


def test_cards_sold_sends_the_documented_request() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.CARD_SOLD))
    client_for(handler).cards.sold(
        "base1-4",
        site="EBAY_US",
        lang="en",
        exclude=["lot", "proxy"],
        condition="used",
        attr={"Features": "1st Edition"},
        grader="PSA",
        grade=10,
        graded=True,
        min_price=50,
        max_price=5000,
        date_from="2026-10-01",
        date_to=date(2026, 11, 9),
        max_pages=2,
        details=True,
        cursor="c_abc",
    )
    assert seen[0].url.path == "/cards/v1/sold"
    assert seen[0].url.params.multi_items() == [
        ("card", "base1-4"),
        ("site", "EBAY_US"),
        ("lang", "en"),
        ("exclude", "lot,proxy"),
        ("condition", "used"),
        ("attr", "Features:1st Edition"),
        ("grader", "PSA"),
        ("grade", "10"),
        ("graded", "1"),
        ("min_price", "50"),
        ("max_price", "5000"),
        ("date_from", "2026-10-01"),
        ("date_to", "2026-11-09"),
        ("max_pages", "2"),
        ("details", "1"),
        ("cursor", "c_abc"),
    ]


def test_cards_sold_reads_the_answer() -> None:
    handler, _ = answering(httpx.Response(200, json=samples.CARD_SOLD))
    sales = client_for(handler).cards.sold("base1-4", grader="PSA", grade="10")
    assert sales.marketplace == "ebay"
    assert sales.card.name == "Charizard"
    assert sales.match.printed_total == "102"
    assert sales.next_cursor is None
    sale = sales.results[0]
    assert sale.marketplace == "ebay"
    assert sale.grading is not None and sale.grading.grade == "10"
    assert sale.grading.source == "title"
    assert sales.match.number_not == []
    assert sales.match.number_as_written is False
    assert sales.match.excluded_sets == ["30th-c", "cel25cc"]


def test_cards_sold_reads_a_result_whose_grading_nothing_tells() -> None:
    row = {**samples.CARD_SOLD["results"][0], "grading": None}
    untold = {**samples.CARD_SOLD, "results": [row]}
    handler, _ = answering(httpx.Response(200, json=untold))
    sales = client_for(handler).cards.sold("base1-4")
    assert sales.results[0].grading is None


def test_cards_sold_a_card_the_catalog_lacks_is_not_found() -> None:
    message = 'card "nope-1" is not in the pokemon/en catalog'
    handler, seen = answering(httpx.Response(404, json={"error": message}))
    with pytest.raises(NotFoundError, match="nope-1"):
        client_for(handler).cards.sold("nope-1")
    assert len(seen) == 1


def test_health() -> None:
    headers = {"x-credits-charged": "0", "x-ratelimit-remaining": "9996"}
    handler, seen = answering(httpx.Response(200, json=samples.HEALTH, headers=headers))
    health = client_for(handler).health(site="EBAY_US", category=183454)
    assert seen[0].url.path == "/health"
    assert seen[0].url.params.multi_items() == [("site", "EBAY_US"), ("category", "183454")]
    assert health.ok is True
    assert health.products["ebay"].last_sale_seconds_ago == 457
    assert health.products["ebay"].last_sale_at == datetime(2026, 11, 6, 0, 54, tzinfo=timezone.utc)
    assert health.products["cards"].ok is True
    assert health.credits_charged == 0
    assert health.rate_limit is not None and health.rate_limit.remaining == 9996


def test_health_sends_nothing_it_was_not_given() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.HEALTH))
    client_for(handler).health()
    assert seen[0].url.params.multi_items() == []


def test_health_a_product_that_is_down_is_an_answer_at_once(no_sleep: list[float]) -> None:
    handler, seen = answering(httpx.Response(503, json=samples.HEALTH_DOWN))
    health = client_for(handler).health()
    assert health.ok is False
    assert health.products["ebay"].ok is False
    assert len(seen) == 1
    assert no_sleep == []


def test_health_a_503_that_is_not_an_answer_is_a_retried_error() -> None:
    handler, seen = answering(httpx.Response(503, json={"error": "account backend unavailable"}))
    with pytest.raises(ServerError):
        client_for(handler).health()
    assert len(seen) == 3


def test_health_an_unknown_parameter_is_a_bad_request() -> None:
    message = 'unknown parameter "Category" — /health takes site, category'
    handler, _ = answering(httpx.Response(400, json={"error": message}))
    with pytest.raises(BadRequestError):
        client_for(handler).health()


def test_async_cards_and_health() -> None:
    handler, seen = answering(
        httpx.Response(200, json=samples.CARD_SEARCH),
        httpx.Response(200, json=samples.CARD_SETS),
        httpx.Response(200, json=samples.CARD_SOLD),
        httpx.Response(503, json=samples.HEALTH_DOWN),
    )

    async def run():
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with AsyncTrawl("sk_test", http_client=http) as client:
            found = await client.cards.search("charizard 4/102")
            sets = await client.cards.sets("base")
            sales = await client.cards.sold(found.cards[0].id, grader="PSA", grade=10)
            health = await client.health()
            return found, sets, sales, health

    found, sets, sales, health = asyncio.run(run())
    assert found.cards[0].id == "base1-4"
    assert sets.count == 2
    assert sales.results[0].grading is not None
    assert health.ok is False
    assert [r.url.path for r in seen] == [
        "/cards/v1/search",
        "/cards/v1/sets",
        "/cards/v1/sold",
        "/health",
    ]
    assert seen[2].url.params.multi_items() == [
        ("card", "base1-4"),
        ("grader", "PSA"),
        ("grade", "10"),
    ]


# Edge cases from the pre-release audit: each was a wrong request, a misleading error, a
# key sent where it should not go, or credits spent for nothing.


class _CutOff(httpx.SyncByteStream, httpx.AsyncByteStream):
    """A body that drops after its first bytes, the way a reset connection does."""

    def __iter__(self):
        yield b'{"results": [{"title": "a'
        raise httpx.ReadError("connection reset")

    async def __aiter__(self):
        yield b'{"results": [{"title": "a'
        raise httpx.ReadError("connection reset")


def test_an_answer_cut_off_mid_body_is_not_retried() -> None:
    handler, seen = answering(httpx.Response(200, stream=_CutOff()))
    with pytest.raises(APIConnectionError, match="not retried"):
        client_for(handler).ebay.sold("iphone", max_pages=20)
    assert len(seen) == 1


def test_an_answer_cut_off_mid_body_is_not_retried_async() -> None:
    handler, seen = answering(httpx.Response(200, stream=_CutOff()))

    async def run():
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with AsyncTrawl("sk_test", http_client=http) as client:
            await client.ebay.sold("iphone", max_pages=20)

    with pytest.raises(APIConnectionError):
        asyncio.run(run())
    assert len(seen) == 1


def test_a_redirect_is_not_followed_even_by_a_client_that_follows() -> None:
    moved = httpx.Response(307, headers={"location": "https://elsewhere.example/x"})
    handler, seen = answering(moved, httpx.Response(200, json=samples.SOLD))
    http = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    with pytest.raises(trawl_api.APIStatusError, match="elsewhere.example"):
        Trawl("sk_test", http_client=http).ebay.sold("iphone")
    assert len(seen) == 1


def test_a_key_is_trimmed_and_a_malformed_one_refused_without_echo() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    http = httpx.Client(transport=httpx.MockTransport(handler))
    Trawl(" sk_test\n", http_client=http).ebay.sold("x")
    assert seen[0].headers["x-api-key"] == "sk_test"
    for bad in ["sk_te\nst_SECRET", "sk_tést_SECRET", "sk test_SECRET"]:
        with pytest.raises(TrawlError) as caught:
            Trawl(bad)
        assert "SECRET" not in str(caught.value)


@pytest.mark.parametrize("max_retries", [float("nan"), -1, 1.5, True])
def test_max_retries_must_be_a_whole_number(max_retries) -> None:
    with pytest.raises(TrawlError):
        Trawl("sk_test", max_retries=max_retries)


def test_details_given_as_a_string_is_read_for_what_it_says() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    for details in ["0", "false", "", "1", "true"]:
        client.ebay.sold("x", details=details)  # type: ignore[arg-type]
    assert [r.url.params.get("details") for r in seen] == [None, None, None, "1", "1"]


def test_specifics_may_be_numbers() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client_for(handler).ebay.sold("x", attr={"Grade": 10, "Year": [1999, 2000]})
    assert seen[0].url.params.multi_items() == [
        ("query", "x"),
        ("attr", "Grade:10"),
        ("attr", "Year:1999"),
        ("attr", "Year:2000"),
    ]


@pytest.mark.parametrize(
    ("body", "is_answer"),
    [
        (samples.HEALTH_DOWN, True),
        ({"ok": False, "products": {"ebay": {"ok": False}}}, True),  # no time
        (
            {
                **samples.HEALTH_DOWN,
                "products": {"ebay": {"ok": False, "last_sale_seconds_ago": 1.5}},
            },
            True,
        ),
        ({**samples.HEALTH_DOWN, "products": {"soon": {"ok": True, "category": 9355}}}, True),
        ({**samples.HEALTH_DOWN, "products": {"soon": {"last_sale_at": "not a time"}}}, True),
        ({**samples.HEALTH_DOWN, "products": []}, False),
        ({"ok": False, "time": samples.HEALTH_DOWN["time"]}, False),
        ({"error": "account backend unavailable"}, False),
    ],
)
def test_a_503_is_a_health_answer_by_one_rule(body: dict, is_answer: bool) -> None:
    handler, seen = answering(httpx.Response(503, json=body))
    client = client_for(handler, max_retries=0)
    if is_answer:
        assert client.health().ok is False or body is samples.HEALTH_DOWN
    else:
        with pytest.raises(ServerError):
            client.health()
    assert len(seen) == 1


# ── 0.3.0 ────────────────────────────────────────────────────────────────────


def test_sold_sends_seller_and_exclude_seller_the_way_the_api_reads_them() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    client.ebay.sold(
        "charizard",
        category=183454,
        seller=[" Foo ", "bar,BAZ", "foo", ""],
        exclude_seller="Spam_Shop, other",
        condition="used",
    )
    # one seller, or a category alone with sellers
    client.ebay.sold("charizard", seller="Card_Shop-99")
    client.ebay.sold(None, category=183454, exclude_seller=["spam"])
    assert [r.url.params.multi_items() for r in seen] == [
        [
            ("query", "charizard"),
            ("category", "183454"),
            ("seller", "foo,bar,baz"),
            ("exclude_seller", "spam_shop,other"),
            ("condition", "used"),
        ],
        [("query", "charizard"), ("seller", "card_shop-99")],
        [("category", "183454"), ("exclude_seller", "spam")],
    ]


@pytest.mark.parametrize("seller", [None, "", " , ", []])
def test_an_empty_seller_list_sends_nothing(seller) -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client_for(handler).ebay.sold("x", seller=seller, exclude_seller=seller)
    assert seen[0].url.params.multi_items() == [("query", "x")]


def test_at_most_10_sellers_a_list_counted_as_the_api_counts_them() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    names = [f"seller{i}" for i in range(12)]
    client.ebay.sold("x", seller=names[:10])
    assert seen[0].url.params["seller"] == ",".join(names[:10])
    # eleven spellings of ten names are ten names
    client.ebay.sold("x", seller=[*names[:10], "SELLER3", " seller9 "])
    assert len(seen) == 2
    with pytest.raises(TrawlError, match=r"^seller has too many sellers \(11\) — the limit is 10$"):
        client.ebay.sold("x", seller=names[:11])
    with pytest.raises(
        TrawlError, match=r"^exclude_seller has too many sellers \(12\) — the limit"
    ):
        client.ebay.sold("x", exclude_seller=",".join(names))
    assert len(seen) == 2


@pytest.mark.parametrize(
    ("query", "options", "message"),
    [
        ("x", {"seller": "two words"}, r'seller "two words" is not an eBay username'),
        ("x", {"exclude_seller": "a" * 65}, r'exclude_seller "a{65}" is not an eBay username'),
        (
            "x",
            {"seller": "foo,bar", "exclude_seller": "BAR"},
            r"exclude_seller overlaps seller: bar",
        ),
        (None, {"exclude_seller": "foo"}, r"a query or a category is still required"),
        ("", {"exclude_seller": "foo", "category": ""}, r"a query or a category is still required"),
        (
            None,
            {"exclude_seller": "foo", "category": None},
            r"a query or a category is still required",
        ),
    ],
)
def test_a_seller_list_the_api_would_refuse_is_refused_before_it_is_sent(
    query, options, message
) -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    with pytest.raises(TrawlError, match=message):
        client.ebay.sold(query, **options)
    assert seen == []


def test_a_64_character_seller_is_a_username() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client_for(handler).ebay.sold("x", seller="a" * 64)
    assert seen[0].url.params["seller"] == "a" * 64


def test_async_sold_takes_and_checks_the_seller_filters() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))

    async def run():
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with AsyncTrawl("sk_test", http_client=http) as client:
            await client.ebay.sold("x", seller="Foo", exclude_seller=["bar"])
            with pytest.raises(TrawlError, match="too many sellers"):
                await client.ebay.sold("x", seller=[f"s{i}" for i in range(11)])

    asyncio.run(run())
    assert [r.url.params.multi_items() for r in seen] == [
        [("query", "x"), ("seller", "foo"), ("exclude_seller", "bar")]
    ]


def test_the_cards_api_takes_no_seller_filter() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.CARD_SOLD))
    client = client_for(handler)
    with pytest.raises(TypeError, match="seller"):
        client.cards.sold("base1-4", seller="foo")  # type: ignore[call-arg]
    assert seen == []


# Typed, so the type checker holds Site to them as well.
NEW_SITES: tuple[trawl_api.Site, ...] = ("EBAY_FR", "EBAY_DE", "EBAY_ES")


@pytest.mark.parametrize("site", NEW_SITES)
def test_france_germany_and_spain_are_marketplaces(site: trawl_api.Site) -> None:
    handler, seen = answering(
        httpx.Response(200, json=samples.SOLD),
        httpx.Response(200, json=samples.ITEM),
        httpx.Response(200, json=samples.CATEGORIES),
        httpx.Response(200, json=samples.CARD_SOLD),
        httpx.Response(200, json=samples.HEALTH),
    )
    client = client_for(handler)
    client.ebay.sold("x", site=site)
    client.ebay.item("123", site=site)
    client.ebay.categories("lego", site=site)
    client.cards.sold("base1-4", site=site)
    client.health(site=site)
    assert [r.url.params.get("site") for r in seen] == [site] * 5


def test_a_none_category_is_not_sent() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client_for(handler).ebay.sold("x", category=None)
    assert seen[0].url.params.multi_items() == [("query", "x")]


def test_item_specifics_may_be_numbers_by_type_as_well() -> None:
    attr: trawl_api.AttrFilter = {
        "Grade": 10,
        "Year": [1999, "2000"],
        "Brand": "Topps",
        "Size": 9.5,
    }
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client_for(handler).ebay.sold("x", attr=attr)
    assert seen[0].url.params.multi_items() == [
        ("query", "x"),
        ("attr", "Grade:10"),
        ("attr", "Year:1999"),
        ("attr", "Year:2000"),
        ("attr", "Brand:Topps"),
        ("attr", "Size:9.5"),
    ]


# ── 0.3.1 ────────────────────────────────────────────────────────────────────


def test_a_seller_alone_is_a_search_without_a_query_or_category() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    client.ebay.sold(None, seller="CardShop_UK")
    client.ebay.sold(seller="CardShop_UK")
    client.ebay.sold(
        None,
        seller=[" Foo ", "bar,BAZ", "foo", ""],
        date_from="2026-10-01",
    )
    client.ebay.sold(None, seller="foo", exclude_seller="bar", category=None)
    client.ebay.sold("", seller="CardShop_UK")
    assert [r.url.params.multi_items() for r in seen] == [
        [("seller", "cardshop_uk")],
        [("seller", "cardshop_uk")],
        [("seller", "foo,bar,baz"), ("date_from", "2026-10-01")],
        [("seller", "foo"), ("exclude_seller", "bar")],
        [("seller", "cardshop_uk")],
    ]


def test_async_sold_allows_seller_only_and_still_refuses_exclude_seller_only() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    expected = "seller and exclude_seller narrow a search: a query or a category is still required"

    async def run():
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with AsyncTrawl("sk_test", http_client=http) as client:
            await client.ebay.sold(seller=["CardShop_UK", "pokevault"])
            with pytest.raises(TrawlError) as exc_info:
                await client.ebay.sold(exclude_seller="spam")
            assert type(exc_info.value) is TrawlError
            assert str(exc_info.value) == expected

    asyncio.run(run())
    assert [r.url.params.multi_items() for r in seen] == [[("seller", "cardshop_uk,pokevault")]]


def test_seller_only_still_enforces_seller_validation_before_sending() -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    names = [f"seller{i}" for i in range(11)]
    with pytest.raises(TrawlError, match=r"^seller has too many sellers \(11\) — the limit is 10$"):
        client.ebay.sold(None, seller=names)
    with pytest.raises(TrawlError, match=r'seller "two words" is not an eBay username'):
        client.ebay.sold(None, seller="two words")
    with pytest.raises(TrawlError, match=r'seller "a{65}" is not an eBay username'):
        client.ebay.sold(None, seller="a" * 65)
    with pytest.raises(TrawlError, match=r"exclude_seller overlaps seller: foo"):
        client.ebay.sold(None, seller="foo", exclude_seller="FOO")
    assert seen == []


@pytest.mark.parametrize(
    ("exclude_seller", "expected"),
    [
        (
            "two words",
            'exclude_seller "two words" is not an eBay username — a username has no spaces '
            "and at most 64 characters",
        ),
        (
            "a" * 65,
            f'exclude_seller "{"a" * 65}" is not an eBay username — a username has no spaces '
            "and at most 64 characters",
        ),
        (
            [f"ex{i}" for i in range(11)],
            "exclude_seller has too many sellers (11) — the limit is 10",
        ),
        (
            ",".join(f"ex{i}" for i in range(12)),
            "exclude_seller has too many sellers (12) — the limit is 10",
        ),
    ],
)
def test_seller_only_with_invalid_exclude_seller_raises_same_error_as_query(
    exclude_seller: str | list[str], expected: str
) -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    with pytest.raises(TrawlError) as with_query:
        client.ebay.sold("x", seller="foo", exclude_seller=exclude_seller)
    with pytest.raises(TrawlError) as seller_only_none:
        client.ebay.sold(None, seller="foo", exclude_seller=exclude_seller)
    with pytest.raises(TrawlError) as seller_only_omitted:
        client.ebay.sold(seller="foo", exclude_seller=exclude_seller)
    for exc_info in (with_query, seller_only_none, seller_only_omitted):
        assert type(exc_info.value) is TrawlError
        assert str(exc_info.value) == expected
    assert str(seller_only_none.value) == str(with_query.value)
    assert str(seller_only_omitted.value) == str(with_query.value)
    assert seen == []


@pytest.mark.parametrize(
    ("exclude_seller", "expected"),
    [
        (
            "two words",
            'exclude_seller "two words" is not an eBay username — a username has no spaces '
            "and at most 64 characters",
        ),
        (
            "a" * 65,
            f'exclude_seller "{"a" * 65}" is not an eBay username — a username has no spaces '
            "and at most 64 characters",
        ),
        (
            [f"ex{i}" for i in range(11)],
            "exclude_seller has too many sellers (11) — the limit is 10",
        ),
        (
            ",".join(f"ex{i}" for i in range(12)),
            "exclude_seller has too many sellers (12) — the limit is 10",
        ),
    ],
)
def test_async_seller_only_with_invalid_exclude_seller_raises_same_error_as_query(
    exclude_seller: str | list[str], expected: str
) -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))

    async def run() -> None:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with AsyncTrawl("sk_test", http_client=http) as client:
            with pytest.raises(TrawlError) as with_query:
                await client.ebay.sold("x", seller="foo", exclude_seller=exclude_seller)
            with pytest.raises(TrawlError) as seller_only_none:
                await client.ebay.sold(None, seller="foo", exclude_seller=exclude_seller)
            with pytest.raises(TrawlError) as seller_only_omitted:
                await client.ebay.sold(seller="foo", exclude_seller=exclude_seller)
            for exc_info in (with_query, seller_only_none, seller_only_omitted):
                assert type(exc_info.value) is TrawlError
                assert str(exc_info.value) == expected
            assert str(seller_only_none.value) == str(with_query.value)
            assert str(seller_only_omitted.value) == str(with_query.value)

    asyncio.run(run())
    assert seen == []


@pytest.mark.parametrize(
    ("query", "options"),
    [
        (None, {"exclude_seller": "two words"}),
        (None, {"exclude_seller": "a" * 65}),
        (None, {"exclude_seller": [f"ex{i}" for i in range(11)]}),
        (None, {"seller": "", "exclude_seller": "two words"}),
        (None, {"seller": " , ", "exclude_seller": "a" * 65}),
        ("", {"exclude_seller": "two words", "category": ""}),
    ],
)
def test_exclude_seller_alone_with_invalid_syntax_hits_missing_search_first(query, options) -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    expected = "seller and exclude_seller narrow a search: a query or a category is still required"
    with pytest.raises(TrawlError) as exc_info:
        client.ebay.sold(query, **options)
    assert type(exc_info.value) is TrawlError
    assert str(exc_info.value) == expected
    assert seen == []


@pytest.mark.parametrize(
    ("query", "options"),
    [
        (None, {"exclude_seller": "two words"}),
        (None, {"exclude_seller": "a" * 65}),
        (None, {"exclude_seller": [f"ex{i}" for i in range(11)]}),
        (None, {"seller": "", "exclude_seller": "two words"}),
        (None, {"seller": " , ", "exclude_seller": "a" * 65}),
        ("", {"exclude_seller": "two words", "category": ""}),
    ],
)
def test_async_exclude_seller_alone_with_invalid_syntax_hits_missing_search_first(
    query, options
) -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    expected = "seller and exclude_seller narrow a search: a query or a category is still required"

    async def run() -> None:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with AsyncTrawl("sk_test", http_client=http) as client:
            with pytest.raises(TrawlError) as exc_info:
                await client.ebay.sold(query, **options)
            assert type(exc_info.value) is TrawlError
            assert str(exc_info.value) == expected

    asyncio.run(run())
    assert seen == []


@pytest.mark.parametrize(
    ("query", "options"),
    [
        (None, {"exclude_seller": "foo"}),
        (None, {"seller": "", "exclude_seller": "foo"}),
        (None, {"seller": " , ", "exclude_seller": "foo"}),
        (None, {"seller": [], "exclude_seller": "foo"}),
        ("", {"exclude_seller": "foo", "category": ""}),
        (None, {"exclude_seller": "foo", "category": None}),
    ],
)
def test_exclude_seller_alone_still_raises_identical_trawl_error(query, options) -> None:
    handler, seen = answering(httpx.Response(200, json=samples.SOLD))
    client = client_for(handler)
    expected = "seller and exclude_seller narrow a search: a query or a category is still required"
    with pytest.raises(TrawlError) as exc_info:
        client.ebay.sold(query, **options)
    assert type(exc_info.value) is TrawlError
    assert str(exc_info.value) == expected
    assert seen == []


@pytest.mark.parametrize(
    ("query", "options"),
    [
        (None, {}),
        (None, {"seller": ""}),
        (None, {"seller": " , "}),
        (None, {"seller": []}),
        (None, {"seller": None}),
    ],
)
def test_nothing_set_sends_no_seller_and_raises_on_api_400(query, options) -> None:
    message = "query or category is required"
    handler, seen = answering(httpx.Response(400, json={"error": message}))
    client = client_for(handler)
    with pytest.raises(BadRequestError) as exc_info:
        client.ebay.sold(query, **options)
    assert isinstance(exc_info.value, TrawlError)
    assert exc_info.value.status_code == 400
    assert str(exc_info.value) == message
    assert len(seen) == 1
    assert seen[0].url.params.multi_items() == []
