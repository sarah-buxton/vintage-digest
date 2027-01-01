"""One reader per kind of shop website.

Each reader takes (shop, fetch) and returns a list of item dicts:
  key, title, url, image, price (float euros or None), category, available (bool)
`fetch(url)` returns the response text, or raises.
"""
import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

PRICE_RE = re.compile(r"(?:€|EUR)\s?(\d[\d.,\s]*)")


class Unreachable(Exception):
    """The website didn't answer (as opposed to: answered, but we couldn't read it)."""


def http_status(e):
    return getattr(getattr(e, "response", None), "status_code", None)


AMOUNT = r"(\d{1,3}(?:[.,\s]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
# An amount starts at its first digit: "Denmark 1960 125,00 €" is 125, never 960 125.
AFTER_RE = re.compile(r"(?<!\d)" + AMOUNT + r"\s*(?:[,.]?\s?[-–])?\s*(?:€|euros?\b)", re.I)                          # 5500,- euro
LABEL_RE = re.compile(r"\b(?:price|prijs)(?:\s*/\s*price)?\s*[:|]?\s*(?:€|EUR)?\s*" + AMOUNT, re.I)  # Prijs: 2.400,-
ON_REQUEST = re.compile(r"(price|prijs|prix)\W{0,3}(enquire|on request|op aanvraag|sur demande|p\.?o\.?a)|"
                        r"(?<!\bup[ -])\bon request\b|op aanvraag|request price|login to view price", re.I)  # not "can be cleaned up on request"
# One price per part: "Price Sofa: 8500,- euro Chair: 5500,- euro"
PER_PART = re.compile(r"\b(?:price|prijs)\s*:?\s*((?:[a-z][a-z ]{1,20}:\s*\d[\d.,]*\s*[-–]?\s*euros?\b\W*){2,})", re.I)
DELIVERY = re.compile(r"deliver|shipping|verzend|bezorg|postnl|\bdhl\b|levering|transport", re.I)
RELATED = re.compile(r"related (products|projects|posts|items)|gerelateerde|vergelijkbare|you may also|"
                     r"recently viewed|misschien vind je|andere producten", re.I)


def _amount(raw):
    raw = re.sub(r"\s", "", raw).rstrip(".,")
    dec = re.search(r"[.,](\d{1,2})$", raw)  # 1 or 2 digits after the last separator = cents
    whole = re.sub(r"[.,]", "", raw[:dec.start()] if dec else raw)
    try:
        value = float(whole + ("." + dec.group(1) if dec else ""))
    except ValueError:
        return None
    return value if value > 0 else None


def parse_price_text(text):
    """Euro amount -> float. Handles '€ 1.250,00', '€1,250.00', '€ 2.500,-', '5500,- euro', 'Prijs: 850'.
    An amount that follows delivery wording is a shipping cost, never a price."""
    hits = [(m.start(), m) for rx in (LABEL_RE, PRICE_RE, AFTER_RE) for m in rx.finditer(text or "")]
    for start, m in sorted(hits, key=lambda h: h[0]):
        value = _amount(m.group(1))
        if not value:
            continue
        if re.fullmatch(r"(1[89]|20)\d\d", m.group(1)) and re.match(r"\s*\d[\d.,]{2}", text[m.end():]):
            continue  # "Italy 1977 € 6950": the year the piece was made, not its price
        if m.re is AFTER_RE and re.search(r"\s€$", m.group(0)) and re.match(r"\d", text[m.end():]):
            continue  # "H 70 W 60 D 2 €3,750.00": the € belongs to the amount after it
        if re.search(r"\b(minimum|maximum)\W*$", text[max(0, start - 15):start], re.I):
            continue  # "Choose the desired amount: minimum €10": a cart's limits (Puttenaers)
        if DELIVERY.search(text[max(0, start - 60):start]):
            return None
        return value
    return None


SOLD_PAGE = re.compile(r"\b(price|prijs)\s*:?\s*(sold|verkocht)\b|this item is sold|"
                       r"\b(this|these) (items?|pieces?|products?) (has|have) been sold\b|"
                       r"\bsold\s*/\s*verkocht\b|\bverkocht\s*/\s*sold\b|\b0[.,]00\s+sold\b", re.I)
