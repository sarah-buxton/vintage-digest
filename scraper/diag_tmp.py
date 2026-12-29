"""Temporary, read-only: what do pages of unpriced pieces say? One visit per page, stops at a refusal."""
import collections, json, pathlib, random, re, sys
import concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from bs4 import BeautifulSoup
import run
from readers import read_detail
R = run.ROOT
by = collections.defaultdict(list)
for i in json.loads((R/"docs/data.json").read_text())["items"]:
    if i["status"] == "live" and not i["price"] and not i["price_note"] and "instagram.com" not in i["url"]:
        by[i["shop"]].append(i["url"])
for i in json.loads((R/"docs/new_in.json").read_text())["items"]:
    if not i.get("price") and not i.get("price_note"):
        by["design:" + i["shop"]].append(i["url"])
for m in json.loads((R/"docs/wanted_health.json").read_text())["missing"]:
    if not m["price"] and m["why"] == "its page states none":
        by["wanted:" + m["url"].split("/")[2]].append(m["url"])
rng = random.Random(1)
def look(sid):
    out, fetch = [f"#### {sid} ({len(by[sid])})"], run.make_fetch(delay=2)
    for u in rng.sample(by[sid], min(3, len(by[sid]))):
        try:
            h = fetch(u)
        except Exception as e:
            out.append(f"-- {u}\n   FAILED {str(e)[:120]}")
            if any(c in str(e) for c in ("403", "429")): break
            continue
        try: d = read_detail(u, lambda _: h, strict=True)
        except Exception as e: d = repr(e)
        s = BeautifulSoup(h, "html.parser")
        raw = re.findall(r'.{0,50}"(?:price|lowPrice|priceAmount|price_amount)"\s*:\s*"?\d.{0,40}', h)[:4]
        meta = [str(t)[:120] for t in s.select('[itemprop=price],meta[property*="price"]')][:4]
        for t in s(["script", "style"]): t.decompose()
        t = re.sub(r"\s+", " ", s.get_text(" "))
        eu = [t[max(0, m.start()-60):m.end()+40] for m in re.finditer(r"€|\bEUR\b|\beuro\b|\bprijs\b|\bprice\b|on request|op aanvraag|\bsold\b|verkocht", t, re.I)][:7]
        out.append(f"-- {u}\n   read={ {k: v for k, v in d.items() if k != 'image'} if isinstance(d, dict) else d}\n   raw={raw}\n   meta={meta}\n   text={eu}")
    return "\n".join(out)
with cf.ThreadPoolExecutor(12) as p:
    for r in p.map(look, sorted(by)): print(r, flush=True)
