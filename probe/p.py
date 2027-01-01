import requests,re,json,time,html
UA={"User-Agent":"Mozilla/5.0 (personal daily design digest; one visit per day)","Accept-Language":"nl,en;q=0.8"}
def g(u):
    time.sleep(.8)
    try: return requests.get(u,headers=UA,timeout=60)
    except Exception as e: print("ERR",u,type(e).__name__)
def body(t): return re.sub(r"\s+"," ",html.unescape(re.sub("<[^>]+>"," ",re.sub(r"<(script|style|svg)[^>]*>.*?</\1>","",t,flags=re.S))))
# Nain near matches from its sitemap
us=[]
for i in range(1,11):
    r=g(f"https://www.naintrading.nl/sitemaps/sitemap-products-{i:02d}.xml"); us+=re.findall(r"<loc>(.*?)</loc>",r.text) if r is not None else []
n=0
for u in us:
    m=re.search(r"-(\d{2,3})x(\d{2,3})-p-",u)
    if m and abs(int(m[1])-306)<=5 and abs(int(m[2])-281)<=5 or m and abs(int(m[2])-306)<=5 and abs(int(m[1])-281)<=5:
        r=g(u); b=body(r.text); n+=1
        ld=re.search(r'"offers":\{.*?\}',r.text); 
        print("NAIN",u,r.status_code,ld and ld[0][:300])
        k=b.find("Oorsprong:"); print("    ",b[max(0,k-250):k+350] if k>0 else b[3000:3300])
for b in ["aricarpets.com","beyondknots.de","teppique.com","rugsociete.com","teppichbazar.at","teppiche-rahvar.de","www.kelim.nl","houseify.com","nowrozy.nl","www.vintageperzen.nl","www.thesouks.nl","bababoho.com"]:
    r=g("https://"+b+"/"); 
    if r is None: continue
    root="/".join(r.url.split("/")[:3]); o=f"== {root} {r.status_code}"
    p=g(root+"/products.json?limit=1"); w=g(root+"/wp-json/wc/store/v1/products?per_page=1")
    if p is not None and p.status_code==200 and '"products"' in p.text[:30]: o+=" SHOPIFY"
    if w is not None and w.headers.get("X-WP-Total"): o+=" WOO "+w.headers["X-WP-Total"]
    print(o)
    ls=sorted({requests.compat.urljoin(r.url,h) for h in re.findall(r'href="([^"]+)"',r.text) if re.search(r"verzend|versand|shipping|bezorg|lever",h,re.I)})[:3]
    if "SHOPIFY" in o: ls.append(root+"/policies/shipping-policy")
    seen=0
    for l in ls[:4]:
        q=g(l)
        if q is None or q.status_code!=200: continue
        t=body(q.text); print("  >",l)
        for m in list(re.finditer(r"gratis|kostenlos|kostenfrei|free |€ ?\d|\d ?€|Nederland|Niederlande|Netherlands|Europa|\bEU\b",t))[:9]: print("     ",t[max(0,m.start()-70):m.start()+110])