# A sold notice where the price would be, right before the shop's own product details: "SOLD OUT Category Desks"
SOLD_BEFORE_DETAILS = re.compile(r"\b(sold|verkocht)( out)?\W+(category|categories|categorie|categorieën|sku)\b", re.I)
INVISIBLE = re.compile(r"[\u200b-\u200f\ufeff]")
SOLD_GROUP = re.compile(r"\b(sold|verkocht|archief|archive)\b", re.I)


def page_says_sold(text, whole=True):
    """A sold notice at the very start or an unmistakable sentence. whole=True: the text holds
    this piece only (a product feed), so a notice at the very end or a SOLD OUT counts too."""
    text = re.sub(r"[\u200b-\u200f]", "", text or "").strip()
    return bool(SOLD_PAGE.search(text) or re.match(r"\W*(sold|verkocht)\b(?! (as|per|individually|separately))", text, re.I)
                or (whole and (re.search(r"\b(sold|verkocht)( out)?\W*$", text, re.I) or "SOLD OUT" in text)))


def _sold_text(text):
    return bool(re.search(r"\b(sold|verkocht|uitverkocht)\b", text or "", re.I))


def _caught_up(shop, products):
    """On the light daily check, a page (newest first) holding a piece we already have means the rest is known too."""
    return any(str(p["id"]) in shop.get("_known", ()) for p in products)


# ---------------------------------------------------------------- Shopify
def read_shopify(shop, fetch):
    base = shop["reader"]["base"].rstrip("/")
    # Optional: read only some collections (e.g. a shop's vintage section)
    sources = [f"{base}/collections/{c}/products.json" for c in shop["reader"].get("collections", [])] \
        or [f"{base}/products.json"]
    items, seen = [], set()
    done = set()
    for source, page in ((src, pg) for src in sources for pg in range(1, 41)):
        if source in done:
            continue
        data = json.loads(fetch(f"{source}?limit=250&page={page}"))
        if len(data.get("products", [])) < 250:
            done.add(source)
        if _caught_up(shop, data.get("products", [])):
            done.add(source)
        products = [p for p in data.get("products", []) if p["id"] not in seen]
        seen.update(p["id"] for p in products)
        if not data.get("products"):
            continue
        for p in products:
            variants = p.get("variants") or []
            prices = [float(v["price"]) for v in variants if v.get("price") not in (None, "")]
            images = p.get("images") or []
            tags = p.get("tags") or []
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",")]
            items.append({
                "key": str(p["id"]),
                "title": p.get("title", "").strip(),
                "url": f"{base}/products/{p.get('handle')}",
                "image": images[0]["src"] if images else None,
                "price": min(prices) if prices and min(prices) > 0 else None,
                "category": " ".join([p.get("product_type") or ""] + tags),
                "available": any(v.get("available", True) for v in variants) if variants else True,
                "source_date": p.get("published_at"),
            })
    return items


def _written_price(text):
    return None if ON_REQUEST.search(text) else parse_price_text(text)


# ---------------------------------------------------------------- WooCommerce
def read_woo(shop, fetch):
    base = shop["reader"]["base"].rstrip("/")
    items = []
    for page in range(1, 51):
        if page > 1 and _caught_up(shop, products):
            break
        try:
            products = json.loads(fetch(f"{base}/wp-json/wc/store/v1/products?per_page=100&page={page}&orderby=date&order=desc"))
        except Exception as e:
            if page > 1 or not 500 <= (http_status(e) or 0) < 600:
                raise
            return _read_woo_backup(shop, fetch, e)
        if not products:
            break
        for p in products:
            prices = p.get("prices") or {}
            price = None
            if prices.get("price") not in (None, "", "0"):
                price = int(prices["price"]) / (10 ** int(prices.get("currency_minor_unit", 2)))
            images = p.get("images") or []
            groups = " ".join(c.get("name", "") for c in p.get("categories") or [])
            about = [BeautifulSoup(p.get(k) or "", "html.parser").get_text(" ", strip=True)
                     for k in ("short_description", "description")]
            if not price:  # some shops write the price in the description
                price = next((v for v in map(_written_price, about) if v), None)
            sold = SOLD_GROUP.search(groups) or SOLD_GROUP.search(urlparse(p.get("permalink") or "").path.rsplit("/", 2)[0]) \
                or (not price and any(map(page_says_sold, about)))  # a sold archive kept in the shop
            items.append({
                "key": str(p["id"]),
                "title": BeautifulSoup(p.get("name", ""), "html.parser").get_text().strip(),
                "url": p.get("permalink"),
                "image": (images[0].get("thumbnail") or images[0].get("src")) if images else None,
                "price": price if price else None,
                "category": " ".join(c.get("name", "") for c in p.get("categories") or []),
                "available": bool(p.get("is_in_stock", True)) and not sold,
            })
        if len(products) < 100:
            break
    return items


