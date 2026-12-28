# Vintage this week

A personal daily digest of new stock from vintage design shops listed on vntg.com across the Netherlands, plus the dealers at Design Icons Amsterdam from other countries.

Every morning GitHub runs `scraper/run.py`. It reads each shop's website, compares the stock with the previous check, and updates the page in `docs/`. The page shows what's new, what dropped in price and what sold, filtered by country, area, furniture type, price and shop.

## Files

- `data/shops.json`: the Dutch VNTG shops plus the Design Icons dealers from elsewhere, with address, country, distance from Dam Square and area. Shops added from the Design Icons list have a `source` saying where their details came from. A shop with `"reader": null` is listed but not checked yet.
- `data/state.json`: everything seen so far (written by the daily run, don't edit).
- `scraper/readers.py`: how each kind of shop website is read.
- `scraper/run.py`: the daily run: read shops, compare with the previous check, write `docs/data.json`.
- `scraper/check.py`: runs straight after `run.py`, before anything is published. Opens photos in real Chrome, tries other addresses for ones that don't show, looks for suspicious or missing prices, and writes what's left to `docs/health.json`.
- `scraper/wanted_photos.py`: the same for the Wanted tab; what's left goes to `docs/wanted_health.json`.
- `docs/index.html`: the digest page.
- `.github/workflows/weekly.yml`: the daily schedule (05:17 UTC, though GitHub often starts it hours later).

## Adding a shop

Give the shop a `reader` in `data/shops.json`. Shops on Shopify or WooCommerce need one line, e.g. `{"type": "woo", "base": "https://www.example.nl"}`. Other shops need the address of their listing page and a pattern for their product links.

## How "new" works

Most shops don't date their stock, so an item counts as new on the first day it appears. A shop's first check only records what's there, so new items show from its second check.

## Design shops page

A separate page, https://sarah-buxton.github.io/vintage-digest/design-shops/. `scraper/new_in.py` runs separately each morning (`.github/workflows/new-in.yml`) and lists everything the shops in `data/new_in_shops.json` put online in the last 30 days. New and vintage pieces are both included. To add a shop that runs on Shopify, add one line to that file. Prices are requested for the Netherlands. Pieces set up in the shop's system over a year before going online, or seen here earlier, are marked "Relisted". New Spazio Leone pieces come from the main daily check and appear on this page too.

## Prices, sold pieces and photos

- A piece without a price has its own page opened (up to 300 per shop and day), and again every 14 days. "Price on request" means the page was read and gave none; "Price not read yet" means it's still in the queue.
- Some shops keep sold pieces in an archive that looks like stock. Those are recognised by their category, address or a sold notice, and left out. Raise `SOLD_RULES` in `run.py` when this improves, so old archive pieces are dropped without being announced as sold today.
- `image_rule` in a shop's state says how its photos are addressed when the normal way fails. Set it in `data/shops.json` to fix it by hand (Van Ons: its photos showed on GitHub but not in Sarah's browser).
- A Claude scheduled task, "Digest check", reads both health files every evening and repairs the scraper.
