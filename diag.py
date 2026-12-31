import sys,re
sys.path.insert(0,"scraper")
import run,readers
from bs4 import BeautifulSoup
f=run.make_fetch(delay=2)
seen={}
for u in ["https://studio-rafe.com/shop/?jsf=jet-engine:products&pagenum=%d"%n for n in (1,2,3,4)]+["https://studio-rafe.com/archive/","https://studio-rafe.com/","https://studio-rafe.com/"]:
    try: h=f(u)
    except Exception as e: print("FAIL",u,e); continue
    s=BeautifulSoup(h,"html.parser"); P=re.compile(r"/products/[^/]+/?$")
    L={}
    for c in s.select(".jet-listing-grid__item"):
        a=c.find("a",href=P)
        if a: L.setdefault(a["href"].split("/products/")[1].strip("/"),c.get_text(" ",strip=True)[:110])
    print("##",u,len(L),"new here",len(set(L)-set(seen)))
    for k,v in L.items(): print("  ",("dup " if k in seen else "")+k[:60],"|",v)
    if "shop" in u: seen.update(L)