def _read_woo_backup(shop, fetch, failure):
    """The shop's product feed is broken: WordPress's own list has the same pieces under the same ids,
    without prices or stock. Known pieces keep their price; new ones get it from their own page."""
    print(f"  product feed broken ({str(failure)[:80]}): reading the WordPress list instead")
    reader = {"type": "wp_posts", "base": shop["reader"]["base"], "post_type": "product"}
    try:
        items = read_wp_posts(dict(shop, reader=reader), fetch)
    except Unreachable:
        raise
    except Exception:
        raise failure
    if not items:
        raise failure
    for it in items:
        it.update(price=None, _stock_unknown=True)
        it.pop("source_date", None)
    return items


# ---------------------------------------------------------------- WordPress posts used as product pages
def read_wp_posts(shop, fetch):
    # "api" lets a WordPress.com blog use WordPress.com's own feed (public-api.wordpress.com/wp/v2/sites/<domain>)
    api = (shop["reader"].get("api") or shop["reader"]["base"].rstrip("/") + "/wp-json/wp/v2").rstrip("/")
    items = []
    posts = []
    for page in range(1, 31):
        if _caught_up(shop, posts):
            break
        try:
            posts = json.loads(fetch(f"{api}/{shop['reader'].get('post_type', 'posts')}?per_page=100&page={page}&_embed=1{shop['reader'].get('params', '')}"))
        except Exception as e:
            if page > 1 and http_status(e) in (400, 404):  # WordPress answers past the last page with an error
                break
            raise  # anything else is a real failure, not the end of the list
        if not posts or not isinstance(posts, list):
            break
        for p in posts:
            emb = p.get("_embedded") or {}
            media = (emb.get("wp:featuredmedia") or [{}])[0] or {}
            terms = [t.get("name", "") for group in emb.get("wp:term") or [] for t in group or []]
            content_text = BeautifulSoup((p.get("content") or {}).get("rendered", ""), "html.parser").get_text(" ")
            title = BeautifulSoup((p.get("title") or {}).get("rendered", ""), "html.parser").get_text().strip()
            items.append({
                "key": str(p["id"]),
                "title": title,
                "url": p.get("link"),
                "image": media.get("source_url"),
                "price": parse_price_text(content_text),
                "category": " ".join(terms),
                "available": not (_sold_text(title + " " + " ".join(terms)) or page_says_sold(content_text)),
                "source_date": p.get("date"),
            })
        if len(posts) < 100:
            break
    return items


# ---------------------------------------------------------------- Lightspeed (append ?format=json to any page)
def read_lightspeed(shop, fetch):
    cfg = shop["reader"]
    base = cfg["base"].rstrip("/")
    items, seen = [], set()
    for page in range(1, 41):
        path = f"{cfg['collection']}/" if page == 1 else f"{cfg['collection']}/page{page}.html"
        data = json.loads(fetch(f"{base}/{path}?format=json"))
        shop_id = (data.get("shop") or {}).get("id")
        products = (data.get("collection") or {}).get("products") or {}
        if isinstance(products, dict):
            products = list(products.values())
        new_here = 0
        for p in products:
            pid = str(p.get("id"))
            if pid in seen:
                continue
            seen.add(pid)
            new_here += 1
            price = p.get("price") or {}
            if isinstance(price, dict):
                price = price.get("price_incl") or price.get("price")
            image = p.get("image")
            if image and str(image).isdigit() and shop_id:
                image = f"https://cdn.webshopapp.com/shops/{shop_id}/files/{image}/600x600x2/image.jpg"
            elif image and not str(image).startswith("http"):
                image = None
            items.append({
                "key": pid,
                "title": (p.get("fulltitle") or p.get("title") or "").strip(),
                "url": urljoin(base + "/", p.get("url") or ""),
                "image": image,
                "price": float(price) if price else None,
                "category": cfg["collection"],
                "available": p.get("available", True) is not False,
            })
        if not new_here:
            break
    return items


