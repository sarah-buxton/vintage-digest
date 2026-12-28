"""Find photos, prices and sold status the Wanted watcher missed.

Reads docs/wanted.json (written daily by the Wanted watcher), opens each listing
with no photo and takes its main image. Results go to docs/wanted_photos.json,
a separate file, so the watcher's daily rewrite of wanted.json never wipes them.
The page uses a photo from wanted.json first and falls back to this file.

Listings whose page gave no photo are retried after RETRY_DAYS; ones whose website was
busy or refused us are tried again on the next run.

Every photo is opened before it counts, and again every VERIFY_DAYS ("verified"). One that
no longer loads is dropped and looked up again on the listing's page; "broken" lists photos
from wanted.json the page must not use. A listing whose page is gone is marked "gone".
What couldn't be filled goes to docs/wanted_health.json with the reason.

Prices and sold status go in "listings" in the same file. They are read from the
data inside each page (many sites only draw the price once a browser runs), for
listings without a price and for every 1stDibs listing, and re-read every
RECHECK_DAYS until the piece is sold.

"listings" also holds the day the seller posted the piece ("posted"), for the
sites whose pages state it (POSTED_SITES). The other sites don't publish one.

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
from readers import read_detail  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
WANTED = ROOT / "docs" / "wanted.json"
PHOTOS = ROOT / "docs" / "wanted_photos.json"
HEALTH = ROOT / "docs" / "wanted_health.json"
RETRY_DAYS = 7
VERIFY_DAYS = 7
SLOW = {"whoppah.com": 20}  # seconds between pages, for websites that limit how fast they are read
RECHECK_DAYS = 3
MAX_PER_RUN = 300
POSTED_SITES = re.compile(r"//(?:[\w-]+\.)*(?:1stdibs|marktplaats|kleinanzeigen|whoppah)\.")
DELAY = 1.5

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
    if offers and all(re.search("OutOfStock|SoldOut", str(o.get("availability"))) for o in offers):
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


def main():
    today = dt.date.today()
    wanted = json.loads(WANTED.read_text(encoding="utf8"))
    store = json.loads(PHOTOS.read_text(encoding="utf8")) if PHOTOS.exists() else {}
    photos, tried = store.get("photos", {}), store.get("tried", {})
    listings = store.get("listings", {})
    verified, broken, reason = store.get("verified", {}), set(store.get("broken", [])), {}

    def https(u):
        return (u or "").startswith("https://")

    def old(last, days):
        return not last or (today - dt.date.fromisoformat(last)).days >= days

    # Photos first: does each one still load?
    matches = {m["url"].strip(): m for i in wanted.get("items", []) for m in i.get("matches", []) if m.get("url")}
    using = {u: photos.get(u) or (m["image"] if https(m.get("image")) and m["image"] not in broken else None)
             for u, m in matches.items()}
    checked = test_all(p for p in using.values() if p and old(verified.get(p), VERIFY_DAYS))
    for u, p in using.items():
        if p in checked and checked[p]:
            verified[p] = today.isoformat()
        elif p in checked and checked[p] is False:
            print(f"  photo no longer loads: {p[:110]}")
            photos.pop(u, None)
            tried.pop(u, None)
            verified.pop(p, None)
            if p == matches[u].get("image"):
                broken.add(p)
    print(f"Photos opened: {len(checked)}, {sum(v is False for v in checked.values())} don't load")

    todo, current, newest = [], set(), {}
    for item in wanted.get("items", []):
        for m in item.get("matches", []):
            url = (m.get("url") or "").strip()
            if not url.startswith("http"):
                continue
            current.add(url)

            def due(last, days):
                return not last or (today - dt.date.fromisoformat(last)).days >= days
            known = listings.get(url, {})
            need_photo = (not https(m.get("image")) or m["image"] in broken) and url not in photos \
                and not known.get("gone") and due(tried.get(url), RETRY_DAYS)
            need_price = ("1stdibs" in url or not re.search(r"\d", m.get("price") or "")
                          or re.match(r"price (not|on|upon|unclear)", m["price"], re.I)) \
                and not known.get("sold") and not known.get("gone") and due(known.get("checked"), RECHECK_DAYS)
            need_posted = POSTED_SITES.search(url) and not known.get("posted") \
                and due(known.get("posted_checked"), RECHECK_DAYS)
            newest[url] = max(newest.get(url, ""), m.get("date") or "")
            if (need_photo or need_price or need_posted) and url not in todo:
                todo.append(url)
    todo.sort(key=newest.get, reverse=True)  # newest finds first, in case the run limit is hit

    # Spread each website over the run, so none is read in one burst.
    seen = {}
    order = {}
    for url in todo[:MAX_PER_RUN]:
        host = urlparse(url).netloc.removeprefix("www.")
        order[url] = seen[host] = seen.get(host, 0) + 1
    todo = sorted(todo[:MAX_PER_RUN], key=order.get) + todo[MAX_PER_RUN:]
    last_visit, refused = {}, {}
    session = requests.Session()
    session.headers.update(HEADERS)
    found = failed = priced = sold = dated = 0
    for url in todo[:MAX_PER_RUN]:
        host = urlparse(url).netloc.removeprefix("www.")
        if refused.get(host, 0) >= 3:  # this website doesn't want us today: leave it alone
            reason[url] = f"{host} refuses automatic visits"
            continue
        time.sleep(max(DELAY, SLOW.get(host, 0) - (time.time() - last_visit.get(host, 0))))
        last_visit[host] = time.time()
        image, page_ok, status = None, False, None
        try:
            r = session.get(url, timeout=30)
            status = r.status_code
            r.raise_for_status()
            if status != 200 or len(r.text) < 3000:  # e.g. Selency's "prove you're a browser" page
                raise RuntimeError("an empty page instead of the listing")
            page_ok = True
            refused[host] = 0
            info = read_listing(url, r.text)
            priced += "price" in info
            sold += "sold" in info
            posted = listings.get(url, {}).get("posted") or read_posted(url, r.text)
            if posted:
                info["posted"] = posted
                dated += 1
            listings[url] = {**info, "checked": today.isoformat()}
            print(f"  {info.get('price', 'no price'):10} {'SOLD' if info.get('sold') else '    '} {url}")
            image = read_detail(url, lambda _u, text=r.text: text).get("image")
        except Exception as e:  # blocked, gone, timed out
            print(f"  no page  {url}  ({type(e).__name__}: {str(e)[:80]})")
            if status in (404, 410):
                listings[url] = {**listings.get(url, {}), "gone": True, "checked": today.isoformat()}
                reason[url] = "listing is gone"
            else:
                refused[host] = refused.get(host, 0) + 1
                reason[url] = f"{host} didn't let us read the page ({status or type(e).__name__})"
        if POSTED_SITES.search(url) and not listings[url].get("posted"):
            listings[url]["posted_checked"] = today.isoformat()
        if image:
            image = urljoin(url, image.strip())
            if image.startswith("//"):
                image = "https:" + image
            image = image.replace("http://", "https://", 1)
        if image and image.startswith("https://") and test_all([image])[image] is False:
            reason[url], image = "the photo on its page doesn't load", None
        if image and image.startswith("https://"):
            verified[image] = today.isoformat()
            photos[url] = image
            tried.pop(url, None)
            found += 1
            print(f"  photo    {url}")
        else:
            failed += 1
            if page_ok:
                tried[url] = today.isoformat()
                reason.setdefault(url, "no photo found on its page")
                print(f"  no photo {url}  (page of {len(r.text)} characters)")

    PHOTOS.write_text(json.dumps({"photos": photos, "tried": tried,
                                  "listings": {u: v for u, v in listings.items() if u in current},
                                  "verified": {p: d for p, d in verified.items() if p in photos.values() or p in {m.get("image") for m in matches.values()}},
                                  "broken": sorted(broken)}, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf8")
    before = json.loads(HEALTH.read_text(encoding="utf8"))["missing"] if HEALTH.exists() else []
    earlier = {m["url"]: m["why"] for m in before}
    missing = []
    for u, m in matches.items():
        info = listings.get(u, {})
        no_photo = not photos.get(u) and not (https(m.get("image")) and m["image"] not in broken)
        no_price = not info.get("price") and (not re.search(r"\d", m.get("price") or "") or re.match(r"price (not|on|upon|unclear)", m["price"], re.I))
        if (no_photo or no_price) and not info.get("gone"):
            why = reason.get(u) or earlier.get(u) or ("its page states none" if info.get("checked") else "not looked at yet")
            missing.append({"url": u, "photo": not no_photo, "price": not no_price, "sold": bool(info.get("sold")), "why": why})
    HEALTH.write_text(json.dumps({"generated": today.isoformat(), "listings": len(matches),
                                  "without_photo": sum(not m["photo"] for m in missing), "without_price": sum(not m["price"] for m in missing),
                                  "missing": missing}, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    left = max(0, len(todo) - MAX_PER_RUN)
    print(f"Checked {min(len(todo), MAX_PER_RUN)} listings: {found} photos found, {failed} without; {priced} prices, {sold} sold, {dated} with a posting date; {left} left for next run.")


if __name__ == "__main__":
    try:
        main()
    finally:
        close_chrome()
