"""Daily run for the separate design shops page (docs/design-shops/): what each design shop has listed in the last 30 days.

A shop marked "paused" in data/new_in_shops.json is skipped and left off the page. Béton Brut runs on
WordPress and 8 Holland Street on a custom site; both have their own reader below. The other shops run on Shopify, whose public product feed is sorted newest first and dates every
listing, so there is no need to read the whole shop. Prices are requested for the Netherlands:
without that, Shopify can answer GitHub's servers (outside Europe) in another currency.
"""
import datetime as dt
import json
import re
import sys
import traceback
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

import run
from readers import http_status

SHOPS_FILE = run.ROOT / "data" / "new_in_shops.json"
STATE_FILE = run.ROOT / "data" / "new_in_state.json"   # {shop: {product id: date first listed}}
OUT_FILE = run.ROOT / "docs" / "new_in.json"
KEEP_DAYS = 30
SPAZIO = "spazio-leone-london"
MAX_PAGES = 12              # 3,000 listings; reaching this is reported on the page
RELISTED_AFTER_DAYS = 365   # made in the shop's system this long before going online = relisted

NOT_HOMEWARE = re.compile(r"\bsocks?\b|loungewear|pyjama|pajama|\brobes?\b|slippers|gift ?card|cadeaubon", re.I)
TYPES = [  # the shop's own product type is tried first, then the title; first match wins
    ("Textiles & rugs", r"\brugs?\b|kilim|carpet|cushion|blanket|throw|towel|textile|linen|bedding|pillow|quilt|tablecloth|bedspread|tapestry"),
    ("Tableware", r"glasses|tumbler|highball|decanter|pitcher|plate|serv(ing|eware)|cutlery|tableware|tea ?pot|coffee(?! ?table)|napkin|"
                  r"placemat|coaster|chopstick|cocktail|champagne|ice bucket|bottle|chopping|sauces|mug|\bcups?\b|dessert"),
    ("Decor & art", r"desk (set|accessor)|vide.?poche|catchall|\bframes?\b|tissue|\bbox(es)?\b|basket|waste|humidor|candle|trays?\b|umbrella"),
] + run.TYPES


def day(stamp):
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


def classify(product_type, title):
    for text in (product_type or "", title or ""):
        for name, pattern in TYPES:
            if re.search(pattern, text, re.I):
                return name
    return "Other"


def merge_versions(items):
    """Some shops list every colour or size-run as its own product: show one card, newest first."""
    out = {}
    for it in items:
        key = it["id"] if it["vintage"] else (it["brand"], it["title"].lower())
        first = out.setdefault(key, dict(it, versions=0))
        first["versions"] += 1
        prices = [p for p in (first["price"], it["price"]) if p is not None]
        first["from"] = first["from"] or it["from"] or len(set(prices)) > 1
        first["price"] = min(prices) if prices else None
        first["available"] = first["available"] or it["available"]
        first["relisted"] = first["relisted"] and it["relisted"]
    return list(out.values())


def read_shop(shop, fetch, cutoff, seen):
    items, note = {}, None
    for page in range(1, MAX_PAGES + 1):
        products = json.loads(fetch(f"{shop['base']}/products.json?limit=250&page={page}&country=NL"))["products"]
        if page == 1 and not products:
            raise RuntimeError("the product feed was empty")
        for p in products:
            pid, published = str(p["id"]), day(p["published_at"])
            first = min(seen.get(pid, "9999"), published.date().isoformat())
            if published < cutoff:
                continue
            seen[pid] = first
            tags = p.get("tags") or []
            tags = tags if isinstance(tags, list) else tags.split(",")
            title, kind, vendor = p["title"].strip(" |"), p.get("product_type") or "", p.get("vendor") or ""
            if run.EXCLUDE.search(f"{title} {kind}") or NOT_HOMEWARE.search(f"{title} {kind}"):
                continue
            variants = p.get("variants") or []
            prices = sorted({float(v["price"]) for v in variants if float(v.get("price") or 0) > 0})
            images = p.get("images") or []
            items[pid] = {
                "id": f"{shop['id']}:{pid}", "shop": shop["id"], "title": title, "brand": vendor,
                "url": f"{shop['base']}/products/{p['handle']}",
                "image": run.bigger_image(images[0]["src"]) if images else None,
                "price": prices[0] if prices else None, "from": len(prices) > 1,
                "type": classify(kind, title),
                "vintage": bool(re.search(r"\bvintage\b|antique", " ".join([kind, vendor] + tags), re.I)),
                "listed": published.isoformat(),
                "relisted": first < cutoff.date().isoformat() or (published - day(p["created_at"])).days > RELISTED_AFTER_DAYS,
                "available": any(v.get("available", True) for v in variants) if variants else True,
            }
        if len(products) < 250 or day(products[-1]["published_at"]) < cutoff:
            break
    else:
        note = f"Only the newest {MAX_PAGES * 250} listings were read"
    return merge_versions(items.values()), note


