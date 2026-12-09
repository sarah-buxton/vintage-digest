"""Offline check of the VNTG designer watch: python tests/test_watch.py"""
import pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scraper"))
import vntg_watch as vw  # noqa: E402
from run import classify  # noqa: E402

def page(title, status="Available", price="€ 2500", designer=None, model="", period="Sixties", country="France"):
    d = f'<div id="item_designer"><span>Designer: </span><span><a href="#">{designer}</a> </span></div>' if designer else ""
    return f'''<html><h1>{title}</h1><div id="item_image"><a><img src="https://img.vntg.com/x.jpg"></a></div>
<div id="item_description"><h2><a href="/storage/">Storage</a><span> / </span><a href="/storage/cabinets/">Cabinets</a></h2>
<div id="item_status"><span>Status: </span><span class="green">{status} </span></div>
<div id="item_price"><span>Price: </span><span>{price} </span></div>{d}
<div id="item_model"><span>Model: </span><span>{model} </span></div>
<div id="item_period"><span>Period: </span><span>{period} </span></div>
<div id="item_location"><span>Location: </span><span><a href="#">{country}</a> </span></div></div></html>'''

U = "https://www.vntg.com"
listings = {
 100: ("enzo-mari-glifo-bookshelf-by-gavina-1960s", page("Enzo Mari 'Glifo' Bookshelf by Gavina, 1960s", designer="Enzo Mari", model="Glifo")),
 101: ("cassina-lc2-sofa-by-charlotte-perriand", page("Cassina LC2 sofa by Charlotte Perriand", designer="Charlotte Perriand", price="€ 3000")),
 102: ("lounge-chair-in-the-style-of-gerrit-rietveld", page("Lounge chair in the style of Gerrit Rietveld", designer=None)),
 103: ("pierre-chapo-l07-daybed-france-1963", page("Pierre Chapo 'L07' Daybed", designer="Pierre Chapo", price="€ 20990")),
 104: ("artona-desk-by-afra-and-tobia-scarpa-for-maxalto", page("Artona desk by Afra & Tobia Scarpa", designer="Afra Scarpa, Tobia Scarpa", price="€ 1.800")),
 105: ("teak-sideboard-hundevad-denmark-1960s", page("Teak sideboard")),
 106: ("bramante-cabinet-by-kazuhide-takahama", page("Bramante cabinet by Kazuhide Takahama", designer="Kazuhide Takahama", price="Price on request")),
 107: ("aalto-stool-by-alvar-aalto-for-artek-2015", page("Stool by Alvar Aalto for Artek", designer="Alvar Aalto", period="2010s", price="€ 300")),
 108: ("ghost-chair-by-philippe-starck", page("Louis Ghost chair by Philippe Starck", designer="Philippe Starck", price="€ 200")),
 109: ("sold-carimate-chairs-by-vico-magistretti", page("Carimate chairs by Vico Magistretti", status="Sold", designer="Vico Magistretti")),
 110: ("chair-by-mario-bellini-usa", page("Cab chair by Mario Bellini", designer="Mario Bellini", country="United States", price="€ 900")),
 111: ("enzo-mari-chair-pierre-chapo-style", page("Pine chair, Pierre Chapo style", designer=None, price="€ 400")),
}
pages = {
 U + "/sitemap.xml": "<sitemapindex><sitemap><loc>https://www.vntg.com/theme/sitemaps/items_375000.php</loc></sitemap></sitemapindex>",
 U + "/theme/sitemaps/items_375000.php": "<urlset>" + "".join(f"<url><loc>{U}/{i}/{s}/</loc></url>" for i, (s, _) in listings.items()) + "</urlset>",
}
pages.update({f"{U}/{i}/{s}/": html for i, (s, html) in listings.items()})
opened = []
def fetch(url):
    if url not in pages:
        raise RuntimeError("404 " + url)
    opened.append(url)
    return pages[url]

cfg = vw.load_config(ROOT / "data" / "watch.json")
state = {"items": {}}
vw.run_watch(state, "2026-12-10", fetch, cfg, classify)
seen = state["watch"]["seen"]
expect = {"100": "kept", "101": "icon: LC2", "102": "copy or reissue" , "103": "over price cap",
          "104": "kept", "106": "price on request", "107": "recent production", "108": "icon: Ghost",
          "109": "not available", "110": "outside Europe", "111": "copy or reissue"}
bad = {k: (seen.get(k), v) for k, v in expect.items() if seen.get(k) != v}
assert "105" not in seen and not any("/105/" in u for u in opened), "non-designer listing was opened"
assert not bad, bad
kept = state["items"]["vntg-europe:104"]
assert kept["price"] == 1800 and kept["designer"] == "Afra & Tobia Scarpa" and kept["country"] == "France", kept
assert all(it["baseline"] for it in state["items"].values())
print("ok:", {k: v for k, v in seen.items()})

# Second day: a new listing appears and a kept piece sells.
listings[112] = ("tito-agnoli-387-floor-lamp-for-oluce", page("387 Floor lamp by Tito Agnoli for Oluce", designer="Tito Agnoli", price="€ 1200", country="Italy"))
pages[f"{U}/112/{listings[112][0]}/"] = listings[112][1]
pages[U + "/theme/sitemaps/items_375000.php"] = "<urlset>" + "".join(f"<url><loc>{U}/{i}/{s}/</loc></url>" for i, (s, _) in listings.items()) + "</urlset>"
pages[f"{U}/100/{listings[100][0]}/"] = page("Enzo Mari 'Glifo' Bookshelf", status="Sold", designer="Enzo Mari")
opened.clear()
vw.run_watch(state, "2026-12-18", fetch, cfg, classify)
new = state["items"]["vntg-europe:112"]
assert new["baseline"] is False and new["country"] == "Italy", new
assert state["items"]["vntg-europe:100"]["status"] == "sold"
assert sum("/1" in u and "/112/" not in u and "sitemap" not in u for u in opened) == 2, opened  # only the 2 kept pieces rechecked
print("ok: day two")
