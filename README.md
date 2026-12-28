# Vintage this week

A personal daily digest of new stock from vintage design shops listed on vntg.com across the Netherlands, the dealers at Design Icons Amsterdam from other countries, and a few design shops that sell new pieces too.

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

## What each morning's check reads

Most mornings it only looks for new pieces. Shops whose feed is sorted by date (Shopify, WooCommerce, WordPress) are read from the newest piece back to the first one already known. Other shops don't sort by date, so their listing pages are read, but only new pieces are opened.

Once every 7 days it reads every shop in full. That is when sold pieces and price drops are updated for the date-sorted shops. `python scraper/run.py --full` does it on demand, `--light` skips it.

## Design shops

`scraper/new_in.py` runs separately each morning (`.github/workflows/new-in.yml`) and lists what the shops in `data/new_in_shops.json` put online in the last 30 days, new and vintage. The digest page shows these together with the vintage shops, with an Age filter (All, Vintage, New). To add a shop that runs on Shopify, add one line to that file, including its country and zone. To switch a shop off without losing its setup, add `"paused": true` to its line. Prices are requested for the Netherlands. Pieces set up in the shop's system over a year before going online, or seen here earlier, are marked "Relisted". 8 Holland Street has its own reader: it reads the shop's public category pages, and each piece's own page once for its period, which decides New or Vintage. A piece on The Oblist is left out when its dealer is also read directly and lists the same piece.
