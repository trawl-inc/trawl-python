"""Price one trading card: find it in the catalog, then read its graded sales.

export TRAWL_API_KEY=sk_live_...
python examples/card_prices.py "charizard 4/102" PSA 10
"""

import sys
from statistics import median

from trawl_api import Trawl

query = sys.argv[1] if len(sys.argv) > 1 else "charizard 4/102"
grader = sys.argv[2] if len(sys.argv) > 2 else "PSA"
grade = sys.argv[3] if len(sys.argv) > 3 else "10"

client = Trawl()

# "4/102" is the number with the set's printed size, which names one card.
found = client.cards.search(query)
if not found.cards:
    sys.exit(f"No card matches {query!r}.")
card = found.cards[0]
print(f"{card.name} {card.printed_number or card.number}, {card.set.name} ({card.id})")
if found.total > 1:
    print(f"  ({found.total} cards match; narrow with set= or number=)")

sales = client.cards.sold(card.id, grader=grader, grade=grade, max_pages=2)
prices = [sale.sale_price for sale in sales.results]
if not prices:
    sys.exit(f"No {grader} {grade} sales of {card.id} yet.")

print(f"{len(prices)} {grader} {grade} sales, median {median(prices):.2f} {sales.currency}")
for sale in sales.results[:10]:
    print(f"  {sale.date_sold:%Y-%m-%d}  {sale.sale_price:>9.2f}  {sale.title}")
