"""Europe-wide designer watch on vntg.com.

VNTG lists pieces from dealers across Europe. Its designer pages sit behind a bot check,
so this reads VNTG's public sitemap instead: every listing's address contains its title,
which is enough to spot candidate designers. Only those candidates' pages are opened, and
each page's own fields (Designer, Period, Price, Location, Status) decide whether it's kept.

Settings live in data/watch.json.
"""
import json
import re
import unicodedata

from bs4 import BeautifulSoup

SITE = "https://www.vntg.com"
SITEMAP_INDEX = SITE + "/sitemap.xml"
SHOP_ID = "vntg-europe"
NEW_PAGE_CAP = 300       # candidate pages opened per run (newest first); the rest wait for the next run
RECHECK_CAP = 120        # kept pieces re-opened per run to catch sales
RECHECK_DAYS = 7         # ... each one at most this often
SCAN_FILES = 2           # how many of the newest sitemap files to read

EUROPE = {
    "albania", "andorra", "austria", "belgium", "bosnia and herzegovina", "bulgaria", "croatia", "cyprus",
    "czech republic", "czechia", "denmark", "estonia", "finland", "france", "germany", "greece", "hungary",
    "iceland", "ireland", "italy", "latvia", "liechtenstein", "lithuania", "luxembourg", "malta", "monaco",
    "montenegro", "netherlands", "north macedonia", "norway", "poland", "portugal", "romania", "san marino",
    "serbia", "slovakia", "slovenia", "spain", "sweden", "switzerland", "united kingdom", "uk", "england",
    "scotland", "wales",
}


