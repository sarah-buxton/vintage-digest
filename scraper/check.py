"""Check the digest before it is published, and repair what can be repaired.

Runs right after run.py, in the same job, so nothing is published unchecked.
Photos are requested the way a browser would for a page on another website, because
some shops answer a scraper but refuse to show their photos anywhere else.

1. Photos: every piece from the last week plus a random sample of each shop is opened.
   If a shop's photos fail, other addresses for the same photo are tried and the one that
   works is saved for that shop (image_rule). A single failing photo is looked up again on
   the piece's own page (image_fix).
2. Prices: each shop's share of pieces without a price is compared with last time.
3. Shops: ones that couldn't be read, or whose stock suddenly shrank.

What's left goes to docs/health.json. The "Digest check" scheduled task reads it and
repairs the scraper, so a problem listed there is work to do, not just a note.

Usage:
  python scraper/check.py
"""
import collections
import concurrent.futures as cf
import datetime as dt
import json
import random
import re
import sys
import pathlib

import requests

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import run  # noqa: E402
from readers import read_detail  # noqa: E402

HEALTH = run.ROOT / "docs" / "health.json"
RULES = ("as_is", "no_size", "wp_copy")
SAMPLE, NEW_CAP = 8, 60
IMAGE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    "Sec-Fetch-Dest": "image", "Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Site": "cross-site",
}


def loads(url):
    """True: a browser on our page would show it. False: it wouldn't. None: can't tell (server busy or silent)."""
    if not url or not url.startswith("https://"):
        return False
    try:
        with requests.get(url, headers=IMAGE_HEADERS, timeout=20, stream=True) as r:
            if r.status_code == 429 or r.status_code >= 500:
                return None
            if r.headers.get("cross-origin-resource-policy", "").strip().lower() in ("same-origin", "same-site"):
                return False
            kind = r.headers.get("content-type", "").lower()
            if r.status_code != 200 or not (kind.startswith("image/") or "octet-stream" in kind):
                return False
            return len(next(r.iter_content(512), b"")) > 100
    except requests.RequestException:
        return None


def test_all(urls):
    urls = list(dict.fromkeys(urls))
    with cf.ThreadPoolExecutor(12) as pool:
        return dict(zip(urls, pool.map(loads, urls)))


def main():
    state = run.load(run.STATE_FILE, {})
    shops = run.load(run.SHOPS_FILE, {})["shops"]
    before = {s["id"]: s for s in run.load(HEALTH, {}).get("shops", [])}
    today = state["runs"][-1]
    week = (dt.date.fromisoformat(today) - dt.timedelta(days=7)).isoformat()
    rng = random.Random(today)
    fetch = run.make_fetch()
    live = collections.defaultdict(list)
    for iid, it in state["items"].items():
        if it["status"] == "live":
            live[it["shop"]].append(it)

    def shown(it, rule):
        if it.get("image_fix") and it.get("image_fix_for") == it.get("image"):
            return it["image_fix"]
        return run.bigger_image(it.get("image"), rule)

    picked = {}
    for sid, its in live.items():
        new = [i for i in its if not i.get("baseline") and i["first_seen"] >= week][:NEW_CAP]
        picked[sid] = new + rng.sample(its, min(SAMPLE, len(its)))
    rule_of = {sid: state["shops"][sid].get("image_rule") for sid in live}
    result = test_all(shown(i, rule_of[s]) for s, its in picked.items() for i in its if i.get("image"))

    fixed, rows, problems = 0, [], []
    for sid, its in picked.items():
        sstate = state["shops"][sid]
        bad = [i for i in its if i.get("image") and result[shown(i, rule_of[sid])] is False]
        tested = [i for i in its if i.get("image") and result[shown(i, rule_of[sid])] is not None]
        if len(bad) >= 3 and len(bad) >= 0.5 * len(tested):  # the whole shop: find an address that works
            for rule in (None, *RULES):
                trial = test_all(run.bigger_image(i["image"], rule) for i in bad[:4])
                if rule != rule_of[sid] and all(trial.values()):
                    sstate["image_rule"] = rule
                    print(f"[{sid}] photos fixed for the whole shop: {rule}")
                    fixed += len(bad)
                    bad = []
                    break
        still = []
        for it in bad[:20]:  # one piece: its photo moved, so ask its own page
            try:
                found = read_detail(it["url"], fetch).get("image")
            except Exception:
                found = None
            tries = [u for u in (it["image"], run.bigger_image(found), found) if u]
            good = next((u for u in tries if loads(u)), None)
            if good:
                it.update(image_fix=good, image_fix_for=it["image"])
                fixed += 1
            else:
                still.append(it)
        still += bad[20:]
        total = len(live[sid])
        no_photo = [i for i in live[sid] if not i.get("image")]
        no_price = [i for i in live[sid] if not i.get("price") and not i.get("price_note")]
        unread = [i for i in no_price if not i.get("price_checked")] if \
            (sstate.get("detected") or next(s for s in shops if s["id"] == sid)["reader"])["type"] == "html" else []
        row = {"id": sid, "pieces": total, "photos_tested": len(tested), "photos_broken": len(still),
               "no_photo": len(no_photo), "no_price": len(no_price), "price_not_read_yet": len(unread)}
        rows.append(row)

        def problem(kind, text, examples=()):
            problems.append({"shop": sid, "kind": kind, "text": text, "examples": [i["url"] for i in examples][:3]})
        if still:
            problem("photo", f"{len(still)} of {len(tested)} tested photos don't load and no other address worked", still)
        if no_photo:
            problem("photo", f"{len(no_photo)} pieces have no photo", no_photo)
        old = before.get(sid)
        if old and old["pieces"] and total >= 10 and len(no_price) / total > old["no_price"] / old["pieces"] + 0.15:
            problem("price", f"{len(no_price)} of {total} pieces have no price, last time {old['no_price']} of {old['pieces']}", no_price)
        count = collections.Counter(i["price"] for i in live[sid] if i.get("price"))
        if count and total >= 20:
            amount, n = count.most_common(1)[0]
            if n >= 0.25 * sum(count.values()) and n >= 8:
                problem("price", f"{n} pieces all cost € {amount:g}: probably not the price",
                        [i for i in live[sid] if i.get("price") == amount])
    for s in shops:
        st = state["shops"].get(s["id"], {})
        if s.get("reader") and st.get("status") == "error":
            problems.append({"shop": s["id"], "kind": "shop", "examples": [s["website"]],
                             "text": f"Not read since {st.get('last_ok') or 'it was added'}: {st.get('error')}"})
        elif st.get("warning"):
            problems.append({"shop": s["id"], "kind": "shop", "examples": [s["website"]], "text": st["warning"]})

    run.STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=0), encoding="utf8")
    run.write_page_data(shops, state, today)
    totals = {k: sum(r[k] for r in rows) for k in ("pieces", "photos_tested", "photos_broken", "no_photo", "no_price", "price_not_read_yet")}
    HEALTH.write_text(json.dumps({"generated": today, "totals": {**totals, "photos_repaired": fixed}, "problems": problems, "shops": rows},
                                 ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    print(f"{totals}, {fixed} photos repaired, {len(problems)} problems left")
    for p in problems:
        print(f"  [{p['shop']}] {p['kind']}: {p['text']}")


if __name__ == "__main__":
    main()
