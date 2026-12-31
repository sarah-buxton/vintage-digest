import sys,re,json,collections
sys.path.insert(0,"scraper")
import run
from bs4 import BeautifulSoup
f=run.make_fetch(delay=2)
def g(u):
    try: return f(u)
    except Exception as e: print("FAIL",u,str(e)[:100]); return ""
print("robots",g("https://studio-rafe.com/robots.txt")[:600])
t=g("https://studio-rafe.com/wp-json/wp/v2/types")
print("types",[(k,v.get("rest_base")) for k,v in json.loads(t).items()] if t[:1]=="{" else t[:200])
for u in ["https://studio-rafe.com/","https://studio-rafe.com/shop/","https://studio-rafe.com/shop/page/2/"]:
    h=g(u); s=BeautifulSoup(h,"html.parser")
    L=[a["href"] for a in s.find_all("a",href=True)]
    p=[x for x in L if "/products/" in x]
    print("##",u,len(h),len(set(p)),"nav",sorted({x for x in L if "studio-rafe.com" in x and "/products/" not in x})[:40])
    for x in list(dict.fromkeys(p))[:60]: print("   ",x)
    a=s.find("a",href=re.compile("/products/."))
    if a: print("CARD",re.sub(r"\s+"," ",str(a.parent.parent))[:1800])
for b in ["products","product"]:
    r=g(f"https://studio-rafe.com/wp-json/wp/v2/{b}?per_page=3&_embed=1")
    if r: print("API",b,re.sub(r"\s+"," ",r)[:2500])
u="https://www.objekt-vintage.nl/wp-json/wp/v2/portfolio/37930?_embed=1"
j=g(u)
if j:
    d=json.loads(j); print("OBJ",d["link"],d["status"],d["title"]["rendered"],BeautifulSoup(d["content"]["rendered"],"html.parser").get_text(" ",strip=True)[-250:],[t["name"] for q in d["_embedded"].get("wp:term",[]) for t in q])