def norm(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    text = text.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def name_keys(designer):
    """Ways a designer's name shows up in a listing title, normalised.
    'Afra & Tobia Scarpa' -> afra and tobia scarpa, afra scarpa, tobia scarpa."""
    keys = {norm(designer)}
    parts = [p.strip() for p in re.split(r"\s*&\s*|,\s*|\s+and\s+", designer) if p.strip()]
    if len(parts) > 1:
        surname = parts[-1].split()[-1] if " " in parts[-1] else ""
        for p in parts:
            if " " not in p and surname:
                p = f"{p} {surname}"
            keys.add(norm(p))
    return {k for k in keys if len(k.split()) >= 2}  # never match on a lone surname


class Matcher:
    def __init__(self, cfg):
        self.cfg = cfg
        self.keys = []
        for d in cfg["designers"]:
            for k in name_keys(d):
                self.keys.append((re.compile(r"\b" + re.escape(k) + r"\b"), d))
        self.copy = [re.compile((r"\w" if w.startswith("-") else r"(^|\W)") + re.escape(w.lower()) + r"(\W|$)")
                     for w in cfg["copy_words"]]
        self.icons = [(w, re.compile(r"\b" + re.escape(norm(w)) + r"\b"))
                      for group, words in cfg["icons"].items() if not group.startswith("_") for w in words]
        self.periods = [norm(p) for p in cfg["periods_skipped"]]

    def designer_in(self, text):
        t = norm(text)
        for rx, d in self.keys:
            if rx.search(t):
                return d
        return None

    def reject_reason(self, info):
        """Why a listing page fails the filters, or None to keep it."""
        title = info.get("title") or ""
        text = f"{title} {info.get('model') or ''}".lower()
        if info.get("status") and not info["status"].lower().startswith("available"):
            return "not available"
        if any(rx.search(text) for rx in self.copy):
            return "copy or reissue"
        if any(re.search(rx.pattern + r" style\b", norm(title)) for rx, _ in self.keys):  # "Pierre Chapo style"
            return "copy or reissue"
        for w, rx in self.icons:
            if rx.search(norm(text)):
                return f"icon: {w}"
        if norm(info.get("period")) in self.periods:
            return "recent production"
        if info.get("price") is None:
            if self.cfg.get("skip_price_on_request", True):
                return "price on request"
        elif info["price"] > self.cfg["price_cap_eur"]:
            return "over price cap"
        if info.get("country") and norm(info["country"]) not in EUROPE:
            return "outside Europe"
        return None


def sitemap_files(fetch):
    """The newest item sitemaps. The index lags behind, so look for later files too."""
    soup = BeautifulSoup(fetch(SITEMAP_INDEX), "html.parser")
    nums = sorted(int(m.group(1)) for loc in soup.find_all("loc")
                  if (m := re.search(r"items_(\d+)\.php", loc.get_text())))
    files = [f"{SITE}/theme/sitemaps/items_{n}.php" for n in nums]
    n = nums[-1] if nums else 0
    while True:
        n += 25000
        url = f"{SITE}/theme/sitemaps/items_{n}.php"
        try:
            body = fetch(url)
        except Exception:
            break
        if "<loc" not in body:
            break
        files.append(url)
    return files[-SCAN_FILES:]


ITEM_URL = re.compile(r"^https://www\.vntg\.com/(\d+)/([^/]+)/$")


def sitemap_items(fetch, files):
    """(id, url, slug words) for every listing in the given sitemap files, newest first."""
    out = {}
    for f in files:
        for loc in re.findall(r"<loc>([^<]+)</loc>", fetch(f)):
            m = ITEM_URL.match(loc.strip())
            if m:
                out[int(m.group(1))] = (loc.strip(), m.group(2).replace("-", " "))
    return [(i, *out[i]) for i in sorted(out, reverse=True)]


def field(soup, key):
    el = soup.find(id=f"item_{key}")
    if not el:
        return None
    spans = el.find_all("span", recursive=False)
    return (spans[-1] if spans else el).get_text(" ", strip=True) or None


def read_item(url, fetch):
    html = fetch(url)
    if "Performing security verification" in html or "cf-challenge" in html:
        raise PermissionError("VNTG bot check")
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    img = soup.select_one("#item_image img")
    price_text = field(soup, "price") or ""
    m = re.search(r"€\s*([\d.,]+)", price_text)
    price = float(re.sub(r"[.,](?=\d{3}\b)", "", m.group(1)).replace(",", ".")) if m else None
    crumbs = soup.select("#item_description h2 a")
    return {
        "title": h1.get_text(" ", strip=True) if h1 else None,
        "image": img["src"] if img and img.get("src") else None,
        "price": price,
        "status": field(soup, "status"),
        "designer": field(soup, "designer"),
        "producer": field(soup, "producer"),
        "model": field(soup, "model"),
        "period": field(soup, "period"),
        "dealer": field(soup, "dealer"),
        "country": field(soup, "location"),
        "category": " ".join(a.get_text(" ", strip=True) for a in crumbs),
    }


def run_watch(state, today, fetch, cfg, classify, log=print):
    """Add new matching pieces to state['items'] and update kept ones. Returns a status dict."""
    matcher = Matcher(cfg)
    items = state["items"]
    w = state.setdefault("watch", {"seen": {}, "baseline_max_id": None})
    seen = w["seen"]  # listing id -> "kept" or the reason it was skipped

    files = sitemap_files(fetch)
    listings = sitemap_items(fetch, files)
    if not listings:
        raise RuntimeError("VNTG sitemap had no listings")
    first_run = w["baseline_max_id"] is None
    if first_run:
        w["baseline_max_id"] = listings[0][0]  # everything up to here was already for sale on day one

    candidates = [(i, url, slug, d) for i, url, slug in listings
                  if str(i) not in seen and (d := matcher.designer_in(slug))]
    opened = kept = 0
    for i, url, slug, d in candidates[:NEW_PAGE_CAP]:
        info = read_item(url, fetch)
        opened += 1
        # Trust VNTG's own Designer field when it's filled in: it rules out "in the style of" listings.
        if info.get("designer"):
            d = matcher.designer_in(info["designer"])
            if not d:
                seen[str(i)] = "designer field doesn't match"
                continue
        info["designer_match"] = d
        reason = matcher.reject_reason(info)
        if reason:
            seen[str(i)] = reason
            continue
        seen[str(i)] = "kept"
        kept += 1
        items[f"{SHOP_ID}:{i}"] = {
            "shop": SHOP_ID, "title": info["title"] or slug, "url": url, "image": info["image"],
            "price": info["price"], "type": classify(info["category"], info["title"]),
            "designer": d, "country": info["country"], "dealer": info["dealer"],
            "first_seen": today, "last_seen": today, "last_checked": today, "status": "live",
            "baseline": i <= w["baseline_max_id"], "price_history": [[today, info["price"]]],
        }

    # Re-open kept pieces now and then, to catch sales and price changes.
    rechecked = 0
    due = sorted((it for k, it in items.items() if it["shop"] == SHOP_ID and it["status"] == "live"
                  and it.get("last_checked", "") <= _days_ago(today, RECHECK_DAYS)),
                 key=lambda it: it.get("last_checked", ""))
    for it in due[:RECHECK_CAP]:
        info = read_item(it["url"], fetch)
        rechecked += 1
        it["last_checked"] = today
        if info.get("status") and not info["status"].lower().startswith("available"):
            it.update(status="sold", sold_on=today)
            continue
        it["last_seen"] = today
        if info["price"] and it.get("price") and info["price"] != it["price"]:
            it["price_history"].append([today, info["price"]])
            it["price"] = info["price"]

    waiting = max(0, len(candidates) - NEW_PAGE_CAP)
    log(f"[{SHOP_ID}] {len(listings)} listings in sitemap, {len(candidates)} new candidates, "
        f"opened {opened}, kept {kept}, rechecked {rechecked}, waiting {waiting}")
    live = sum(1 for it in items.values() if it["shop"] == SHOP_ID and it["status"] == "live")
    return {"count": live, "waiting": waiting}


def _days_ago(today, n):
    import datetime as dt
    return (dt.date.fromisoformat(today) - dt.timedelta(days=n)).isoformat()


def load_config(path):
    return json.loads(path.read_text(encoding="utf8"))