def read_beton_brut(shop, fetch, cutoff, old):
    """Béton Brut (London): dated WordPress posts. Sold pieces move to the "archive" category.
    The price is only on the piece's own page, which is read again only when the shop has changed it.
    Prices are in pounds, shown as the shop writes them and not converted."""
    api = f"{shop['base']}/wp-json/wp/v2"
    names = {c["id"]: c["slug"] for c in json.loads(fetch(f"{api}/categories?per_page=100"))}
    after = cutoff.strftime("%Y-%m-%dT%H:%M:%S")
    items = []
    for page in range(1, 6):
        posts = json.loads(fetch(f"{api}/posts?per_page=100&page={page}&after={after}"))
        for p in posts:
            cats = {names.get(c, "") for c in p.get("categories") or []}
            if not cats & {"products", "archive"} or cats <= {"products", "hire"}:
                continue  # shop news, or a piece only for hire
            iid = f"{shop['id']}:{p['id']}"
            title = BeautifulSoup(p["title"]["rendered"], "html.parser").get_text().strip()
            if run.EXCLUDE.search(title) or NOT_HOMEWARE.search(title):
                continue
            known = old.get(iid)
            if known and known.get("modified") == p["modified_gmt"]:
                image, price_note = known["image"], known["price_note"]
            else:
                soup = BeautifulSoup(fetch(p["link"]), "html.parser")
                img = soup.select_one("#single_images img[src]")
                image = run.bigger_image(img["src"]) if img else None
                price_note = next((h.get_text(" ", strip=True) for h in soup.select("#single_info h2") if "£" in h.get_text()), None)
            kind = "Seating" if "seating" in cats else "Lighting" if "lighting" in cats else classify("", title)
            items.append({
                "id": iid, "shop": shop["id"], "title": title, "brand": "", "url": p["link"], "image": image,
                "price": None, "price_note": price_note, "from": False, "versions": 1,
                "type": "Decor & art" if kind == "Other" and "art" in cats else kind,
                "vintage": "contemporary" not in cats, "listed": p["date_gmt"] + "+00:00", "modified": p["modified_gmt"],
                "relisted": False, "available": "archive" not in cats,
            })
        if len(posts) < 100:
            break
    return items, None


HOLLAND_CATEGORIES = ["Artwork", "Ceramics, Glass & Objects", "Furniture", "Lighting", "Mirrors", "Rugs & Textiles", "Homeware"]
HOLLAND_TYPES = {"Artwork": "Decor & art", "Mirrors": "Decor & art", "Lighting": "Lighting", "Rugs & Textiles": "Textiles & rugs"}
OLD_PERIOD = re.compile(r"\b1[0-9]\d\d(?:'?s)?\b|\b200[0-5]\b|\b1?\d(?:st|nd|rd|th)[ -]c(?:entury|\b)|\b20th[ -]c|"
                        r"mid[ -]century|antique|vintage|art deco|art nouveau|georgian|victorian|edwardian", re.I)


def page_data(html):
    """The data a Next.js page carries in its script tags, joined into one text."""
    parts = re.findall(r"<script[^>]*>self\.__next_f\.push\((\[1,.*?\])\)</script>", html, re.S)
    return "".join(json.loads(p)[1] for p in parts).replace('"$undefined"', "null")


def is_old(period, description):
    """The shop's own period decides; its description only when it gives no period."""
    period = "" if (period or "").lower() == "unknown" else period
    return bool(OLD_PERIOD.search(period or description or ""))


