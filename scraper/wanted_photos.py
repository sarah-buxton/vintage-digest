"""Check every listing on the Wanted tab: is it still for sale, and does it have a photo, price and posting date?

Reads docs/wanted.json (written daily by the Wanted watcher) and writes docs/wanted_photos.json,
a separate file, so the watcher's daily rewrite of wanted.json never wipes the results.

One rule for every website: a listing's page is opened as soon as it is added, then every
RECHECK_DAYS until it has ended. From the page come:
  sold     the page says it is sold or out of stock
  gone     the listing was removed, or its address now leads somewhere else
  checked  the last day its page was really read. The digest shows "Not confirmed for sale" when this
           is missing or old, which is what happens on websites that refuse automatic visits
  price, posted (the day the seller put it online, on sites that state it), and its photo if it has none
Ended listings are not opened again. Auctions on websites we can't read can be marked "gone" by hand.

Photos are opened before they count, and again every VERIFY_DAYS ("verified"). One that no longer
loads is dropped and looked up again; "broken" lists photos from wanted.json the page must not use.
What couldn't be read or filled goes to docs/wanted_health.json with the reason.

Usage:
  python scraper/wanted_photos.py
"""
import datetime as dt
import json
import pathlib
import re
import sys
import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from check import close_chrome, test_all  # noqa: E402
from readers import http_status, read_detail  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
WANTED = ROOT / "docs" / "wanted.json"
PHOTOS = ROOT / "docs" / "wanted_photos.json"
HEALTH = ROOT / "docs" / "wanted_health.json"
VERIFY_DAYS = 7
RECHECK_DAYS = 3
MAX_PER_RUN = 300
DELAY = 1.5
SLOW = {"whoppah.com": 20, "chairish.com": 15}  # seconds between pages, for websites that limit how fast they are read
NO_PRICE = re.compile(r"price (not|on|upon|unclear)", re.I)
# A "prove you're a browser" page sent instead of the listing. We take it as a no and leave the website alone.
CHALLENGE = re.compile(r"<title>[^<]*(client challenge|just a moment|attention required|access denied|are you a robot)", re.I)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9,nl;q=0.8,fr;q=0.7,de;q=0.6",
}


SYMBOL = {"EUR": "€", "GBP": "£", "USD": "$"}


def money(amount, currency):
    try:
        value = float(str(amount).replace(",", ""))
    except ValueError:
        return None
    if value <= 0 or not currency:
        return None
    return f"{SYMBOL.get(currency, currency + ' ')}{value:,.0f}"


def read_listing(url, html):
    """{"price": "€2,177", "sold": True}; only what the page's own data states."""
    offers = []
    for tag in BeautifulSoup(html, "html.parser").find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (ValueError, TypeError):
            continue
        for node in data if isinstance(data, list) else data.get("@graph", [data]):
            if isinstance(node, dict) and "Product" in str(node.get("@type")):
                o = node.get("offers") or []
                offers += [x for x in (o if isinstance(o, list) else [o]) if isinstance(x, dict)]
    out = {}
    # The offers decide; a page without them may still state its stock elsewhere (e.g. KADER design)
    stock = [str(o.get("availability")) for o in offers] or re.findall(r"schema\.org\\?/(\w*Stock|SoldOut)\b", html)
    if stock and all(re.search("OutOfStock|SoldOut", a) for a in stock):
        out["sold"] = True
    prices = {}
    for o in offers:
        prices.setdefault(o.get("priceCurrency"), money(o.get("price") or o.get("lowPrice") or 0, o.get("priceCurrency")))
    # 1stDibs lists one offer per currency: take euros where there are any
    out["price"] = next((prices[c] for c in ("EUR", "GBP", "USD", *prices) if prices.get(c)), None)

    if not out["price"]:  # e.g. Pamono, Squarespace shops
        def meta(name):
            t = re.search(rf'<meta[^>]+property="{name}"[^>]+content="([^"]+)"', html)
            return t and t.group(1)
        for prefix in ("og:price", "product:price"):
            out["price"] = out["price"] or money(meta(f"{prefix}:amount") or 0, meta(f"{prefix}:currency"))

    item = re.search(r"1stdibs\.\w+/.*id-(f_\d+)", url)
    if item:
        if re.search(r'"isSold":true', html):
            out["sold"] = True
        if not out["price"]:
            # Sold pieces and the German, French and Italian pages have no offers, but the
            # page's own item record holds the list price ("list price" / "item sold" = it's public).
            m = re.search(rf'"id":"{item.group(1)}","name":"(?:[^"\\]|\\.)*","price":[\d.]+,'
                          r'"convertedAmounts":\{[^}]*"EUR":([\d.]+)[^}]*\}([^}]*)\}', html)
            if m and (out.get("sold") or '"list price"' in m.group(2)):
                out["price"] = money(m.group(1), "EUR")
    return {k: v for k, v in out.items() if v}


