"""Weekly run: read every shop that has a reader, compare with last week, write the digest data.

Usage:
  python scraper/run.py                 # live run
  python scraper/run.py --date 2026-11-23 --fixtures tests/fixtures   # offline test
"""
import argparse
import collections
import datetime as dt
import json
import pathlib
import random
import re
import sys
import time
import types
import traceback
from urllib.parse import urlparse

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from readers import READERS, Unreachable, http_status, read_detail, is_junk_title  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOPS_FILE = ROOT / "data" / "shops.json"
STATE_FILE = ROOT / "data" / "state.json"
OUT_FILE = ROOT / "docs" / "data.json"

# Readers that see a shop's whole stock, so a missing item really has gone.
FULL_STOCK_READERS = {"shopify", "woo", "wp_posts", "lightspeed"}
DETAIL_CAP_FIRST_RUN = 40    # product pages fetched per shop on its first run (missing photos fill in on later runs)
DETAIL_CAP = 150             # ... and on later runs (new pieces, plus known ones still missing a photo)
PRICE_ON_PAGE = {"html", "wp_posts", "woo"}
PRICE_CAP = 300             # product pages opened per shop and run to look for a missing price
PRICE_MINUTES = 75          # ... and time for that per run, all shops together; the rest waits for the next run
PRICE_RECHECK_DAYS = 14     # a page that stated no price is looked at again after this
SOLD_RULES = 3              # raise when sold-detection improves: the shop's old sold stock is then dropped quietly
FEED_PATIENCE_DAYS = 7      # a shop's product feed must fail this long before its pages are read another way
SOLD_KEEP_DAYS = 60          # sold items stay on the page this long
USER_AGENT = "Mozilla/5.0 (personal weekly vintage digest; one visit per week)"

# A page some websites send instead of the one asked for, to check for robots. It is a refusal, not a piece without a price.
ROBOT_CHECK = re.compile(r"sgcaptcha|sgchallenge|robot challenge|<title>\s*(just a moment|attention required|are you a robot)", re.I)


class RobotCheck(RuntimeError):
    """Handled like a 403: the website is left alone, nothing is recorded as read."""
    response = types.SimpleNamespace(status_code=403)


# The light daily check looks for new pieces only. These readers get the newest pieces first, so they stop at the
# first page with a piece we already have. Once a week every shop is read in full, for sold pieces and price drops.
NEWEST_FIRST_READERS = {"shopify", "woo", "wp_posts"}
FULL_EVERY_DAYS = 7

# Never show these: clothes, accessories, paper ephemera, paint samples, and shop notices listed as if they were pieces.
EXCLUDE = re.compile(
    r"holiday break|^bezorgkosten\b|^shoppen zonder afspraak|"
    r"little greene|farbmuster|paint sample|"
    r"sun ?glasses|zonnebril|eyewear|t-?shirt|longsleeve|sweater|hoodie|cardigan|jumper|knitwear|"
    r"\bdress\b|\bjurk\b|trousers|\bjeans\b|\bskirt\b|blouse|\bjacket\b|\bscarf\b|\bsjaal\b|"
    r"handbag|\bpurse\b|sneakers|\bshoes\b|schoenen|jewel(le)?ry(?!\s*(box|cabinet|chest|case|stand|kist|kast|doos))|sieraden(?!kist|kast|doos)|earrings|necklace|bracelet|"
    r"postcards?|ansichtkaart|apparel|clothing|kleding", re.I)

TYPES = [  # checked in this order; first match wins
    ("Lighting", r"lamp|light|lighting|verlichting|pendant|hanglamp|sconce|chandelier|kroonluchter|luminaire|lampen"),
    ("Seating", r"chair|stoel|fauteuil|armchair|sofa|\bbank\b|banken|bench|stool|kruk|lounge|seating|zetel|chaise|daybed|poef|pouf|zitmeubel"),
    ("Tables & desks", r"table|tafel|desk|bureau|trolley|console|bijzettafel|salontafel|eettafel"),
    ("Storage", r"cabinet|kast|sideboard|dressoir|dresser|ladekast|drawer|shel(f|ves|ving)|\brek\b|bookcase|wardrobe|credenza|secretaire|storage|commode|wandmeubel|bar\b"),
    ("Decor & art", r"vase|vaas|ceramic|keramiek|mirror|spiegel|\bart\b|painting|schilderij|print|poster|sculpture|beeld|rug|tapijt|kleed|object|bowl|schaal|glass|glas|silver|zilver|decorati|bookend|clock|klok|textile|candle|kandelaar|tray|dienblad"),
]