# ---------------------------------------------------------------- Instagram feed embedded on the shop's site
def read_instagram_embed(shop, fetch):
    items, seen = [], set()
    for page_url in shop["reader"]["pages"]:
        soup = BeautifulSoup(fetch(page_url), "html.parser")
        for a in soup.select('a[href*="instagram.com/p/"]'):
            m = re.search(r"instagram\.com/p/([^/?#]+)", a["href"])
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            box = a.find_parent(class_=re.compile(r"sbi_item|item|post")) or a.parent
            img = a.find("img") or (box.find("img") if box else None)
            caption = (a.get("data-caption") or (img.get("alt") if img else "") or "").strip()
            if not caption or re.search(r"open post by|instagram post", caption, re.I):
                caption = box.get_text(" ", strip=True) if box else ""
            caption = re.sub(r"open (post|reel|carousel) by \S+ with id \d+", "", caption, flags=re.I)
            title = re.sub(r"^[\d\s]+", "", re.split(r"€", caption)[0].replace("`", "")).strip(" -|") or "Instagram post"
            image = a.get("data-full-res") or (img and (img.get("data-src") or img.get("src")))
            items.append({
                "key": m.group(1),
                "title": title[:140],
                "url": f"https://www.instagram.com/p/{m.group(1)}/",
                "image": image if image and image.startswith("http") else None,
                "price": parse_price_text(caption),
                "category": caption,
                "available": not _sold_text(caption),
            })
    return items


# ---------------------------------------------------------------- Plain HTML: collect product links from listing pages
def _host(url):
    return urlparse(url).netloc.lower().removeprefix("www.")


def read_html(shop, fetch):
    cfg = shop["reader"]
    pattern = re.compile(cfg["link_pattern"])
    key_re = re.compile(cfg["key_pattern"]) if cfg.get("key_pattern") else None
    found, failure = {}, None
    for listing in cfg["listings"]:
        pages = range(1, listing.get("max_pages", 1) + 1) if "{page}" in listing["url"] else [None]
        for page in pages:
            url = listing["url"].format(page=page) if page else listing["url"]
            try:
                html = fetch(url)
            except Exception as e:
                print(f"  listing page failed {url}: {type(e).__name__}: {str(e)[:150]}")
                failure = e
                if page and page > 1:
                    break
                continue
            soup = BeautifulSoup(html, "html.parser")
            before = len(found)
            for a in soup.find_all("a", href=True):
                href = urljoin(url, a["href"]).split("#")[0].replace("&amp;", "&")
                if not pattern.search(href.rstrip("/")) or _host(href) != _host(url):
                    continue  # a share button (Facebook, X, mail) holds the piece's address but isn't a piece
                if key_re and key_re.search(href):
                    key = key_re.search(href).group(1)
                    href = _clean_url(href, cfg)
                else:
                    key = urlparse(href).path.rstrip("/")
                if key in found:
                    text = _clean_title(a.get_text(" ", strip=True))
                    if text and not found[key]["title"] and not re.fullmatch(r"(view|bekijk|more|meer).*", text, re.I):
                        found[key]["title"] = text  # first link to it was an image without text
                    continue
                img = a.find("img") or _card_image(a, pattern)
                text = _clean_title(a.get_text(" ", strip=True))
                amount = a.select_one(cfg["card_price"]) if cfg.get("card_price") else None
                amount = amount.get_text(" ", strip=True) if amount else ""
                if amount and img and img.get("alt"):
                    text = _clean_title(img["alt"])  # the link's own text holds the price too
                sold = bool(cfg.get("card_sold")) and _sold_text(_card_text(a, pattern, url))
                found[key] = {
                    "key": key,
                    "title": text or _clean_title(img.get("alt") if img else "") or "",
                    "url": href,
                    "image": _img_src(img, url),
                    "price": parse_price_text(amount),
                    # Not in euros: shown as the shop writes it, never converted.
                    "price_note": amount if re.search(r"[1-9]", amount) and "€" not in amount else None,
                    "category": urlparse(href).path,
                    "available": not sold,
                    "_needs_detail": not sold and not amount,  # no need to open a page the card already tells us about
                }
            if page and len(found) == before:
                break  # this page added nothing new: past the last page
    if not found:
        if failure:
            raise failure  # the pages didn't load: say so, rather than blame their layout
        raise RuntimeError("no product links matched on the listing pages")
    return list(found.values())


JUNK_TITLE = re.compile(r"^(quick ?view|snel overzicht|untitled|view( product)?|bekijk|meer info|more info|nieuw|new|sold|verkocht|img[_ -]?\d+.*|dsc[_ -]?\d+.*|\d+)( (sold|verkocht|nieuw|new))?$", re.I)


