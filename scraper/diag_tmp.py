"""Temporary, read-only: where do pages of unpriced pieces say 'sold'?"""
import json, pathlib, re, sys
import concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from bs4 import BeautifulSoup
import run
from readers import _piece_text
R = run.ROOT
items = [i for i in json.loads((R/"docs/data.json").read_text())["items"] if i["status"] == "live"]
new = json.loads((R/"docs/new_in.json").read_text())["items"]
jobs = {s: [i["url"] for i in items if i["shop"] == s and not i["price"] and not i["price_note"]] for s in
        ("van-ons-nederhemert", "smuk-collectables-roosendaal", "the-millen-house-amsterdam", "retrospect-echt", "wereldspul-landsmeer", "studio-rafe")}
jobs["retrospect-echt"] = jobs["retrospect-echt"][:2]
jobs["millen-priced"] = [i["url"] for i in items if i["shop"] == "the-millen-house-amsterdam" and (i["price"] or i["price_note"])][:4]
jobs["vanons-priced"] = [i["url"] for i in items if i["shop"] == "van-ons-nederhemert" and i["price"]][:4]
jobs["8h-noprice"] = [i["url"] for i in new if i["shop"] == "8-holland-street" and not i.get("price")]
jobs["8h-priced"] = [i["url"] for i in new if i["shop"] == "8-holland-street" and i.get("price")][:4]
def look(n):
    out, fetch = ["#### " + n], run.make_fetch(delay=1.5)
    for k, u in enumerate(jobs[n]):
        try: h = fetch(u)
        except Exception as e:
            out.append(f"{u} FAILED {str(e)[:100]}"); continue
        s = BeautifulSoup(h, "html.parser")
        for t in s(["script", "style", "noscript"]): t.extract()
        hits = []
        for t in s.find_all(string=re.compile(r"\b(sold|verkocht)\b", re.I)):
            p = t.parent
            chain = " < ".join(f"{x.name}.{'.'.join(x.get('class') or [])[:40]}{'[style=' + x['style'][:30] + ']' if x.get('style') else ''}{'[hidden]' if x.has_attr('hidden') else ''}" for x in [p, *list(p.parents)[:3]])
            hits.append((str(t).strip()[-40:], chain))
        body = _piece_text(s, s.find("h1"))
        out.append(f"{u}\n  hits={hits[:6]}\n  body={re.sub(chr(8203),'<zw>',body)[:80]!r} ... {body[-160:]!r}")
        if n == "retrospect-echt": out.append("  FULL " + re.sub(r"\s+", " ", s.get_text(" "))[:700] + " HTMLLEN " + str(len(h)) + str(re.findall(r'.{30}(?:price|prijs|€).{40}', h, re.I)[:8]))
    return "\n".join(out)
with cf.ThreadPoolExecutor(10) as p:
    for r in p.map(look, jobs): print(r, flush=True)
