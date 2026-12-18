"""Find photos for Wanted listings that have none.

Reads docs/wanted.json (written daily by the Wanted watcher), opens each listing
with no photo and takes its main image. Results go to docs/wanted_photos.json,
a separate file, so the watcher's daily rewrite of wanted.json never wipes them.
The page uses a photo from wanted.json first and falls back to this file.

Listings whose page gave no photo are retried after RETRY_DAYS.

Usage:
  python scraper/wanted_photos.py
"""
import datetime as dt
import json
import pathlib
import sys
import time
from urllib.parse import urljoin

import requests

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from readers import read_detail  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
WANTED = ROOT / "docs" / "wanted.json"
PHOTOS = ROOT / "docs" / "wanted_photos.json"
RETRY_DAYS = 7
MAX_PER_RUN = 200
DELAY = 1.5

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9,nl;q=0.8,fr;q=0.7,de;q=0.6",
}


def main():
    today = dt.date.today()
    wanted = json.loads(WANTED.read_text(encoding="utf8"))
    store = json.loads(PHOTOS.read_text(encoding="utf8")) if PHOTOS.exists() else {}
    photos, tried = store.get("photos", {}), store.get("tried", {})

    todo = []
    for item in wanted.get("items", []):
        for m in item.get("matches", []):
            url = (m.get("url") or "").strip()
            if not url.startswith("http") or (m.get("image") or "").startswith("https://") or url in photos:
                continue
            last = tried.get(url)
            if last and (today - dt.date.fromisoformat(last)).days < RETRY_DAYS:
                continue
            if url not in todo:
                todo.append(url)

    session = requests.Session()
    session.headers.update(HEADERS)
    found = failed = 0
    for url in todo[:MAX_PER_RUN]:
        time.sleep(DELAY)
        image, page_ok = None, False
        try:
            r = session.get(url, timeout=30)
            r.raise_for_status()
            page_ok = True
            image = read_detail(url, lambda _u, text=r.text: text).get("image")
        except Exception as e:  # blocked, gone, timed out
            print(f"  no page  {url}  ({type(e).__name__}: {str(e)[:80]})")
        if image:
            image = urljoin(url, image.strip())
            if image.startswith("//"):
                image = "https:" + image
            image = image.replace("http://", "https://", 1)
        if image and image.startswith("https://"):
            photos[url] = image
            tried.pop(url, None)
            found += 1
            print(f"  photo    {url}")
        else:
            tried[url] = today.isoformat()
            failed += 1
            if page_ok:
                print(f"  no photo {url}")

    PHOTOS.write_text(json.dumps({"photos": photos, "tried": tried}, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf8")
    left = max(0, len(todo) - MAX_PER_RUN)
    print(f"Checked {min(len(todo), MAX_PER_RUN)} listings: {found} photos found, {failed} without; {left} left for next run.")


if __name__ == "__main__":
    main()
