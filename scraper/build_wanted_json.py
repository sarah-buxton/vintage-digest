"""Build docs/wanted.json for the Wanted page.

Used by the daily Wanted watcher (a scheduled Claude task). Inputs are two JSON files saved
from the Notion connector:

  --wanted   rows-mode query of the Wanted data source (Status = Hunting), properties
             Item, Details, Max price (€), Matches. "Matches" is the old text column that
             holds every match found before 2027-01-01; it is read-only now.
  --matches  SQL query of the "Wanted matches" data source (one row per listing, from
             2027-01-01): url, Item, date, Site, Price, Notes, Flag, Link, Photo.

Both files may be the raw tool result ({"results": [...]}) or a bare list.
Matches whose notes place the seller outside Europe are left out.
"""
import argparse
import datetime as dt
import json
import re
import sys
from zoneinfo import ZoneInfo

NON_EUROPE = re.compile(
    r"(\bUS$|\bUS;|, US\b|\bUS\b$)|\b(US seller|USA|United States|U\.S\.|Canada|New York|California|"
    r"Los Angeles|Miami|Florida|Texas|Chicago|Japan|China|Australia|Hong Kong|Singapore)\b",
    re.I,
)


def rows(path):
    d = json.load(open(path, encoding="utf-8"))
    return d["results"] if isinstance(d, dict) else d


def page_id(url):
    m = re.search(r"([0-9a-f]{32})", (url or "").replace("-", ""))
    return m.group(1) if m else url


def clean(t):
    t = re.sub(r"\[([^\]]*)\]\(([^)\s]+)\)", lambda m: m.group(2), t or "")
    t = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|$~<>])", r"\1", t)
    return t.strip()


def photo(v):
    v = (v or "").strip()
    return v if v.startswith("http") else ""


def old_matches(text):
    out = []
    for line in [l for l in (text or "").split("<br />") if l.strip()]:
        f = [x.strip() for x in line.split(" \\| ")]
        if len(f) < 6:
            continue
        img = clean(f[6]) if len(f) > 6 else ""
        out.append({"date": clean(f[0]), "site": clean(f[1]), "price": clean(f[2]), "notes": clean(f[3]),
                    "flag": clean(f[4]), "url": clean(f[5]), "image": "" if img.lower() == "no photo" else img})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wanted", required=True)
    ap.add_argument("--matches", required=True)
    ap.add_argument("--out", default="docs/wanted.json")
    a = ap.parse_args()

    new_by_item = {}
    for r in rows(a.matches):
        items = r.get("Item") or "[]"
        items = json.loads(items) if isinstance(items, str) else items
        m = {"date": (r.get("date") or r.get("date:Date:start") or "")[:10], "site": r.get("Site") or "",
             "price": r.get("Price") or "", "notes": r.get("Notes") or "", "flag": r.get("Flag") or "no",
             "url": r.get("Link") or "", "image": photo(r.get("Photo"))}
        for it in items:
            new_by_item.setdefault(page_id(it), []).append(m)

    out_items = []
    for r in rows(a.wanted):
        seen, ms = set(), []
        for m in old_matches(r.get("Matches")) + sorted(new_by_item.get(page_id(r["url"]), []), key=lambda x: x["date"]):
            if not m["url"] or m["url"] in seen or NON_EUROPE.search(m["notes"]):
                continue
            seen.add(m["url"])
            ms.append(m)
        out_items.append({"name": r["Item"], "notion_url": r["url"], "details": clean(r.get("Details")),
                          "max_price": r.get("Max price (€)"), "matches": ms})

    today = dt.datetime.now(ZoneInfo("Europe/Amsterdam")).date().isoformat()
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"generated": today, "items": out_items}, f, ensure_ascii=False, indent=2)
    print(f"{a.out}: {len(out_items)} items, {sum(len(i['matches']) for i in out_items)} matches", file=sys.stderr)


if __name__ == "__main__":
    main()
