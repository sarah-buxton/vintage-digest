"""Daily rug finder: rugs within 1 cm of Sarah's bedroom size (281 x 306 cm), either way round.

Settings and shops are in data/rug_shops.json. Only shops that publish what shipping to the Netherlands costs
are read, and that cost is added to the price shown.

Nain and Rugvista ask robots not to use their size filters (robots.txt), so those are never used. Their sitemaps
are open and carry the size in each product's address, so only rugs of about the right size are opened.

Each rug gets one kind, and the page has a tick box per kind: flat (kilims and other flatweaves), tribal (Berber and
tribal styles with a pile), plush (the shop states 12 mm or more; Nordic Knots Grand is 13 mm) or thin (everything else).

Writes docs/rugs/rugs.json.
"""
import datetime as dt
import gzip
import html
import json
import re
import sys
import traceback

import run
from readers import http_status

SETTINGS = run.ROOT / "data" / "rug_shops.json"
OUT = run.ROOT / "docs" / "rugs" / "rugs.json"

NUMBER = r"(\d{2,3})(?:[.,]\d{1,2})?"
SIZE = re.compile(rf"(?<![\d.,]){NUMBER}\s*(?:cm)?\s*[-_ ]?[x×✕*][-_ ]?\s*{NUMBER}(?!\d)", re.I)
FLAT = re.compile(r"\bk[ie]li?m|soumak|sumak|sumakh|jajim|flat[- ]?w|flachgewebe|plat ?geweven|vlakgeweven|dhurr|handgewebt|handgeweven", re.I)
TRIBAL = re.compile(r"berber|\bbeni\b|azilal|boucherouite|boujaad|moroc|marok|tribal|nomad|(?<!loom )gabbeh|patchwork", re.I)
NOT_RECTANGLE = re.compile(r"\brond\b|\brund\b|\bround\b|\bovaal\b|\boval\b", re.I)
THICK = re.compile(r"\b(?:dikte|poolhoogte|totale hoogte|hoogte|florhöhe|gesamthöhe|höhe|stärke|dicke|thickness|pile height)\b[^\d]{0,25}"
                   r"(\d{1,2}(?:[.,]\d)?)(?:\s*(?:mm)?\s*[-–]\s*(\d{1,2}(?:[.,]\d)?))?\s*(mm|cm)\b", re.I)


def kind(rug, plush_mm):
    if FLAT.search(rug["about"]) or (rug["mm"] or 99) < 6:
        return "flat"
    if TRIBAL.search(rug["about"]):
        return "tribal"
    return "plush" if rug["mm"] and rug["mm"] >= plush_mm else "thin"


def sizes(text):
    return [(int(a), int(b)) for a, b in SIZE.findall(text or "")]


def gap(size, target):
    """How far the worse side is from the target, in cm, whichever way round the rug lies."""
    a, b = size
    return min(max(abs(a - target[0]), abs(b - target[1])), max(abs(a - target[1]), abs(b - target[0])))


def too_big(size, target):
    """Centimetres by which the rug is larger than the room on its worse side, lying the better way round."""
    (a, b), (w, h) = sorted(size), sorted(target)
    return max(0, a - w, b - h)


