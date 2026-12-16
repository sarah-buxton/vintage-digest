# Vintage this week

A personal daily digest of new stock from vintage design shops listed on vntg.com across the Netherlands, plus the dealers at Design Icons Amsterdam from other countries.

Every morning GitHub runs `scraper/run.py`. It reads each shop's website, compares the stock with the previous check, and updates the page in `docs/`. The page shows what's new, what dropped in price and what sold, filtered by country, area, furniture type, price and shop.

## Files

- `data/shops.json`: the Dutch VNTG shops plus the Design Icons dealers from elsewhere, with address, country, distance from Dam Square and area. Shops added from the Design Icons list have a `source` saying where their details came from. A shop with `"reader": null` is listed but not checked yet.
- `data/state.json`: everything seen so far (written by the daily run, don't edit).
- `scraper/readers.py`: how each kind of shop website is read.
- `scraper/run.py`: the daily run: read shops, compare with the previous check, write `docs/data.json`.
- `docs/index.html`: the digest page.
- `.github/workflows/weekly.yml`: the daily schedule (05:17 UTC).

## Adding a shop

Give the shop a `reader` in `data/shops.json`. Shops on Shopify or WooCommerce need one line, e.g. `{"type": "woo", "base": "https://www.example.nl"}`. Other shops need the address of their listing page and a pattern for their product links.

## How "new" works

Most shops don't date their stock, so an item counts as new on the first day it appears. A shop's first check only records what's there, so new items show from its second check.