def read_posted(url, html):
    """The day the seller posted the listing ("2026-12-20"), or None if the page doesn't say."""
    if "1stdibs." in url:
        # Upload date of the listing's own photos; the earliest is when it went up.
        item = re.search(r"id-(f_\d+)", url)
        days = []
        for tag in BeautifulSoup(html, "html.parser").find_all("script", type="application/ld+json"):
            try:
                stack = [json.loads(tag.string or "")]
            except (ValueError, TypeError):
                continue
            while stack:
                node = stack.pop()
                if isinstance(node, list):
                    stack += node
                elif isinstance(node, dict):
                    stack += node.values()
                    if item and item.group(1) in str(node.get("contentUrl")):
                        days.append(str(node.get("uploadDate"))[:10])
        days = [d for d in days if re.fullmatch(r"20\d\d-\d\d-\d\d", d)]
        return min(days, default=None)
    if "marktplaats." in url:
        m = re.search(r'"stats":\{[^}]*"since":"(20\d\d-\d\d-\d\d)', html)
        return m and m.group(1)
    if "kleinanzeigen." in url:
        m = re.search(r'formattedCreationDate(?:&quot;|"):\[0,(?:&quot;|")(\d\d)\.(\d\d)\.(20\d\d)', html)
        return m and f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    if "whoppah." in url:
        # Only when the page holds a single listing's date, so a related piece is never read by mistake.
        days = set(re.findall(r'"start_date":"(20\d\d-\d\d-\d\d)', html))
        return days.pop() if len(days) == 1 else None
    return None


def moved_away(url, final):
    """The listing's address now leads to another page (a category, the home page, past auction results)."""
    if "/realized-prices/" in final:
        return True
    if any(i in final for i in re.findall(r"\d{5,}", url)):
        return False
    words = set(re.findall(r"\w{4,}", urlparse(url).path.lower()))
    return sum(w in final.lower() for w in words) < len(words) / 2


def open_listing(session, url):
    """The listing's page, or None when it is gone. Raises when the website doesn't let us read it."""
    r = session.get(url, timeout=30)
    if r.status_code in (404, 410):
        return None
    r.raise_for_status()
    if r.status_code != 200 or len(r.text) < 3000 or "/challenge" in r.url or CHALLENGE.search(r.text):
        raise RuntimeError("a robot check instead of the listing")
    return None if moved_away(url, r.url) else r.text


def find_photo(url, html):
    """(photo address, None), or (None, why not)."""
    image = read_detail(url, lambda _url: html).get("image")
    if not image:
        return None, "no photo found on its page"
    image = re.sub(r"^http:", "https:", urljoin(url, image.strip()))
    if test_all([image]).get(image) is False:
        return None, "the photo on its page doesn't load"
    return image, None


def spread(urls):
    """Mix the websites, so none is read in one burst."""
    seen, turn = {}, {}
    for u in urls:
        host = urlparse(u).netloc
        turn[u] = seen[host] = seen.get(host, 0) + 1
    return sorted(urls, key=turn.get)


def is_https(u):
    return (u or "").startswith("https://")