def is_junk_title(text):
    return not _clean_title(text)


def _clean_title(text):
    text = re.sub(r"[\ue000-\uf8ff]", "", text or "").strip()  # drop icon-font characters
    return "" if JUNK_TITLE.match(text) else text


def _card_image(a, pattern):
    """Photo sitting next to the link rather than inside it: walk up to the
    smallest block that holds an image and links only to this product."""
    href = a.get("href")
    node = a
    for _ in range(5):
        node = node.parent
        if node is None:
            return None
        links = {x.get("href") for x in node.find_all("a", href=True) if pattern.search(x["href"].rstrip("/"))}
        if len(links) > 1:
            return None  # reached a block holding other products
        img = node.find("img")
        if img is not None and links <= {href}:
            return img
    return None


def _card_text(a, pattern, page_url):
    """Text of the biggest block around this link that holds no other product,
    e.g. the title and a SOLD badge sitting next to an image-only link."""
    def norm(h):
        return urljoin(page_url, h).split("#")[0].rstrip("/")
    href = norm(a["href"])
    node, text = a, a.get_text(" ", strip=True)
    for _ in range(5):
        node = node.parent
        if node is None:
            break
        links = {norm(x["href"]) for x in node.find_all("a", href=True)}
        if {h for h in links if pattern.search(h)} - {href}:
            break
        t = node.get_text(" ", strip=True)
        if len(t) > 400:
            break  # bigger than one product card
        text = t
    return text


def _clean_url(href, cfg):
    if "treasuredepot" in href:
        pid = re.search(r"product_id=(\d+)", href).group(1)
        return f"https://www.treasuredepot.nl/index.php?route=product/product&product_id={pid}"
    return href


def _img_src(img, page_url):
    if not img:
        return None
    for attr in ("data-src", "data-lazy-src", "data-original", "src", "data-srcset", "srcset"):
        v = img.get(attr)
        if v and not v.startswith("data:"):
            v = v.split(",")[-1].strip().split(" ")[0] if "srcset" in attr else v
            return urljoin(page_url, v)
    return None



# ---------------------------------------------------------------- Squarespace
def read_squarespace(shop, fetch):
    """Squarespace shop pages give their products as JSON when '?format=json' is added."""
    cfg = shop["reader"]
    base = cfg["base"].rstrip("/")
    items, seen = [], set()
    for path in cfg["collections"]:
        offset = None
        for _ in range(40):
            url = f"{base}{path}?format=json" + (f"&offset={offset}" if offset else "")
            data = json.loads(fetch(url))
            for p in data.get("items") or []:
                if p["id"] in seen:
                    continue
                seen.add(p["id"])
                variants = p.get("variants") or []
                prices = [v["price"] / 100 for v in variants if v.get("price")]
                in_stock = any(v.get("unlimited") or (v.get("qtyInStock") or 0) > 0 for v in variants) if variants else True
                items.append({
                    "key": p["id"],
                    "title": (p.get("title") or "").strip(),
                    "url": base + p.get("fullUrl", ""),
                    "image": p.get("assetUrl"),
                    "price": min(prices) if prices else None,
                    "category": " ".join((p.get("categories") or []) + (p.get("tags") or [])),
                    "available": in_stock,
                    "source_date": None,
                })
            pag = data.get("pagination") or {}
            if not pag.get("nextPage"):
                break
            offset = pag.get("nextPageOffset")
    if not items:
        raise RuntimeError("no products in the Squarespace shop pages")
    return items


def _image_url(img):
    """A product page's image can be a link, a list, or an ImageObject (url or contentUrl)."""
    while isinstance(img, list):
        img = img[0] if img else None
    if isinstance(img, dict):
        img = img.get("url") or img.get("contentUrl")
        return _image_url(img)
    return img if isinstance(img, str) and img else None


def _piece_text(soup, h1):
    """The page's text about this piece only: from its heading up to 'Related products'."""
    main = soup.find("main") or soup.body or soup
    for tag in main(["script", "style", "noscript", "nav", "header", "footer"]):
        if h1 is None or h1 not in tag.descendants:
            tag.extract()
    text = main.get_text(" ", strip=True)
    head = h1.get_text(" ", strip=True) if h1 else ""
    if head and head in text:
        text = text[text.index(head) + len(head):]
    cut = RELATED.search(text)
    return text[:cut.start()] if cut else text


