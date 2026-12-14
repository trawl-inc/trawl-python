# Changelog

This project follows [Semantic Versioning](https://semver.org).

## 0.3.1 (unreleased)

- `ebay.sold()` allows a seller-only search with `query=None` and no `category`: pass a
  non-empty `seller` (one username or up to 10) to get every sale by those sellers, newest
  first. `exclude_seller` on its own still raises the same `TrawlError` before anything is
  sent.

## 0.3.0 (2026-12-14)

- `ebay.sold()` takes `seller` and `exclude_seller`: sales by any of up to 10 eBay usernames,
  or by none of them, matched whole and case-insensitively. Each takes one username, a
  list, or a comma-separated string, and is sent lower-cased with duplicates folded. They
  narrow a search, so a query or a category is still required. A list the API would refuse
  (more than 10 names, a name with a space or over 64 characters, a name in both lists, or
  no query and no category) raises `TrawlError` before anything is sent. Needs the API's
  seller filters; `cards.sold()` does not take them.
- `Site` adds `"EBAY_FR"`, `"EBAY_DE"` and `"EBAY_ES"`: ebay.fr, ebay.de and ebay.es, priced
  in EUR, for every method that takes a `site`.
- `AttrFilter` is exported from `trawl_api`, as `Site`, `Condition` and `Grade` are.
- Fix: `AttrFilter` types numbers. `attr={"Grade": 10}` and `{"Year": [1999, 2000]}` now
  type-check (they were already sent correctly).

## 0.2.0 (2026-12-07)

- The Cards API: `client.cards.search()` finds a trading card in the catalog by name, number
  or set; `client.cards.sets()` lists the catalog's sets; `client.cards.sold()` returns one
  card's sold listings by its id, with every `ebay.sold()` filter, paging and cursor.
- `client.health()`: whether the API is up and how current its data is, on a marketplace or
  in one category. Free. A product that is down comes back as an answer (`ok` False), not
  as a retried `ServerError`.
- `ebay.sold()` walks past 2,000 results: a full response carries `next_cursor`, passed back
  as `cursor=`. The query may be `None` when a `category` is given: every sale in it.
- `ebay.sold()` takes the grading filters `grader`, `grade` and `graded` for trading cards
  and coins.
- New fields: `grading`, `location_country` and `marketplace` on sold listings;
  `next_cursor`, `exclude` and `details` on `SoldResponse`; `list_price` on `Item`;
  `grader_name` on `Grading`.
- `cards.sold()` says every result's `grading`: from the listing page, else read from the
  sale's title and marked `source == "title"`, else `None`. `match` carries `number_not`
  and `number_as_written`.
- `examples/card_prices.py`: a card's graded sales and their median.
- Fixes:
  - A successful answer whose connection drops while it is being read is no longer
    retried: it was billed when it was sent, so a retry paid for it again. It raises
    `APIConnectionError` (or `APITimeoutError`) saying so.
  - Redirects are never followed, even by an `http_client` that follows them, so the key
    is never sent to another address. A redirect raises `APIStatusError` naming where it
    pointed.
  - The API key is trimmed (a key read from a file often ends in a line break), and a key
    with spaces, line breaks or non-ASCII characters is refused when the client is made,
    without the key appearing in the message.
  - `max_retries` must be a whole number, 0 or more: NaN retried forever.
  - `details="0"` or `"false"` no longer asks for details (which doubled the price).
  - Item specifics may be numbers: `attr={"Grade": 10}`.

## 0.1.2 (2026-10-06)

- README and `examples/item_details.py`: the item tutorial picks a listing whose details are
  ready, instead of the newest sale, whose details can still be a few minutes away.

## 0.1.1 (2026-10-06)

- README: the item tutorial takes its `item_id` from a search instead of a placeholder id.
- A rate-limited request waits the API's `Retry-After` plus a little jitter, so concurrent
  callers do not retry at the same instant.

## 0.1.0 (2026-10-06)

- First release: `Trawl` and `AsyncTrawl` clients with `ebay.sold`, `ebay.item` and
  `ebay.categories`, typed responses, typed errors and automatic retries.
