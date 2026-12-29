"""Temporary, read-only: which unpriced pieces does the new sold rule change?"""
import collections, json, pathlib, random, sys
import concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import run, readers, readers_new
by = collections.defaultdict(list)
for i in json.loads((run.ROOT/"docs/data.json").read_text())["items"]:
    if i["status"] == "live" and not i["price"] and not i["price_note"] and "instagram.com" not in i["url"]:
        by[i["shop"]].append(i["url"])
def look(sid):
    fetch, n, out = run.make_fetch(delay=1.5), 0, []
    for u in random.Random(2).sample(by[sid], min(15, len(by[sid]))):
        try: h = fetch(u)
        except Exception as e:
            if any(c in str(e) for c in ("403", "429")): break
            continue
        n += 1
        a, b = (m.read_detail(u, lambda _: h, strict=True) for m in (readers, readers_new))
        if a != b: out.append(f"   CHANGED {u} {a.get('available')} -> {b.get('available')}")
    return "\n".join([f"#### {sid} read {n} changed {len(out)}", *out])
with cf.ThreadPoolExecutor(12) as p:
    for r in p.map(look, sorted(by)): print(r, flush=True)