def _beside_title(soup, title):
    """(price, sold) as written directly after the piece's own name, before any related pieces:
    'Coffee Table, Italy 1975 € 8500 € 8500 €' or 'Art Deco armstoel, Nederland 1930 SOLD'."""
    text = INVISIBLE.sub("", (soup.body or soup).get_text(" ", strip=True))
    for name in dict.fromkeys((title or "", re.sub(r"\s+[|–—-]\s+[^|–—]*$", "", title or ""))):
        words = re.findall(r"\w+", name)
        if len(words) < 3:
            continue
        hits = list(re.finditer(r"\W*".join(map(re.escape, words)) + r"(?!\w)", text, re.I))
        cut = RELATED.search(text, hits[0].end()) if hits else None
        for m in hits:
            if cut and m.start() > cut.start():
                break
            tail = text[m.end():m.end() + 60]
            price = re.match(rf"[^\w€]{{0,4}}€\s?{AMOUNT}(?:\s*€\s?{AMOUNT})?", tail)
            amounts = [v for v in map(_amount, filter(None, price.groups())) if v] if price else []
            if amounts:
                return min(amounts), False  # two amounts: the old price and the reduced one
            if re.match(r"\W{0,8}(sold|verkocht)\b(?! (as|per|by|in|with|individually|separately))", tail, re.I):
                return None, True
    return None, False


def _sold_line(soup):
    """SOLD or VERKOCHT on a line of its own in the piece's description, before any related pieces.
    Menus and links (a shop's 'Sold' archive) don't count."""
    for t in (soup.body or soup).find_all(string=True):
        if RELATED.search(t):
            return False
        if re.fullmatch(r"\W*(sold|verkocht)\W*", INVISIBLE.sub("", t), re.I) \
                and not t.find_parent(["a", "nav", "header", "footer", "li", "button", "option", "label"]):
            return True
    return False


def _only_sold_above(soup, h1):
    """A 'Sold!' badge as the only text between the page's menu and the piece's name."""
    if h1 is None:
        return False
    main = soup.find("main") or soup.body or soup
    head, text = h1.get_text(" ", strip=True), main.get_text(" ", strip=True)
    return bool(head and head in text and re.fullmatch(r"\W*(sold|verkocht)\W*", text[:text.index(head)], re.I))


def read_detail(url, fetch, strict=False):
    """Fill title, image, price and sold status from a product page.
    strict: only trust a price that is labelled as one, for shops whose feed already gave no price
    (other amounts on such a page belong to related pieces or delivery)."""
    soup = BeautifulSoup(fetch(url), "html.parser")
    out = {}
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (ValueError, TypeError):
            continue
        for node in data if isinstance(data, list) else data.get("@graph", [data]):
            if isinstance(node, dict) and "Product" in str(node.get("@type")):
                out["title"] = node.get("name")
                img = node.get("image")
                out["image"] = _image_url(img)
                offers = node.get("offers") or node.get("Offers") or {}  # Wix writes "Offers"
                offers = offers[0] if isinstance(offers, list) and offers else offers
                if isinstance(offers, dict):
                    if offers.get("price") not in (None, "", "0", 0):
                        try:
                            out["price"] = float(str(offers["price"]).replace(",", ".")) or None
                        except ValueError:
                            pass
                    if "OutOfStock" in str(offers.get("availability", "")) or "SoldOut" in str(offers.get("availability", "")):
                        out["available"] = False

    def meta(prop):
        t = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        return t.get("content") if t else None

    h1 = soup.find("h1")
    out["title"] = (out.get("title") or meta("og:title") or (h1.get_text(" ", strip=True) if h1 else None)
                    or (soup.title.get_text(strip=True) if soup.title else None))
    out["image"] = out.get("image") or meta("og:image") or meta("twitter:image")
    if not out.get("image"):
        main = soup.find("main") or soup.body or soup
        for img in main.find_all("img"):
            src = _img_src(img, url)
            if src and not re.search(r"logo|icon|sprite|placeholder|\.svg", src, re.I):
                out["image"] = src
                break
    if not out.get("price"):
        amount = meta("product:price:amount")
        if amount:
            try:
                out["price"] = float(amount.replace(",", ".")) or None
            except ValueError:
                pass
    if out.get("price") == 1:  # € 1 behind the scenes stands for "price on request" (The House of Cool)
        out.pop("price")
    for tag in soup(["script", "style", "noscript"]):
        tag.extract()
    beside, sold_beside = _beside_title(soup, out["title"])
    sold_beside = sold_beside or _sold_line(soup)  # before _piece_text, which takes the page apart
    if beside and not strict and not out.get("price"):
        out["price"] = beside
    body = INVISIBLE.sub("", _piece_text(soup, h1))
    sold_beside = sold_beside or _only_sold_above(soup, h1)
    if not out.get("price"):
        asked = ON_REQUEST.search(body)
        text = body[:asked.start()] if asked else body
        if strict:
            label = LABEL_RE.search(text)
            text = label.group(0) if label else ""
        out["price"] = parse_price_text(text)
        parts = not out["price"] and PER_PART.search(body[:asked.start()] if asked else body)
        if parts:
            amounts = [v for v in map(_amount, re.findall(r"\d[\d.,]*", parts.group(1))) if v]
            if amounts:
                out["price_note"] = f"€ {min(amounts):g} to {max(amounts):g}"
        band = re.search(r"price\s*category\s*:?\s*([\d.,]+)\s*[-–]\s*([\d.,]+)[^€\n]{0,12}eu", body[:600], re.I)
        if band and not out["price"]:  # H Gallery gives a price range instead of a price
            out["price_note"] = f"€ {band.group(1).rstrip('.,')} to {band.group(2).rstrip('.,')}"
    if "available" not in out:
        out["available"] = not (_sold_text((h1.get_text() if h1 else "") + " " + (out.get("title") or ""))
                                or (not out.get("price") and (sold_beside or page_says_sold(body[:3000], whole=False)
                                                                  or SOLD_BEFORE_DETAILS.search(body) or "SOLD OUT" in body[:400])))
    return {k: v for k, v in out.items() if v not in (None, "")}