OUT_OF_STOCK = re.compile(r"\s*\b(out of stock|sold out|uitverkocht|niet op voorraad)\b\s*", re.I)


def bigger_image(url, rule=None):
    """Ask the shop's image server for a larger photo where its address allows it.
    rule: how to address this shop's photos, set by check.py when the normal way fails."""
    if not url or rule == "as_is":
        return url
    if rule == "no_size":
        return url.split("?")[0]
    if rule == "wp_copy":  # the copy on WordPress's own image server, which these shops' pages share
        return "https://i0.wp.com/" + re.sub(r"^https?://", "", url.split("?")[0]) + "?w=700&ssl=1"
    if "wixstatic.com" in url:  # Wix: small, deliberately blurred thumbnails
        return re.sub(r"/v1/fill/[^/]+/", "/v1/fill/w_600,h_750,al_c,q_85,enc_auto/", url)
    if "/wp-content/uploads/" in url:  # WordPress: drop the -300x300 thumbnail suffix
        return re.sub(r"-\d{2,4}x\d{2,4}(?=\.(jpe?g|png|webp)\b)", "", url, flags=re.I)
    if "cdn.shopify.com" in url and "width=" not in url:
        return url + ("&" if "?" in url else "?") + "width=700"
    if "squarespace-cdn.com" in url and "format=" not in url:
        return url + ("&" if "?" in url else "?") + "format=750w"
    return url


def classify(*texts):
    text = " ".join(t or "" for t in texts).lower()
    for name, pattern in TYPES:
        if re.search(pattern, text):
            return name
    return "Other"


def make_fetch(fixtures=None, delay=1.0):
    if fixtures:
        fixtures = pathlib.Path(fixtures)
        index = json.loads((fixtures / "index.json").read_text())

        def fetch(url):
            if url not in index:
                raise RuntimeError(f"no fixture for {url}")
            return (fixtures / index[url]).read_text(encoding="utf8")
        return fetch

    import requests
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    silent, limited = {}, {}  # per website: failed connections / "too many requests" answers in a row

    def fetch(url):
        """One page. A dropped connection gets a second try; a refusal (403, 429) never does.
        A website that keeps failing is left alone for the rest of this pass."""
        host = urlparse(url).netloc
        if limited.get(host, 0) >= 3:
            raise RuntimeError(f"429: {host} asked us to slow down, so it is left alone for today")
        if silent.get(host, 0) >= 3:
            raise Unreachable(f"{host} didn't answer")
        for attempt in (1, 2):
            time.sleep(delay if attempt == 1 else 10)
            try:
                r = session.get(url, timeout=30)
                break
            except (requests.ConnectionError, requests.Timeout) as e:
                silent[host] = silent.get(host, 0) + 1
                print(f"  no answer from {host} (try {attempt}): {type(e).__name__}: {str(e)[-160:]}")
                if attempt == 2:
                    raise Unreachable(f"{host} didn't answer ({type(e).__name__})") from e
        silent[host] = 0
        checked = len(r.text) < 20000 and ROBOT_CHECK.search(r.text)
        limited[host] = limited.get(host, 0) + 1 if r.status_code == 429 or checked else 0
        r.raise_for_status()
        if checked:
            raise RobotCheck(f"{host} sent a robot check instead of the page")
        return r.text
    fetch.forget = silent.clear
    return fetch


def load(path, default):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def site_path(url):
    u = urlparse(url)
    return u.netloc.lower().removeprefix("www."), u.path.rstrip("/"), u.query


def implausible(price, title):
    """Under € 5, or the year that ends the piece's name stuck to its price: "Denmark 1960" + 125 = 960125."""
    year = re.search(r"\b(?:1[89]|20)\d\d$", title or "")
    return price < 5 or bool(year and price >= 100000 and f"{price:.0f}".startswith(year.group(0)[1:]))


