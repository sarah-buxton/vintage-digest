# Vintage this week

A personal daily digest of new stock from vintage design shops listed on vntg.com across the Netherlands, the dealers at Design Icons Amsterdam from other countries, and a few design shops that sell new pieces too.

Every morning GitHub runs `scraper/run.py`. It reads each shop's website, compares the stock with the previous check, and updates the page in `docs/`. The page shows what's new, what dropped in price and what sold, filtered by country, area, furniture type, price and shop.

## Files

- `data/shops.json`: the Dutch VNTG shops plus the Design Icons dealers from elsewhere, with address, country, distance from Dam Square and area. Shops added from the Design Icons list have a `source` saying where their details came from. A shop with `"reader": null` is listed but not checked yet.
- `data/state.json`: everything seen so far (written by the daily run, don't edit).
- `scraper/readers.py`: how each kind of shop website is read.
- `scraper/run.py`: the daily run: read shops, compare with the previous check, write `docs/data.json`.
- `scraper/check.py`: runs straight after `run.py`, before anything is published. Opens photos in real Chrome, tries other addresses for ones that don't show, looks for suspicious or missing prices, and writes what's left to `docs/health.json`.
- `scraper/wanted_photos.py`: opens every listing on the Wanted tab every 3 days until it has ended: still for sale, photo, price. What's left goes to `docs/wanted_health.json`. Listings on websites that refuse automatic visits show "Not confirmed for sale".
- `docs/index.html`: the digest page.
- `.github/workflows/weekly.yml`: the daily schedule (05:17 UTC, though GitHub often starts it hours later).

## Adding a shop

Give the shop a `reader` in `data/shops.json`. Shops on Shopify or WooCommerce need one line, e.g. `{"type": "woo", "base": "https://www.example.nl"}`. Other shops need the address of their listing page and a pattern for their product links.

## How "new" works

Most shops don't date their stock, so an item counts as new on the first day it appears. A shop's first check only records what's there, so new items show from its second check.

## What each morning's check reads

Most mornings it only looks for new pieces. Shops whose feed is sorted by date (Shopify, WooCommerce, WordPress) are read from the newest piece back to the first one already known. Other shops don't sort by date, so their listing pages are read, but only new pieces are opened.

Once every 7 days it reads every shop in full. That is when sold pieces and price drops are updated for the date-sorted shops. `python scraper/run.py --full` does it on demand, `--light` skips it.

## Design shops

`scraper/new_in.py` runs separately each morning (`.github/workflows/new-in.yml`) and lists what the shops in `data/new_in_shops.json` put online in the last 30 days, new and vintage. The digest page shows these together with the vintage shops, with an Age filter (All, Vintage, New). To add a shop that runs on Shopify, add one line to that file, including its country and zone. To switch a shop off without losing its setup, add `"paused": true` to its line. Prices are requested for the Netherlands. Pieces set up in the shop's system over a year before going online, or seen here earlier, are marked "Relisted". 8 Holland Street has its own reader: it reads the shop's public category pages, and each piece's own page once for its period, which decides New or Vintage. A piece on The Oblist is left out when its dealer is also read directly and lists the same piece.

## Rug finder

A separate page, `docs/rugs/`. `scraper/rugs.py` runs each morning (`.github/workflows/rugs.yml`) and lists rugs within 1 cm of 281 x 306 cm, with those within 5 cm listed separately. Size, limits and shops are in `data/rug_shops.json`. A shop is added only if it publishes what shipping to the Netherlands costs, because the price shown includes it. The page has a tick box each for plush, kilims and flatweaves, thinner pile, and Berber and tribal. Nain and Rugvista ask robots not to use their size filters, so their sitemaps are read instead. Shopify shops sometimes refuse GitHub's machines for a day; never work around that, the next day's run tries again. A Claude scheduled task, "Rug finder alert", tells Sarah when a new match appears.

## Prices, sold pieces and photos

- A piece without a price has its own page opened (up to 300 per shop and day), and again every 14 days. "Price on request" means the page was read and gave none; "Price not read yet" means it's still in the queue.
- Some shops keep sold pieces in an archive that looks like stock. Those are recognised by their category, address or a sold notice, and left out. Raise `SOLD_RULES` in `run.py` when this improves, so old archive pieces are dropped without being announced as sold today.
- `image_rule` in a shop's state says how its photos are addressed when the normal way fails. Set it in `data/shops.json` to fix it by hand (Van Ons: its photos showed on GitHub but not in Sarah's browser).
- A Claude scheduled task, "Digest check", reads both health files every evening and repairs the scraper.

## Museum picks

A separate page, `docs/museum/`, with its own files. It shares nothing with the vintage digest, so neither slows the other.

- `museum/harvest.py`: gathers candidates from the Rijksmuseum, Cleveland, National Gallery of Art (Washington), SMK (Copenhagen) and the Met, through their public data. Run it with the "Museum candidates" workflow. Results and contact sheets go to the `museum-work` branch, which is overwritten each time.
- `museum/common.py`: the rules. A picture must be marked public domain, its artist must have died 70+ years ago, and the file must reach 150 ppi at 90% of the real size (200 for pencil, pen and etching, 100 for works over 1 m).
- `museum/publish.py`: publishes a chosen list as an edition and adds it to the record. It refuses anything already sent, including other copies of the same print.
- `museum/check_edition.py`: runs by itself after an edition is published. Opens every full-size file, corrects measurements, and stores small display copies for Copenhagen, whose image server is often slow. Results in `docs/museum/check.json`.
- `data/museum_sent.json`: the record of everything sent. Never delete it.
- `docs/museum/editions/`: one file per edition.

Each edition is 50: 15 female nudes, 20 black and white, 15 surprises, at most 3 by one artist, with 6 marked `top`. The one-line `why` describes the picture only: never compare it to other artists Sarah likes or owns ("closest to your Munakata").

`movement` is shown only when the museum itself states it for that work; never fill it in from general knowledge. Washington's comes from its catalogue data automatically. For the others, read the museum page (Cleveland's text is in `about`) and add `movement` to the pick if it is stated.

**Archive.** The page opens on the archive: every picture that passes the rules and is by an artist on the list in `harvest.py`, a nude, or black and white. `museum/archive.py` builds one file per museum in `docs/museum/archive/`. Run it by hand with the "Museum archive" workflow; nothing is scheduled (Sarah's choice, 31 Dec 2026). A new run only adds, because favourites point to archive ids (saved with edition `archive`). The Rijksmuseum gives up to 100 prints and 100 drawings per artist. The Met refuses fast requests, so it is asked slowly and may need more than one run. Copenhagen's image server can't serve many pictures at once, so `museum/copies.py` keeps 500 px display copies in `docs/museum/archive/img/`.

**Science and Ahead of their time.** Science pictures carry `sci`: run the archive workflow with subject `science` (searches titles and subject tags by any artist), then read through the new ones by hand and put false matches in `data/museum_not_science.json`. Ahead of their time is a hand-picked list of artists with a reason each, `docs/museum/archive/ahead.json`; names must match the page's `named()` spelling.

Every edition appears as a date button on the page. Favourites are kept in the browser (`localStorage`, key `museumFavourites`) by picture id and edition date, so never delete or rename an edition file or change an id.

## Installing as apps

The digest and Museum picks each install as an app from the browser (iPhone: Share, Add to Home Screen; Mac Safari: File, Add to Dock). `manifest.webmanifest` in each folder gives the name and icon. `docs/sw.js` always asks the website first and only uses its saved copy when there's no connection, so the apps update themselves. Shop photos come from the shops' own websites and don't show offline.