# ---------------------------------------------------------------- Spazio Leone (London, prices in pounds)
def read_spazio_leone(shop, fetch):
    """The /products page lists every piece, sold ones included; each product page shows
    the price in pounds and an add-to-cart button reading 'Sold' once it's gone.
    Pound prices aren't converted: they go in price_note and price stays empty."""
    base = shop["reader"]["base"].rstrip("/")
    listing = f"{base}/products"
    soup = BeautifulSoup(fetch(listing), "html.parser")
    items, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = urljoin(listing, a["href"]).split("#")[0].split("?")[0].rstrip("/")
        path = urlparse(href).path
        if not re.fullmatch(r"/products/[^/:]+", path) or path in seen:
            continue
        seen.add(path)
        img = a.find("img")
        items.append({"key": path, "title": a.get_text(" ", strip=True), "url": href,
                      "image": _img_src(img, listing), "price": None, "category": path, "available": True})
    if not items:
        raise RuntimeError("no product links found on /products")
    for it in items:
        if it["key"] in shop.get("_known", ()):
            continue
        try:
            page = BeautifulSoup(fetch(it["url"]), "html.parser")
        except Exception as e:
            print(f"  detail failed {it['url']}: {e}")
            continue
        button = page.find("button", class_="add-to-cart")
        if button and _sold_text(button.get_text()):
            it["available"] = False
            continue
        m = re.search(r"£\s?(\d[\d,.]*)", page.get_text(" "))
        if m and re.sub(r"\D", "", m.group(1)).strip("0"):
            it["price_note"] = "£ " + m.group(1).rstrip(".,")
    return items


# ---------------------------------------------------------------- Gagarin (Stuttgart)
def read_gagarin(shop, fetch):
    """Four category pages list every piece, sold ones included. Only the product page says
    'Price: 1400 Euro' or 'SOLD', so each one is opened."""
    base = shop["reader"]["base"].rstrip("/")
    items = {}
    for path in shop["reader"]["listings"]:
        soup = BeautifulSoup(fetch(base + path), "html.parser")
        for card in soup.select(".qodef-pl-item"):
            a = card.select_one('a[href*="/portfolio-item/"]')
            if not a:
                continue
            href = urljoin(base + path, a["href"]).split("#")[0]
            name = card.select_one('[class*="title"]')
            key = urlparse(href).path.rstrip("/")
            items.setdefault(key, {
                "key": key, "title": name.get_text(" ", strip=True) if name else "", "url": href,
                "image": _img_src(card.find("img"), base), "price": None,
                "category": path.strip("/"), "available": True})
    if not items:
        raise RuntimeError("no products found on the category pages")
    for it in items.values():
        if it["key"] in shop.get("_known", ()):
            continue
        try:
            page = BeautifulSoup(fetch(it["url"]), "html.parser")
        except Unreachable:
            raise
        except Exception as e:
            print(f"  detail failed {it['url']}: {e}")
            continue
        text = (page.select_one(".qodef-portfolio-single-holder") or page).get_text(" ").split("Related Posts")[0]
        if re.search(r"\bsold\b", text, re.I):
            it["available"] = False
        amounts = [v for v in map(_amount, re.findall(r"(\d[\d.,]*)\s*(?:euro\b|€)", text, re.I)) if v]
        if len(set(amounts)) == 1:
            it["price"] = amounts[0]
        elif amounts:  # several versions, each with its own price
            it["price_note"] = f"€ {min(amounts):g} to {max(amounts):g}"
    return list(items.values())