def newest_first(reader):
    """Whether this shop's feed is sorted by date. A shop's hand-picked collections or own sorting may not be."""
    return reader.get("type") in NEWEST_FIRST_READERS and not reader.get("collections") and "orderby" not in reader.get("params", "")


def run(today, fetch, only=None, full=None):
    shops = load(SHOPS_FILE, {})["shops"]
    state = load(STATE_FILE, {"runs": [], "shops": {}, "items": {}})
    items = state["items"]
    price_seconds = 0
    if full is None:  # a full check is due, or only a few shops were asked for by hand
        last = state.get("last_full")
        full = bool(only) or not last or (dt.date.fromisoformat(today) - dt.date.fromisoformat(last)).days >= FULL_EVERY_DAYS
    print("Full check: every piece in every shop" if full else f"Light check: new pieces only (last full check {state.get('last_full')})")

    queue = [s for s in shops if not only or s["id"] in only]
    second_try = set()
    for shop in queue:  # shops that didn't answer are added to the end for one more try
        reader = shop.get("reader")
        if not reader:
            continue
        if shop["id"] in second_try and hasattr(fetch, "forget"):
            fetch.forget()
            time.sleep(20)
        sid = shop["id"]
        sstate = state["shops"].setdefault(sid, {"baseline_done": False})
        first_run = not sstate["baseline_done"]
        rules = shop.get("rules", SOLD_RULES)  # raised for one shop when the way it is read improves
        new_rules = sstate.get("sold_rules") != rules
        if reader["type"] != "auto":
            sstate.pop("detected", None)  # set by hand in shops.json since
        actual = sstate.get("detected") or reader
        shop.pop("_known", None)
        light = not full and not first_run and newest_first(actual)
        if not full and not first_run and (light or actual["type"] in ("spazio_leone", "gagarin")):
            shop["_known"] = {k.split(":", 1)[1] for k, v in items.items() if v["shop"] == sid and v["status"] == "live"}
        try:
            if reader["type"] == "auto" and sstate.get("detected"):
                try:
                    found = READERS[sstate["detected"]["type"]](dict(shop, reader=sstate["detected"]), fetch)
                except Exception as e:
                    if isinstance(e, Unreachable) or http_status(e) in (403, 429):
                        raise  # the website itself is the problem, not our saved way of reading it
                    found = READERS["auto"](shop, fetch)
                    # A product feed that is down for a moment is not a new website. Reading the homepage instead
                    # gives a handful of pieces under other ids, shown twice and as new (Nuvintage, 2026-12-30).
                    ok = sstate.get("last_ok")
                    if sstate["detected"]["type"] in FULL_STOCK_READERS and shop["_detected"]["type"] == "html" \
                            and ok and (dt.date.fromisoformat(today) - dt.date.fromisoformat(ok)).days < FEED_PATIENCE_DAYS:
                        shop.pop("_detected")
                        raise e
            else:
                found = READERS[reader["type"]](shop, fetch)
            if shop.get("_detected"):
                sstate["detected"] = shop.pop("_detected")
            if reader["type"] == "auto":
                reader = sstate.get("detected", reader)
        except Exception as e:  # one broken shop must not stop the others
            if isinstance(e, Unreachable) and sid not in second_try:
                print(f"[{sid}] {e}; trying again at the end")
                second_try.add(sid)
                queue.append(shop)
                continue
            message = str(e) if isinstance(e, Unreachable) else f"{type(e).__name__}: {e}"
            if isinstance(e, json.JSONDecodeError):
                message = "The website sent a web page instead of its product list"
            sstate.update(status="error", error=message[:300], unreachable=isinstance(e, Unreachable), last_run=today)
            print(f"[{sid}] ERROR {e}")
            traceback.print_exc()
            continue

        if reader["type"] == "html" and new_rules:
            # Older versions could read a delivery cost as the price: one amount on many pieces. Read those again.
            mine = [v for v in items.values() if v["shop"] == sid and v["status"] == "live" and v.get("price")]
            count = collections.Counter(v["price"] for v in mine)
            for v in mine:
                year = 1800 <= v["price"] < 2100 and re.search(rf"\b{v['price']:.0f}\b", v["title"])  # "Italy 1977" once read as € 1977
                if year or count[v["price"]] >= max(5, 0.08 * len(mine)):
                    v.update(price=None, price_checked=None, price_history=[[today, None]])

        if reader["type"] == "html":
            for v in items.values():  # unlikely prices are read again from the piece's own page
                if v["shop"] == sid and v["status"] == "live" and v.get("price") and \
                        (implausible(v["price"], v["title"]) or (v["price"] <= 10 and not v.get("price_checked"))):
                    v.update(price=None, price_checked=None, price_history=[[today, None]])

        # Fetch product pages for items we have not seen before, then for known ones still without a price.
        cap = reader.get("detail_cap") or (DETAIL_CAP_FIRST_RUN if first_run else DETAIL_CAP)
        fetched = 0
        for it in found:
            iid = f"{sid}:{it['key']}"
            known = items.get(iid)
            bad_title = known is not None and is_junk_title(known.get("title"))
            needs = it.pop("_needs_detail", False) or not it.get("image") or bad_title
            if not needs:
                continue
            if known:  # known item: reuse what we stored
                for k in ("title", "image", "price"):
                    if k == "title" and bad_title:
                        continue
                    it[k] = it.get(k) or known.get(k)
                if it.get("image") and not bad_title:
                    continue  # otherwise fetch its page again for a photo or a proper title
            if fetched >= cap:
                continue
            try:
                it.update(read_detail(it["url"], fetch))
                it["_read"] = True  # only a page that opened: one that failed says nothing about the price
            except Exception as e:
                print(f"[{sid}] detail failed {it['url']}: {e}")
            fetched += 1

        # Readers that build their list from listing pages never see a price there: open the page for it.
        # Shops with a product feed can still keep a price or a sold notice only on the page itself.
        if reader["type"] in PRICE_ON_PAGE:
            def due(it):
                known = items.get(f"{sid}:{it['key']}") or {}
                if known.get("sold_page") or (it.get("_stock_unknown") and known.get("status") == "sold"):
                    return False
                last = known.get("price_checked")
                if it.get("price_note"):
                    return False
                again = new_rules and not known.get("price_note")
                return not (it.get("price") or known.get("price") or it.get("_read")) and it.get("available", True) \
                    and (not last or again or (dt.date.fromisoformat(today) - dt.date.fromisoformat(last)).days >= PRICE_RECHECK_DAYS)
            queue_price = [it for it in found if due(it)]
            if light:  # only the newest pieces were read: older ones still waiting for a price come from our own list
                have = {it["key"] for it in found}
                queue_price += [it for it in ({"key": k.split(":", 1)[1], "url": v["url"], "title": v["title"], "image": v.get("image"),
                                               "price": None, "available": True, "category": None, "_ours": True}
                                              for k, v in items.items() if v["shop"] == sid and v["status"] == "live")
                                if it["key"] not in have and due(it)]
            random.Random(today).shuffle(queue_price)
            began = time.time()
            for it in queue_price[:PRICE_CAP]:
                if price_seconds + time.time() - began > PRICE_MINUTES * 60:
                    print(f"[{sid}] price time used up for today; the rest follows at the next run")
                    break
                try:
                    page = read_detail(it["url"], fetch, strict=reader["type"] != "html")
                except Exception as e:
                    print(f"[{sid}] price page failed {it['url']}: {e}")
                    if http_status(e) == 429 or isinstance(e, Unreachable):
                        break
                    continue
                it["_read"] = True
                it.update({k: page[k] for k in ("price", "price_note", "available", "image") if k in page and (k != "image" or not it.get("image"))})
                fetched += 1
                if it.pop("_ours", None):
                    found.append(it)
            price_seconds += time.time() - began
            if queue_price:
                got = sum(1 for it in queue_price if it.get("price") or it.get("price_note"))
                print(f"[{sid}] {len(queue_price)} pieces without a price: {got} found on their pages")

        for it in found:
            if it.get("title"):
                it["title"] = re.sub(r"\s*\(stock:\s*\d+\)", "", it["title"]).strip()
                # "Teak lamp | Volt Design Gallery" -> "Teak lamp"
                it["title"] = re.sub(rf"\s+[|–—-]\s+{re.escape(shop['name'])}(\s\w+)?$", "", it["title"], flags=re.I)
                if re.match(r"(sold|verkocht)\b", it["title"], re.I):  # e.g. Tussenin names sold pieces "SOLD"
                    it["available"] = False
                if OUT_OF_STOCK.search(it["title"]):  # e.g. Deja Vintage: "... Out of stock"
                    it["available"] = False
                    it["title"] = OUT_OF_STOCK.sub("", it["title"]).strip(" -|·")
        found = [it for it in found if not EXCLUDE.search(f"{it.get('title', '')} {it.get('category', '')}")]
        live_ids = set()
        for it in found:
            iid = f"{sid}:{it['key']}"
            prev = items.get(iid)
            if prev is None:
                if not it.get("available", True):
                    continue  # already sold when we first saw it: not news
                items[iid] = {
                    "shop": sid, "title": it.get("title") or "Untitled", "url": it["url"],
                    "image": it.get("image"), "price": it.get("price"), "price_note": it.get("price_note"),
                    "type": classify(it.get("category"), it.get("title"), it.get("url")),
                    "first_seen": today, "last_seen": today, "status": "live",
                    "baseline": first_run or new_rules, "price_history": [[today, it.get("price")]],
                    "price_checked": today if it.get("_read") else None,
                }
                live_ids.add(iid)
                continue
            if not it.get("available", True):
                if prev["status"] == "live":
                    prev["sold_page"] = bool(it.get("_read"))  # its own page says so; the listing page may not
                    # From the shop's archive, sold before we ever saw it: not news, just drop it.
                    archive = prev.get("baseline") and ((new_rules and (rules == SOLD_RULES or not prev.get("price")))
                                                                    or not (prev.get("price") or prev.get("price_checked")))
                    prev.update(status="gone") if archive else prev.update(status="sold", sold_on=today)
                continue
            if it.get("_stock_unknown") and prev["status"] == "sold":
                continue  # this list doesn't say whether it is back in stock
            if prev.get("sold_page") and not it.get("_read"):
                prev["last_seen"] = today
                continue
            live_ids.add(iid)
            if it.get("_read"):
                prev["price_checked"] = today
            if prev["status"] != "live":  # came back
                prev["status"] = "live"
                prev.pop("sold_on", None)
            if it.get("price") and prev.get("price") and it["price"] != prev["price"]:
                prev["price_history"].append([today, it["price"]])
            keep_title = reader["type"] in ("html", "instagram_embed") and not is_junk_title(prev.get("title")) and prev.get("title") != "Untitled"
            prev.update(last_seen=today, url=it["url"],
                        title=prev["title"] if keep_title else (it.get("title") or prev["title"]),
                        image=it.get("image") or prev.get("image"),
                        price=it.get("price") or (None if it.get("_read") else prev.get("price")),
                        price_note=it.get("price_note") or prev.get("price_note"))

        if light:  # only the newest pieces were read, so a missing one says nothing
            sstate.update(status="ok", error=None, unreachable=False, last_ok=today, last_run=today)
            print(f"[{sid}] {len(live_ids)} newest read, detail pages fetched: {fetched}")
            continue

        # Items that have disappeared.
        last_count = 0 if new_rules else sstate.get("last_count") or 0
        looks_broken = last_count and len(live_ids) < 0.6 * last_count
        warning = None
        if looks_broken:
            warning = f"Found {len(live_ids)} items, last time {last_count}. Disappearances ignored this week."
        listed = {site_path(items[i]["url"]) for i in live_ids}
        hosts = {p[0] for p in listed}
        for iid, prev in items.items():
            if prev["shop"] != sid or prev["status"] != "live" or iid in live_ids or looks_broken:
                continue
            if site_path(prev["url"]) in listed or (listed and site_path(prev["url"])[0] not in hosts):
                prev.update(status="gone")  # still for sale under another id, or never a piece (a share button): not sold
            elif reader["type"] in FULL_STOCK_READERS:
                prev.update(status="sold", sold_on=today)
            else:
                prev.update(status="gone")  # only partial listing: can't tell sold from moved

        sstate.update(sold_rules=rules, baseline_done=True, status="ok", error=None, warning=warning,
                      unreachable=False, last_ok=today, last_run=today, last_count=len(live_ids))
        print(f"[{sid}] {len(live_ids)} live, detail pages fetched: {fetched}")

    for v in items.values():  # e.g. paint samples stored before they were left out: not stock, and not sold either
        if v["status"] != "gone" and EXCLUDE.search(v.get("title") or ""):
            v["status"] = "gone"

    if full and not only:
        state["last_full"] = today
    if today not in state["runs"]:
        state["runs"].append(today)

    # Drop long-sold items from the state so it doesn't grow for ever.
    cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=SOLD_KEEP_DAYS)).isoformat()
    state["items"] = {k: v for k, v in items.items()
                      if not (v["status"] in ("sold", "gone") and (v.get("sold_on") or v["last_seen"]) < cutoff)}

    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=0), encoding="utf8")
    write_page_data(shops, state, today)


