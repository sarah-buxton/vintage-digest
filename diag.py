import json,re,sys
sys.path.insert(0,"scraper")
import run
from bs4 import BeautifulSoup
import inspect
f=run.make_fetch
print(inspect.signature(f))
kw={p.name:None for p in inspect.signature(f).parameters.values() if p.default is p.empty}
fetch=f(**kw) if 'delay' not in kw else f(**{**kw,'delay':1.5})
P=re.compile(r"(?:€|£|EUR)\s?\d[\d.,]*|\d[\d.,]*\s?(?:€|euro\b|EUR|,-)|op aanvraag|on request|verkocht|\bsold\b|out of stock|uitverkocht",re.I)
for u in json.load(open("diag_urls.json")):
    try: h=fetch(u)
    except Exception as e: print("##",u,"\n   FAIL",str(e)[:120]); continue
    s=BeautifulSoup(h,"html.parser")
    raw=re.findall(r'"(?:price|lowPrice|availability)"\s*:\s*"?[^,"}]{1,60}|product:price:amount[^>]{0,60}',h)[:6]
    [t.decompose() for t in s(["script","style","noscript"])]
    t=s.get_text(" ",strip=True)
    print("##",u,len(h),"\n   raw",raw,"\n   text",[t[max(0,m.start()-50):m.end()+20] for m in P.finditer(t)][:6])
