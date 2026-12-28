"""Check the digest before it is published, and repair what can be repaired.

Runs right after run.py, in the same job, so nothing is published unchecked.
Photos are opened in a real Chrome, on the digest's own address, because some shops answer
a scraper but don't let their photos show on another website.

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


PAGE = "https://sarah-buxton.github.io/vintage-digest/none"  # the digest's address, but an empty page
IN_BROWSER = """async urls => { const out = {}; let n = 0;
  const one = u => new Promise(done => { const i = new Image(); i.referrerPolicy = "no-referrer";
    const t = setTimeout(() => done(null), 20000);
    i.onload = () => { clearTimeout(t); done(i.naturalWidth >= 40); }; i.onerror = () => { clearTimeout(t); done(false); }; i.src = u; });
  const worker = async () => { while (n < urls.length) { const u = urls[n++]; out[u] = await one(u); } };
  await Promise.all(Array.from({ length: 12 }, worker)); return out; }"""


def in_chrome(urls):
    """What Chrome shows, or None if Chrome isn't available here."""
    try:
        from playwright.sync_api import sync_playwright
        out = {}
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.goto(PAGE)
            for i in range(0, len(urls), 120):
                out.update(page.evaluate(IN_BROWSER, urls[i:i + 120]))
            browser.close()
        return out
    except Exception as e:
        print(f"Chrome not used: {type(e).__name__}: {str(e)[:200]}")
        return None


def test_all(urls):
    urls = [u for u in dict.fromkeys(urls) if u]
    seen = in_chrome(urls) if urls else {}
    if seen is not None:
        # A photo Chrome couldn't show may be the shop's server being busy: only a clear answer counts.
        doubt = [u for u, ok in seen.items() if ok is False]
        with cf.ThreadPoolExecutor(8) as pool:
            for u, ok in zip(doubt, pool.map(loads, doubt)):
                seen[u] = None if ok is None else False
        return seen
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
        bad = [i for i in its if i.get("image") and result.get(shown(i, rule_of[sid])) is False]
        tested = [i for i in its if i.get("image") and result.get(shown(i, rule_of[sid])) is not None]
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
            good = next((u for u in tries if test_all([u]).get(u)), None)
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
            (sstate.get("detected") or next(s for s in shops if s["id"] == sid)["reader"])["type"] in run.PRICE_ON_PAGE else []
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