def write_page_data(shops, state, today):
    shop_rows = []
    last_read = {}  # for shops last read before last_ok was recorded
    for it in state["items"].values():
        last_read[it["shop"]] = max(last_read.get(it["shop"], ""), it["last_seen"])
    for s in shops:
        st = state["shops"].get(s["id"], {})
        shop_rows.append({
            "id": s["id"], "name": s["name"], "town": s["town"], "country": s.get("country", "Netherlands"), "zone": s["zone"],
            "km": s["km_from_dam"], "website": s["website"], "covered": bool(s.get("reader")),
            "status": st.get("status"), "error": st.get("error"), "warning": st.get("warning"),
            "unreachable": st.get("unreachable", False), "last_ok": st.get("last_ok") or last_read.get(s["id"]),
            "count": st.get("last_count"), "note": s.get("note"), "design_icons": bool(s.get("design_icons")),
        })
    reader_of = {s["id"]: (state["shops"].get(s["id"], {}).get("detected") or s.get("reader") or {}).get("type") for s in shops}
    fixed_rule = {s["id"]: s.get("image_rule") for s in shops}
    out_items = []
    for iid, it in state["items"].items():
        if it["status"] == "gone":
            continue
        rule = fixed_rule.get(it["shop"]) or state["shops"].get(it["shop"], {}).get("image_rule")
        image = it.get("image_fix") if it.get("image_fix_for") == it.get("image") and it.get("image_fix") else bigger_image(it.get("image"), rule)
        hist = [p for _, p in it.get("price_history", []) if p]
        out_items.append({
            "id": iid, "shop": it["shop"], "title": it["title"], "url": it["url"], "image": image, "thumb": it.get("image") if image != it.get("image") and rule is None else None,
            "price": it.get("price"), "price_note": it.get("price_note"), "type": it["type"], "first_seen": it["first_seen"],
            "price_read": bool(it.get("price") or it.get("price_note") or it.get("price_checked") or reader_of.get(it["shop"]) not in PRICE_ON_PAGE),
            "baseline": it.get("baseline", False), "status": it["status"], "sold_on": it.get("sold_on"),
            "was": max(hist) if len(hist) > 1 and it.get("price") and max(hist) > it["price"] else None,
            "price_changed": it["price_history"][-1][0] if len(it.get("price_history", [])) > 1 else None,
        })
    OUT_FILE.parent.mkdir(exist_ok=True)
    OUT_FILE.write_text(json.dumps({"generated": today, "last_full": state.get("last_full"), "runs": state["runs"], "shops": shop_rows,
                                    "items": out_items}, ensure_ascii=False), encoding="utf8")
    print(f"wrote {len(out_items)} items to {OUT_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--fixtures")
    ap.add_argument("--only", default="", help="comma-separated shop ids; default is every shop")
    ap.add_argument("--full", action="store_true", help="read every shop in full now, not just once a week")
    ap.add_argument("--light", action="store_true", help="look for new pieces only")
    args = ap.parse_args()
    run(args.date, make_fetch(args.fixtures, delay=0 if args.fixtures else 1.0),
        only={x.strip() for x in args.only.split(",") if x.strip()},
        full=True if args.full else False if args.light else None)