def plain(markup):
    markup = re.sub(r"<(script|style|svg)[^>]*>.*?</\1>", " ", markup or "", flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def thickness(text):
    m = THICK.search(text or "")
    if not m:
        return None
    value = float((m[2] or m[1]).replace(",", ".")) * (10 if m[3].lower() == "cm" else 1)
    return value if 2 <= value <= 60 else None


def shipping(shop, price):
    cost = None
    for minimum, amount in shop["shipping"]:
        if price >= minimum:
            cost = amount
    return cost


def sitemap_addresses(shop, fetch_raw):
    queue, out = [shop["sitemap"]], []
    while queue:
        text = fetch_raw(queue.pop(0))
        found = [html.unescape(x).strip() for x in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</loc>", text, re.S)]
        if "<sitemapindex" in text[:3000]:
            queue += [u for u in found if shop.get("only", "") in u]
        else:
            out += found
    return out


def product_data(page):
    """The Product block that shops put in their pages for search engines."""
    for block in re.findall(r"<script[^>]*ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        for d in data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []:
            if isinstance(d, dict) and d.get("@type") == "Product":
                return d
    return {}


def meta(page, name):
    m = re.search(rf'<meta[^>]*property="{re.escape(name)}"[^>]*content="([^"]*)"', page)
    return html.unescape(m[1]) if m else None


def number(value):
    try:
        return float(value) or None
    except (TypeError, ValueError):
        return None


def read_sitemap(shop, fetch, fetch_raw, wanted):
    addresses = sitemap_addresses(shop, fetch_raw)
    rugs, sized = [], 0
    for url in addresses:
        size = next(iter(sizes(url.rsplit("/", 1)[-1].replace("cm", ""))), None)
        sized += bool(size)
        if not size or not wanted(size):
            continue
        try:
            page = fetch(url)
        except Exception as e:
            if http_status(e) in (404, 410):  # sold and taken down since the sitemap was made
                continue
            raise
        data, text = product_data(page), plain(page)
        offer = data.get("offers") or {}
        offer = offer[0] if isinstance(offer, list) else offer
        image = data.get("image") or meta(page, "og:image")
        image = image[0] if isinstance(image, list) else image
        name = data.get("name") or meta(page, "og:title") or url.rsplit("/", 1)[-1]
        stock = str(offer.get("availability") or "")
        gone = re.search(r"OutOfStock|SoldOut|Discontinued", stock) or re.search(r"GERESERVEERD|VERKOCHT|niet op voorraad", text[:9000])
        rugs.append({"url": url, "title": name, "size": size, "image": image, "available": not gone,
                     "price": number(offer.get("price") or offer.get("lowPrice") or meta(page, "product:price:amount")),
                     "mm": thickness(text), "about": url + " " + name})
    return rugs, sized


def read_shopify(shop, fetch, fetch_raw, wanted):
    rugs, sized = [], 0
    for page in range(1, 41):
        products = json.loads(fetch(f"{shop['base']}/products.json?limit=250&page={page}&country=NL"))["products"]
        for p in products:
            body = plain(p.get("body_html"))
            for v in p.get("variants") or []:
                size = next(iter(sizes(v["title"]) or sizes(p["title"]) or sizes(body)), None)
                sized += bool(size)
                if size and wanted(size):
                    images = p.get("images") or []
                    rugs.append({"url": f"{shop['base']}/products/{p['handle']}", "title": p["title"], "size": size,
                                 "image": images[0]["src"] if images else None, "available": v.get("available", True),
                                 "price": number(v.get("price")), "mm": thickness(body),
                                 "about": f"{p['title']} {p.get('product_type')} {p.get('tags')}"})
        if len(products) < 250:
            break
    return rugs, sized


def read_woo(shop, fetch, fetch_raw, wanted):
    rugs, sized = [], 0
    for page in range(1, 61):
        products = json.loads(fetch(f"{shop['base']}/wp-json/wc/store/v1/products?per_page=100&page={page}"))
        for p in products:
            facts = {a["name"].lower(): ", ".join(t["name"] for t in a.get("terms") or []) for a in p.get("attributes") or []}
            details = " ".join(f"{k}: {v}" for k, v in facts.items())
            size = next(iter(sizes(p["name"]) or sizes(details)), None)
            sized += bool(size)
            if size and wanted(size):
                cents = number(p["prices"]["price"])
                rugs.append({"url": p["permalink"], "title": html.unescape(p["name"]), "size": size,
                             "image": p["images"][0]["src"] if p.get("images") else None, "available": p.get("is_in_stock", True),
                             "price": cents / 10 ** p["prices"]["currency_minor_unit"] if cents else None,
                             "mm": thickness(details) or thickness(plain(p.get("description"))),
                             "about": f"{p['name']} {details}"})
        if len(products) < 100:
            break
    return rugs, sized


READERS = {"sitemap": read_sitemap, "shopify": read_shopify, "woo": read_woo}


def raw_fetcher():
    """Sitemaps are sometimes gzip files, which the ordinary page reader can't open."""
    import time
    import requests

    def fetch_raw(url):
        time.sleep(1)
        r = requests.get(url, headers={"User-Agent": run.USER_AGENT}, timeout=60)
        r.raise_for_status()
        return gzip.decompress(r.content).decode("utf8", "replace") if r.content[:2] == b"\x1f\x8b" else r.text
    return fetch_raw


def main(fetch, fetch_raw, today, settings):
    target, close = settings["target_cm"], settings["close_cm"]
    before = run.load(OUT, {"shops": [], "rugs": []})
    old, old_shops = {r["id"]: r for r in before["rugs"]}, {s["id"]: s for s in before["shops"]}
    shops, rugs = [], []
    for shop in settings["shops"]:
        row = {"id": shop["id"], "name": shop["name"], "url": shop["base"]}
        try:
            found, sized = READERS[shop["reader"]](shop, fetch, fetch_raw, lambda s: gap(s, target) <= close)
            if not sized:
                raise RuntimeError("no rug sizes found, the shop's website may have changed")
            row.update(status="ok", checked=sized, last_ok=today)
        except Exception as e:  # one broken shop must not stop the others: keep showing what we had
            traceback.print_exc()
            row.update(status="error", checked=old_shops.get(shop["id"], {}).get("checked", 0), error=f"{type(e).__name__}: {e}"[:200],
                       last_ok=old_shops.get(shop["id"], {}).get("last_ok"))
            rugs += [r for r in before["rugs"] if r["shop"] == shop["id"]]
            found = []
        shops.append(row)
        left = {"sold": 0, "no price": 0, "round": 0}
        for r in found:
            cost = shipping(shop, r["price"]) if r["price"] else None
            reason = ("sold" if not r["available"] else "round" if NOT_RECTANGLE.search(r["about"]) else "no price" if cost is None else None)
            if reason:
                left[reason] += 1
                if reason == "no price":
                    print(f"  no price: {r['url']}")
                continue
            rid = f"{shop['id']}:{r['url']}:{r['size'][0]}x{r['size'][1]}"
            rugs.append({"id": rid, "shop": shop["id"], "title": r["title"], "url": r["url"], "image": r["image"],
                         "size": sorted(r["size"]), "off": gap(r["size"], target), "over": too_big(r["size"], target), "mm": r["mm"],
                         "kind": kind(r, settings["plush_mm"]),
                         "price": r["price"], "shipping": cost, "total": round(r["price"] + cost, 2),
                         "shipping_note": shop.get("shipping_note"), "first_seen": old.get(rid, {}).get("first_seen", today)})
        print(f"[{shop['id']}] {row['status']}: {row['checked']} sizes read, {len(found)} within {close} cm, left out {left}", flush=True)
    rugs.sort(key=lambda r: (r["off"], r["total"]))
    OUT.write_text(json.dumps({"generated": today, "target": target, "exact": settings["exact_cm"], "close": close,
                               "plush_mm": settings["plush_mm"], "shops": shops, "rugs": rugs}, ensure_ascii=False, indent=1), encoding="utf8")
    exact = [r for r in rugs if r["off"] <= settings["exact_cm"]]
    print(f"{len(exact)} within {settings['exact_cm']} cm, {len(rugs)} within {close} cm")
    return all(s["status"] == "error" for s in shops)


if __name__ == "__main__":
    run.USER_AGENT = "Mozilla/5.0 (personal daily design digest; one visit per day)"
    settings = json.loads(SETTINGS.read_text(encoding="utf8"))
    for a in sys.argv[1:]:  # for testing: --close=40 opens more rugs
        if a.startswith("--close="):
            settings["close_cm"] = int(a[8:])
    sys.exit(main(run.make_fetch(), raw_fetcher(), dt.datetime.now(dt.timezone.utc).date().isoformat(), settings))