def read_holland_street(shop, fetch, cutoff, old):
    """8 Holland Street (London): each category page carries its 40 newest pieces, with the date they went online.
    The site's robots.txt closes /api/, so only the public pages are read. The period (new or vintage) is only on
    the piece's own page, which is read again only when the shop has changed it.
    Prices are in pounds, shown as the shop writes them and not converted."""
    items, full = {}, {}
    for category in HOLLAND_CATEGORIES:
        data = page_data(fetch(f"{shop['base']}/catalogue?category={quote_plus(category)}"))
        listing = json.JSONDecoder().raw_decode(data, data.index("{", data.index('"initialPage":')))[0]
        pieces = listing["objects"]
        if listing["hasMore"] and pieces and day(pieces[-1]["publishedAt"]) >= cutoff:
            full[category] = pieces[-1]["publishedAt"]  # more than 40 new pieces: older ones have dropped off this page
        for p in pieces:
            iid, kind, title = f"{shop['id']}:{p['id'].removeprefix('engine-item-')}", p["category"], p["name"].strip()
            if iid in items or day(p["publishedAt"]) < cutoff:
                continue
            if kind != "Artwork" and (run.EXCLUDE.search(title) or NOT_HOMEWARE.search(title)):
                continue
            url, changed = f"{shop['base']}/{p['slug']}", p["updatedAt"]
            known = old.get(iid)
            if known and known.get("modified") == changed:
                vintage = known["vintage"]
            else:
                try:
                    detail = page_data(fetch(url))
                    field = lambda k: json.loads((re.search(rf'"{k}":\s*(null|"(?:[^"\\]|\\.)*")', detail) or [0, "null"])[1])
                    vintage = is_old(field("period"), field("description"))
                except Exception as e:  # try this piece again tomorrow
                    print(f"  {url}: {type(e).__name__}: {e}")
                    vintage, changed = known["vintage"] if known else False, None
            images = p.get("cdnImages") or p.get("images") or []
            price = p.get("price") if p.get("showPrice") else None
            subs = p.get("subcategory") or []
            items[iid] = {
                "id": iid, "shop": shop["id"], "title": title, "brand": p.get("designer") or "", "url": url,
                "image": images[0] if images else None, "price": None, "price_note": f"£{price:,.0f}" if price else None,
                "from": False, "versions": 1, "type": HOLLAND_TYPES.get(kind) or classify(" ".join(subs), title),
                "category": kind, "vintage": vintage, "listed": p["publishedAt"], "modified": changed,
                "relisted": False, "available": p.get("availability") == "Available",
            }
    for iid, it in old.items():  # keep pieces that only dropped off a full category page
        if it["shop"] == shop["id"] and iid not in items and day(it["listed"]) >= cutoff and it["listed"] < full.get(it.get("category"), ""):
            items[iid] = it
    return list(items.values()), None


def spazio_leone(cutoff):
    """New Spazio Leone pieces, copied from the vintage digest, which already checks that shop."""
    data = run.load(run.OUT_FILE, {"shops": [], "items": []})
    shop = next((s for s in data["shops"] if s["id"] == SPAZIO), None)
    if not shop:
        return None, []
    items = [dict({k: i[k] for k in ("id", "shop", "title", "url", "image", "price", "price_note", "type")},
                  brand="", vintage=True, available=True, relisted=False, versions=1,
                  listed=i["first_seen"] + "T00:00:00+00:00", **{"from": False})
             for i in data["items"]
             if i["shop"] == SPAZIO and i["status"] == "live" and not i["baseline"]
             and i["first_seen"] >= cutoff.date().isoformat()]
    row = {"id": SPAZIO, "name": shop["name"], "town": shop["town"], "website": shop["website"],
           "status": "ok" if shop["status"] == "ok" else "error", "last_ok": shop["last_ok"],
           "note": None if shop["status"] == "ok" else "Couldn't be read"}
    return row, items


OWN_READERS = {"beton_brut": read_beton_brut, "holland_street": read_holland_street}


def main(fetch, now):
    shops = [s for s in run.load(SHOPS_FILE, {})["shops"] if not s.get("paused")]
    state = run.load(STATE_FILE, {})
    before = run.load(OUT_FILE, {"shops": [], "items": []})
    old_rows = {s["id"]: s for s in before["shops"]}
    cutoff = now - dt.timedelta(days=KEEP_DAYS)
    rows, items, failed = [], [], 0
    for shop in shops:
        row = {"id": shop["id"], "name": shop["name"], "town": shop["town"], "website": shop["base"]}
        try:
            if shop.get("reader") in OWN_READERS:
                found, note = OWN_READERS[shop["reader"]](shop, fetch, cutoff, {i["id"]: i for i in before["items"]})
            else:
                found, note = read_shop(shop, fetch, cutoff, state.setdefault(shop["id"], {}))
            row.update(status="ok", last_ok=now.date().isoformat(), note=note)
        except Exception as e:  # one broken shop must not stop the others: keep showing what we had
            traceback.print_exc()
            failed += 1
            found = [i for i in before["items"] if i["shop"] == shop["id"] and day(i["listed"]) >= cutoff]
            blocked = http_status(e) in (401, 403, 429)
            row.update(status="error", last_ok=old_rows.get(shop["id"], {}).get("last_ok"),
                       note="Blocked the check" if blocked else "Couldn't be read")
        rows.append(row)
        items += found
        print(f"[{shop['id']}] {row['status']}: {len(found)} listed in the last {KEEP_DAYS} days {row['note'] or ''}")
    row, found = spazio_leone(cutoff)
    if row:
        rows.append(row)
        items += found
        print(f"[{SPAZIO}] {len(found)} copied from the vintage digest")
    items.sort(key=lambda i: i["listed"], reverse=True)
    STATE_FILE.write_text(json.dumps(state, indent=0), encoding="utf8")
    OUT_FILE.write_text(json.dumps({"generated": now.date().isoformat(), "shops": rows, "items": items},
                                   ensure_ascii=False, indent=0), encoding="utf8")
    return failed == len(shops)


if __name__ == "__main__":
    run.USER_AGENT = "Mozilla/5.0 (personal daily design digest; one visit per day)"
    sys.exit(main(run.make_fetch(), dt.datetime.now(dt.timezone.utc)))
