import requests,re,html,time
UA={"User-Agent":"Mozilla/5.0 (personal daily design digest; one visit per day)","Accept-Language":"nl,en;q=0.8"}
def g(u):
    time.sleep(1)
    try: return requests.get(u,headers=UA,timeout=60)
    except Exception as e: print("ERR",u,type(e).__name__)
def body(t): return re.sub(r"\s+"," ",html.unescape(re.sub("<[^>]+>"," ",re.sub(r"<(script|style|svg)[^>]*>.*?</\1>","",t,flags=re.S))))
for s in ["https://nowrozy.nl/wp-json/wp/v2/pages?per_page=50&_fields=link","https://www.vintageperzen.nl/wp-json/wp/v2/pages?per_page=50&_fields=link"]:
    r=g(s)
    if r is None or r.status_code!=200: print(s,r and r.status_code); continue
    L=[x["link"] for x in r.json()]; print(s,L)
    for l in [x for x in L if re.search("verz|lever|retour|voorwaard|bestel|faq|vragen",x)][:5]:
        q=g(l); t=body(q.text) if q is not None else ""
        print(" >",l); [print("    ",t[max(0,m.start()-90):m.start()+150]) for m in list(re.finditer("verzendkosten|gratis|bezorgkosten",t,re.I))[:6]]
for u in ["https://rugsociete.com/shipping"]:
    print(body(g(u).text)[:2500])
r=g("https://rugsociete.com/sitemap.xml"); 
if r is not None: L=re.findall("<loc>(.*?)</loc>",r.text); print(r.status_code,len(L),L[:5],L[-5:]); R=g("https://rugsociete.com/robots.txt"); print(R.text[:600])
if L:
    q=g(L[-1]); print(body(q.text)[:1500]); print(re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>',q.text,re.S)[:3])
n=0
for u in re.findall("<loc>(.*?)</loc>",g("https://www.vintagecarpets.com/sitemap_nl.xml").text):
    if re.search(r"-3\d\dx2\d\d-",u):
        q=g(u); n+=1
        if "InStock" in q.text or n>12:
            b=body(q.text); i=b.find("100% HANDGEMAAKT"); print("VC",u,re.findall(r'"price": "[^"]*"|itemprop="price"[^>]*',q.text)[:3],b[max(0,i-500):i+900]); break
L=re.findall("<loc>(.*?)</loc>",g("https://www.rugvista.nl/sitemap/pdp/1").text); print(len(L))
u=next(x for x in L if "250x300" in x or "200x300" in x); q=g(u); print(u,[x[:900] for x in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>',q.text,re.S)][:3]); b=body(q.text)
for m in list(re.finditer(r"\d mm|hoogte|dikte|verzending",b,re.I))[:10]: print("    ",b[max(0,m.start()-60):m.start()+80])