READERS = {
    "gagarin": read_gagarin,
    "squarespace": read_squarespace,
    "shopify": read_shopify,
    "woo": read_woo,
    "wp_posts": read_wp_posts,
    "lightspeed": read_lightspeed,
    "instagram_embed": read_instagram_embed,
    "html": read_html,
    "spazio_leone": read_spazio_leone,
}


# ---------------------------------------------------------------- Auto: work out which kind of site this is
# Product-link shapes, most specific first. Each is matched against the path of links on the shop's own host.
LINK_FAMILIES = [
    r"/products?/[^/?#]+/?$",
    r"/product-page/[^/?#]+/?$",
    r"/(item|items|artikel|artikelen|objects?)/[^/?#]+/?$",
    r"-detail/?$",
    r"/\d{3,}-[^/?#]+\.html$",
    r"/(shop|collectie|collection|aanbod|webshop|winkel|catalog|meubels|stock|vintage)/[^/?#]+/[^/?#]{8,}/?$",
    r"/(shop|collectie|collection|aanbod|webshop|winkel|meubels|stock|vintage)/[^/?#]{12,}/?$",
]
LISTING_PATHS = ["/", "/shop", "/shop/", "/collection", "/collectie", "/aanbod", "/webshop", "/products",
                 "/winkel", "/catalog", "/meubels", "/new", "/nieuw", "/vintage", "/collection/all", "/stock"]


def _json(fetch, url):
    try:
        return json.loads(fetch(url))
    except Unreachable:
        raise
    except Exception:
        return None


def detect(shop, fetch):
    """Return a concrete reader config for the shop's website, or raise."""
    base = (shop["reader"].get("base") or shop["website"]).rstrip("/")
    d = _json(fetch, f"{base}/products.json?limit=1")
    if isinstance(d, dict) and "products" in d:
        return {"type": "shopify", "base": base}
    d = _json(fetch, f"{base}/wp-json/wc/store/v1/products?per_page=1")
    if isinstance(d, list) and d and "prices" in d[0]:
        return {"type": "woo", "base": base}
    host = re.escape(urlparse(base).netloc.replace("www.", ""))
    hits, loaded, failure = {}, 0, None  # hits: family -> {listing urls, links}
    for path in LISTING_PATHS:
        url = base + path
        try:
            soup = BeautifulSoup(fetch(url), "html.parser")
        except Unreachable:
            raise
        except Exception as e:
            failure = e
            continue
        loaded += 1
        for a in soup.find_all("a", href=True):
            href = urljoin(url, a["href"]).split("#")[0]
            if not re.search(rf"//(www\.)?{host}/", href):
                continue
            path_only = urlparse(href).path
            for fam in LINK_FAMILIES:
                if re.search(fam, path_only):
                    h = hits.setdefault(fam, {"listings": set(), "links": set()})
                    h["listings"].add(url)
                    h["links"].add(path_only.rstrip("/"))
                    break
    for fam in LINK_FAMILIES:  # first family (most specific) with enough products wins
        if fam in hits and len(hits[fam]["links"]) >= 4:
            return {"type": "html", "listings": [{"url": u} for u in sorted(hits[fam]["listings"])],
                    "link_pattern": rf"{host}" + r"[^?#]*" + fam}
    if not loaded and failure:
        raise failure
    raise RuntimeError("couldn't recognise this website's shop pages")


def read_auto(shop, fetch):
    cfg = detect(shop, fetch)
    shop["_detected"] = cfg
    return READERS[cfg["type"]](dict(shop, reader=cfg), fetch)


READERS["auto"] = read_auto