def main():
    today = dt.date.today()
    wanted = json.loads(WANTED.read_text(encoding="utf8"))
    store = json.loads(PHOTOS.read_text(encoding="utf8")) if PHOTOS.exists() else {}
    photos, listings = store.get("photos", {}), store.get("listings", {})
    verified, broken, reason = store.get("verified", {}), set(store.get("broken", [])), {}
    matches = {m["url"].strip(): m for i in wanted.get("items", []) for m in i.get("matches", [])
               if (m.get("url") or "").strip().startswith("http")}

    def older(day, days):
        return not day or (today - dt.date.fromisoformat(day)).days >= days

    def ended(u):
        return listings.get(u, {}).get("sold") or listings.get(u, {}).get("gone")

    def photo_of(u):
        image = matches[u].get("image")
        return photos.get(u) or (image if is_https(image) and image not in broken else None)

    # Photos: does each one still load?
    using = {u: p for u in matches if (p := photo_of(u))}
    checked = test_all(p for p in using.values() if older(verified.get(p), VERIFY_DAYS))
    for u, p in using.items():
        if checked.get(p):
            verified[p] = today.isoformat()
        elif checked.get(p) is False:
            print(f"  photo no longer loads: {p[:110]}")
            photos.pop(u, None)
            verified.pop(p, None)
            listings.get(u, {}).pop("checked", None)  # open its page again for another one
            if p == matches[u].get("image"):
                broken.add(p)
    print(f"Photos opened: {len(checked)}, {sum(v is False for v in checked.values())} don't load")

    # Pages: newest finds first, in case the run limit is hit.
    due = sorted((u for u in matches if not ended(u) and older(listings.get(u, {}).get("checked"), RECHECK_DAYS)),
                 key=lambda u: matches[u].get("date") or "", reverse=True)
    session = requests.Session()
    session.headers.update(HEADERS)
    last_visit, refused, read = {}, {}, []
    for url in spread(due[:MAX_PER_RUN]):
        host = urlparse(url).netloc.removeprefix("www.")
        if refused.get(host, 0) >= 3:  # this website doesn't want us today: leave it alone
            reason[url] = f"{host} refuses automatic visits"
            continue
        time.sleep(max(DELAY, SLOW.get(host, 0) - (time.time() - last_visit.get(host, 0))))
        last_visit[host] = time.time()
        known = listings.get(url, {})
        try:
            html = open_listing(session, url)
        except (requests.RequestException, RuntimeError) as e:
            refused[host] = refused.get(host, 0) + 1
            reason[url] = f"{host} didn't let us read the page ({http_status(e) or e})"[:200]
            print(f"  no page  {url}  ({type(e).__name__}: {str(e)[:80]})")
            continue
        refused[host] = 0
        read.append(url)
        if html is None:
            listings[url] = {**known, "gone": True, "checked": today.isoformat()}
            print(f"  GONE     {url}")
            continue
        info = read_listing(url, html)
        posted = known.get("posted") or read_posted(url, html)
        listings[url] = {**info, **({"posted": posted} if posted else {}), "checked": today.isoformat()}
        print(f"  {'SOLD' if info.get('sold') else 'for sale'} {info.get('price', 'no price'):10} {url}")
        if not photo_of(url):
            image, reason[url] = find_photo(url, html)
            if image:
                photos[url] = image
                verified[image] = today.isoformat()

    in_use = {p for u in matches if (p := photo_of(u))}
    PHOTOS.write_text(json.dumps({"photos": photos, "listings": {u: v for u, v in listings.items() if u in matches},
                                  "verified": {p: d for p, d in verified.items() if p in in_use},
                                  "broken": sorted(broken)}, indent=2, ensure_ascii=False) + "\n", encoding="utf8")

    before = json.loads(HEALTH.read_text(encoding="utf8"))["missing"] if HEALTH.exists() else []
    earlier = {m["url"]: m["why"] for m in before}
    missing = []
    for u, m in matches.items():
        info = listings.get(u, {})
        if info.get("gone"):
            continue
        row = {"url": u, "photo": bool(photo_of(u)), "sold": bool(info.get("sold")),
               "price": bool(info.get("price") or (re.search(r"\d", m.get("price") or "") and not NO_PRICE.match(m["price"]))),
               "confirmed": bool(info.get("sold") or info.get("checked"))}
        if not (row["photo"] and row["price"] and row["confirmed"]):
            missing.append({**row, "why": reason.get(u) or earlier.get(u) or ("its page states none" if info.get("checked") else "not looked at yet")})
    totals = {"listings": len(matches), "ended": sum(bool(ended(u)) for u in matches),
              "not_confirmed": sum(not m["confirmed"] for m in missing),
              "without_photo": sum(not m["photo"] for m in missing), "without_price": sum(not m["price"] for m in missing)}
    HEALTH.write_text(json.dumps({"generated": today.isoformat(), **totals, "missing": missing},
                                 indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    print(f"Read {len(read)} of {len(due)} listings that were due. {totals}")


if __name__ == "__main__":
    try:
        main()
    finally:
        close_chrome()
