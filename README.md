# trawl-api: Python eBay scraper API for sold listings and prices

[![PyPI](https://img.shields.io/pypi/v/trawl-api)](https://pypi.org/project/trawl-api/)
[![Python](https://img.shields.io/pypi/pyversions/trawl-api)](https://pypi.org/project/trawl-api/)

The official Python client for [trawl](https://trawl.dev), an
[eBay sold items API](https://trawl.dev/apis/ebay). Search half a billion completed eBay
sales on the US and UK marketplaces and get each one back as typed Python objects: final
price, sale date, condition, shipping, seller, item specifics, images and description. One
API key, no proxies, no HTML parsing, no browser to run. Trading cards have their own
catalog: find a card, then read its sales by grade.

```bash
pip install trawl-api
```

Requires Python 3.10 or newer. [Create a free account](https://trawl.dev/signup) to get an
API key; the free plan needs no card.

## Quickstart

```python
from trawl_api import Trawl

client = Trawl()  # reads the TRAWL_API_KEY environment variable

sold = client.ebay.sold("iphone 15 pro 256gb", condition="used")

for listing in sold.results[:5]:
    print(listing.date_sold.date(), listing.sale_price, listing.title)

print(f"{sold.count} results, {sold.credits_charged} credit(s) charged")
```

The key can also be passed directly: `Trawl(api_key="sk_live_...")`. Keep it on your server
and out of source control.

Coming from eBay's Finding API? The
[findCompletedItems alternative](https://trawl.dev/guides/findcompleteditems-alternative)
maps the old call onto `GET /sold` field by field.

Already on Apify? The same search runs there as the
[eBay Sold Listings API Actor](https://apify.com/trawl/ebay-sold-listings-api), pay per
sold listing, with no trawl account.

## What you can ask

| Method | Answers | Costs |
|---|---|---|
| `client.ebay.sold(query, ...)` | Sold listings matching a query, newest first, up to 2,000 in one response | 1 credit per page of 100 results (2 with `details=True`); free when nothing matches |
| `client.ebay.item(item_id)` | One sold listing in full: specifics, seller, every image, description, recorded sales | 1 credit |
| `client.ebay.categories(query)` | eBay categories by name or id, for the `category` filter | 1 credit; free when nothing matches |
| `client.cards.search(query, ...)` | Trading cards in the catalog by name, number or set, each with its id | 1 credit; free when nothing matches |
| `client.cards.sets(query)` | The catalog's sets, newest first | 1 credit; free when nothing matches |
| `client.cards.sold(card, ...)` | One card's sold listings, with every `sold()` filter | 1 credit per page of 100 results (2 with `details=True`); free when nothing matches |
| `client.health()` | Whether the API is up, and how current its data is | free |

The full parameter and field reference is at [trawl.dev/docs](https://trawl.dev/docs).

## Tutorials

Each of these is a complete script in
[`examples/`](https://github.com/trawl-inc/trawl-python/tree/main/examples).

### Get the sold prices of a product

```python
from trawl_api import Trawl

client = Trawl()
sold = client.ebay.sold(
    "iphone 15 pro 256gb",
    condition="used",
    exclude=["case", "cracked"],  # words that must not be in the title
)

for listing in sold.results:
    print(
        f"{listing.date_sold:%Y-%m-%d}  {listing.currency}{listing.sale_price:.2f}  {listing.title}"
    )
```

### Average sold price over the last 90 days

`max_pages` sets how many pages of 100 results come back in the one response, and is also the
most credits the call can cost.

```python
from datetime import date, timedelta
from statistics import mean, median

from trawl_api import Trawl

client = Trawl()
sold = client.ebay.sold(
    "nintendo switch oled",
    condition="used",
    date_from=date.today() - timedelta(days=90),
    max_pages=5,
)

prices = [listing.sale_price for listing in sold.results]
print(
    f"{len(prices)} sales, average {mean(prices):.2f}, median {median(prices):.2f} {sold.currency}"
)
```

eBay's own site stops at 90 days; `date_from` and `date_to` reach past it. A year of one
query's sales, a month per call, is the guide
[eBay sold listings history beyond the 90-day window](https://trawl.dev/guides/ebay-sold-listings-history).

### Filter by price, marketplace and item specifics

```python
sold = client.ebay.sold(
    "charizard",
    site="EBAY_GB",  # ebay.co.uk, in GBP; also "EBAY_FR", "EBAY_DE", "EBAY_ES" (EUR)
    min_price=100,
    max_price=2000,
    attr={"Set": "Base Set", "Grade": ["9", "10"]},  # Grade 9 or 10, from Base Set
)
```

### Filter by seller

`seller` and `exclude_seller` take eBay usernames, one or up to 10, matched whole and
case-insensitively. `seller` works on its own (omit the query or pass `None` for every sale
by those sellers, newest first) or with a query or category; `exclude_seller` only narrows a
search:

```python
all_theirs = client.ebay.sold(seller="cardshop_uk")
theirs = client.ebay.sold("charizard", seller=["cardshop_uk", "pokevault"])
others = client.ebay.sold("charizard", exclude_seller="cardshop_uk")
```

### More than 2,000 results

One call returns up to 2,000 results (`max_pages=20`). A full response carries a
`next_cursor`: send it back as `cursor` on the same search for the next pages, until it is
`None`. A category or a seller on its own is a search too: pass `None` as the query for
every sale in it or by those sellers.

```python
cursor = None
while True:
    sold = client.ebay.sold(
        None, category=183454, date_from="2026-10-01", max_pages=20, cursor=cursor
    )
    for listing in sold.results:
        print(listing.sale_price, listing.title)
    cursor = sold.next_cursor
    if cursor is None:
        break
```

Keep the search the same between calls; only `max_pages` may change. Each call costs 1 credit
per page returned, and the empty call that ends a walk is free.

### Graded cards and coins

`grader`, `grade` and `graded` filter on the slab in the listing's condition line, and each
result whose details are available carries `grading`:

```python
sold = client.ebay.sold("charizard base set", grader=["PSA", "CGC"], grade=10)
for listing in sold.results:
    if listing.grading:
        print(listing.grading.grader, listing.grading.grade, listing.sale_price)

raw = client.ebay.sold("charizard base set", graded=False)  # raw cards only
```

### Price a trading card

The Cards API is a catalog of trading cards (Pokémon in English so far), and each card's eBay
sales by its id: the search is written from the catalog, so a title has to name the card and
its number, not just the character.

```python
from statistics import median

from trawl_api import Trawl

client = Trawl()

found = client.cards.search("charizard 4/102")  # the number with the set size: one card
card = found.cards[0]
print(card.id, card.name, card.set.name)  # base1-4 Charizard Base Set

sales = client.cards.sold(card.id, grader="PSA", grade=10, max_pages=2)
prices = [sale.sale_price for sale in sales.results]
print(f"{len(prices)} PSA 10 sales, median {median(prices):.2f} {sales.currency}")
print(sales.match.name, sales.match.printed_total)  # what a title needed to count
```

Every sale says its `grading`: read from the listing page, else from the title (then
`sale.grading.source == "title"`), and `None` when neither tells.

`cards.sold()` takes every `sold()` filter, `cursor` included. Narrow it with `exclude` when a
printing should not count (`exclude=["shadowless"]`). `client.cards.sets()` lists every set,
and `cards.search(set="base1", number=4)` or `cards.search(id="base1-4")` find a card without
its name.

### Check the API is up

```python
health = client.health()  # or health(category=183454) for one category
print(health.ok, health.products["ebay"].last_sale_seconds_ago)
```

Free: no credits, not counted as usage, and it still answers when the month's credits are
spent. When a product is down it comes back with `ok` False rather than raising, so a monitor
can say which one.

### Export sold listings to CSV or pandas

```python
import csv

from trawl_api import Trawl

COLUMNS = ["date_sold", "title", "sale_price", "currency", "condition", "item_id", "item_link"]

client = Trawl()
sold = client.ebay.sold("charizard base set holo", max_pages=10)

with open("sold.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(file, fieldnames=COLUMNS)
    writer.writeheader()
    for listing in sold.results:
        writer.writerow(listing.model_dump(mode="json", include=set(COLUMNS)))
```

For pandas: `pd.DataFrame(listing.model_dump() for listing in sold.results)`.

A complete walkthrough with real output is the guide
[Scrape eBay sold listings in Python](https://trawl.dev/guides/scrape-ebay-sold-listings-python).

### Get one listing's full details

```python
from trawl_api import NotFoundError, Trawl

client = Trawl()

# The item_id of any sold() result. A listing's details follow its sale by a few
# minutes, and filtering on an item specific returns only listings that have them.
sold = client.ebay.sold("iphone 15 pro 256gb", attr={"Brand": "Apple"})
item_id = sold.results[0].item_id

try:
    item = client.ebay.item(item_id)
except NotFoundError:
    # Details arrive a few minutes after a sale. A 404 is never billed.
    raise SystemExit("Details are not available yet.")

print(item.title, item.sale_price, item.currency)
print(item.specifics.get("Brand"))  # item specifics as a dict
if item.seller:
    print(item.seller.username, item.seller.feedback_percent)
print(len(item.images), "images")
```

To get the details of every result of a search in one call, pass `details=True` to `sold()`
and read `listing.details`.

### Find a category and search inside it

```python
found = client.ebay.categories("trading card singles", site="EBAY_US")
for category in found.categories:
    print(category.category_id, category.name, category.group)

sold = client.ebay.sold("charizard", category=found.categories[0].category_id)
```

Category ids differ per marketplace, so look them up with the same `site` you search with.

## Credits

Every answer says what it cost, and how much of the month's allowance is left:

```python
sold = client.ebay.sold("rolex submariner", max_pages=3)

sold.credits_charged  # 3 when three pages came back, 0 when nothing matched
sold.rate_limit.remaining  # credits left in this billing window
sold.rate_limit.reset  # when the allowance resets
```

Errors are never billed.

## Errors

```python
import trawl_api

try:
    sold = client.ebay.sold("rolex submariner", min_price=2000)
except trawl_api.BadRequestError as error:
    print(error)  # the API names the field and the rule it broke
except trawl_api.InsufficientCreditsError as error:
    print(error)  # the month's credits are spent, or too few remain
except trawl_api.RateLimitError as error:
    print(error.retry_after)  # seconds to wait
except trawl_api.APIStatusError as error:
    print(error.status_code, error)
```

| Exception | When |
|---|---|
| `BadRequestError` | 400, a parameter failed validation |
| `AuthenticationError` | 403, the key is missing, invalid or deleted |
| `NotFoundError` | 404, e.g. an item whose details are not available yet |
| `RateLimitError` | 429 with `Retry-After`, the plan's per-second rate was exceeded |
| `InsufficientCreditsError` | 429 without `Retry-After`, not enough credits for the request |
| `ServerError` | 5xx, a failure on trawl's side |
| `APIConnectionError`, `APITimeoutError` | the request got no answer |

All of them inherit from `trawl_api.TrawlError`. Connection errors, 5xx answers and
per-second rate limits are retried twice with backoff before they are raised; change that
with `Trawl(max_retries=...)`. The per-second rate belongs to the account, so keep concurrent
calls within [your plan's rate](https://trawl.dev/docs#plans).

## Async

```python
import asyncio

from trawl_api import AsyncTrawl


async def main():
    async with AsyncTrawl() as client:
        sold = await client.ebay.sold("iphone 15 pro 256gb")
        cards = await client.cards.search("charizard 4/102")
        print(sold.count, cards.cards[0].id)


asyncio.run(main())
```

## Configuration

```python
client = Trawl(
    api_key="sk_live_...",  # default: the TRAWL_API_KEY environment variable
    timeout=60.0,  # seconds
    max_retries=2,
)
```

Responses are [pydantic](https://docs.pydantic.dev) models: `model_dump()` gives a dict,
`model_dump_json()` a JSON string, and fields the API adds later are kept on the object.

## Links

- [eBay sold items API](https://trawl.dev/apis/ebay)
- [Documentation](https://trawl.dev/docs)
- [Pricing](https://trawl.dev/pricing)
- [Does eBay API return sold listings?](https://trawl.dev/guides/does-ebay-api-return-sold-listings)
- [Trawl vs the eBay Marketplace Insights API](https://trawl.dev/compare/trawl-vs-ebay-marketplace-insights-api)
- [Trawl vs Terapeak](https://trawl.dev/compare/trawl-vs-terapeak-api)
- [Changelog](https://github.com/trawl-inc/trawl-python/blob/main/CHANGELOG.md)

trawl is an independent service and is not affiliated with or endorsed by eBay Inc.
